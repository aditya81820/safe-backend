import os
import boto3
import json
import asyncio
import hashlib
import time
from boto3.dynamodb.conditions import Key
import urllib.request
import urllib.error
import jwt
from jwt import ExpiredSignatureError, InvalidTokenError

dynamodb = boto3.resource('dynamodb')
table = dynamodb.Table(os.environ['DYNAMODB_TABLE'])  # type: ignore
sqs = boto3.client('sqs')
apigw = boto3.client('apigatewaymanagementapi', endpoint_url=os.environ['API_GATEWAY_ENDPOINT'])

# Import DB session and models for general chat persistence
# from src.db import async_session
# from src.database_models.rdbms_models.lab_group_manage import GeneralChat, GeneralChatMessage

# from sqlalchemy import select

JWT_SECRET = os.environ["JWT_SECRET_KEY"]
JWT_ALGORITHM = os.environ.get("JWT_ALGORITHM", "HS256")


class ClaimValidationError(Exception):
    pass


def get_all_claims(token: str):
    """
    Decodes JWT and returns raw claims.
    Raises ClaimValidationError if token is invalid or expired.
    """
    if not token:
        raise ClaimValidationError("Missing token")

    # Strip "Bearer " if present
    if token.startswith("Bearer "):
        token = token[7:]

    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        return payload
    except ExpiredSignatureError:
        raise ClaimValidationError("token_expired")
    except InvalidTokenError as e:
        raise ClaimValidationError(f"invalid_token: {str(e)}")


def verify_standard_claims(token: str, account_id: str, user_id: str):
    """
    Verifies token and checks standard claims.
    Now accepts string parameters and converts for comparison.
    """
    claims = get_all_claims(token)

    # Convert string params to int for comparison with JWT claims
    try:
        param_account_id = int(account_id) if account_id else 0
        param_user_id = int(user_id) if user_id else 0
    except ValueError:
        raise ClaimValidationError("invalid_id_format")

    if claims.get("account_id") != param_account_id:
        raise ClaimValidationError(f"account_id_mismatch (token: {claims.get('account_id')}, param: {param_account_id})")

    if claims.get("user_id") != param_user_id:
        raise ClaimValidationError(f"user_id_mismatch (token: {claims.get('user_id')}, param: {param_user_id})")

    return claims


def send_to_all_connections(lab_id, message, chat_type=None):
    print(f"[Broadcast] Called for lab_id={lab_id} with message={message}")
    resp = table.query(
        KeyConditionExpression=Key('lab_id').eq(str(lab_id))
    )
    print(f"[Broadcast] Found {len(resp['Items'])} connections for lab_id={lab_id}")
    for item in resp['Items']:
        connection_id = item['connection_id']
        print(f"[Broadcast] Sending to connection_id={connection_id}")
        try:
            apigw.post_to_connection(
                ConnectionId=connection_id,
                Data=json.dumps(message).encode('utf-8')
            )
            print(f"[Broadcast] Sent to {connection_id}")
        except apigw.exceptions.GoneException:
            print(f"[Broadcast] Connection {connection_id} gone, deleting")
            table.delete_item(Key={'lab_id': str(lab_id), 'connection_id': str(connection_id)})
        except Exception as e:
            print(f"[Broadcast] Error sending to {connection_id}: {e}")




def broadcast_active_users(lab_id):
    lab_id = str(lab_id)
    resp = table.query(
        KeyConditionExpression=Key('lab_id').eq(str(lab_id))
    )
    users = [
        {
            "user_id": item.get("user_id"),
            "user_name": item.get("user_name", f"User {item.get('user_id')}")
        }
        for item in resp['Items']
    ]
    message = {
        "type": "active_users",
        "lab_id": lab_id,
        "users": users
    }
    send_to_all_connections(lab_id, message)

import json

def broadcast_active_users_route(event, context):
    print("[BroadcastActiveUsers] Event:", event)

    try:
        # For WebSocket routes, event is already parsed JSON
        lab_id = event.get('lab_id')
        if not lab_id:
            raise ValueError("lab_id not found in event")

        print(f"[BroadcastActiveUsers] Broadcasting for lab_id={lab_id}")
        broadcast_active_users(lab_id)

        return {'statusCode': 200, 'body': 'Broadcast triggered'}

    except Exception as e:
        print(f"[BroadcastActiveUsers] Error: {e}")
        return {'statusCode': 400, 'body': f'Broadcast failed: {str(e)}'}



def connect(event, context):
    print("[Connect] Full event:", json.dumps(event, indent=2))
    connection_id = event['requestContext']['connectionId']
    params = event.get('queryStringParameters') or {}
    lab_id = params.get('lab_id')
    user_id = params.get('user_id')
    account_id= params.get('account_id')
    token = params.get("token")
    try:
        claims = verify_standard_claims(token, account_id, user_id)
        print("[Connect] JWT validation successful, claims:", claims)
    except ClaimValidationError as e:
        print("[Connect] JWT validation failed:", str(e))
        return {"statusCode": 401, "body": str(e)}
    user_name = params.get('user_name', f'User {user_id}')
    print(f"[Connect] connection_id={connection_id}, lab_id={lab_id}, user_id={user_id}, user_name={user_name}")
    table.put_item(Item={
        'lab_id': str(lab_id),
        'connection_id': str(connection_id),
        'user_id': user_id,
        'user_name': user_name
    })
    # Do NOT broadcast here; wait until after connect is complete
    return {'statusCode': 200}

def disconnect(event, context):
    connection_id = event['requestContext']['connectionId']
    params = event.get('queryStringParameters') or {}
    lab_id = params.get('lab_id')
    table.delete_item(Key={
        'lab_id': str(lab_id),
        'connection_id': str(connection_id)
    })
    broadcast_active_users(lab_id)
    return {'statusCode': 200}

def default(event, context):
    return {'statusCode': 200, 'body': 'Default route'}

def send_prompt(event, context):
    body = json.loads(event['body'])
    lab_id = body['lab_id']
    user_id = body['user_id']
    prompt = body['prompt']
    session_id = body.get('session_id')
    user_name = body.get('user_name', f'User {user_id}')
    model = body.get('model')

    # Create a unique deduplication ID based on lab_id, user_id, prompt, and timestamp
    # This ensures that identical messages from the same user in the same lab are deduplicated
    dedup_content = f"{lab_id}:{user_id}:{prompt}:{session_id}:{model}"
    dedup_id = hashlib.md5(dedup_content.encode()).hexdigest()

    # Put message on SQS for AI processing
    sqs.send_message(
        QueueUrl=os.environ['LAB_CHAT_SQS_URL'],
        MessageBody=json.dumps({
            'lab_id': lab_id,
            'user_id': user_id,
            'prompt': prompt,
            'session_id': session_id,
            'model_id': model
        }),
        MessageGroupId=str(lab_id),  # Required for FIFO queues
        MessageDeduplicationId=dedup_id  # Required for FIFO queues to prevent duplicates
    )

    # Broadcast the user prompt to all connections immediately
    send_to_all_connections(lab_id, {
        "type": "user_prompt",
        "prompt": prompt,
        "user_id": user_id,
        "user_name": user_name,
        "session_id": session_id,
        "model": model
    })

    return {'statusCode': 200}

def typing(event, context):
    body = json.loads(event['body'])
    lab_id = body['lab_id']
    user_id = body['user_id']
    user_name = body.get('user_name', f'User {user_id}')
    message = {
        "type": "typing",
        "user_id": user_id,
        "user_name": user_name,
    }
    send_to_all_connections(lab_id, message)
    return {'statusCode': 200}

def general_typing(event, context):
    body = json.loads(event['body'])
    lab_id = body['lab_id']
    user_id = body['user_id']
    user_name = body.get('user_name', f'User {user_id}')
    message = {
        "type": "generalTyping",
        "user_id": user_id,
        "user_name": user_name,
        "chat_type": "general"
    }
    send_to_all_connections(lab_id, message, chat_type="general")
    return {'statusCode': 200}

def general_message(event, context):
    print("[GeneralMessage] Full event received:", event)
    # Extract body from either WebSocket event or direct invocation
    if 'requestContext' in event:
        # WebSocket format
        try:
            body = json.loads(event['body']) if isinstance(event['body'], str) else event['body']
        except:
            body = event.get('body', {})
    else:
        # Direct invocation format
        body = event
    try:
        lab_id = str(body.get('lab_id'))
        lab_id_int = int(body.get('lab_id'))
        user_id = int(body.get('user_id'))
        user_name = body.get('user_name', f'User {user_id}')
        message_content = body.get('message')
        timestamp = body.get('timestamp')
        if not all([lab_id, user_id, message_content]):
            raise ValueError("Missing required fields")
    except Exception as e:
        print("[GeneralMessage] Error parsing message:", e)
        print("[GeneralMessage] Body:", body)
        return {'statusCode': 400, 'body': 'Invalid message format'}

    # Persist the message using the REST API (lambda-compatible: urllib)
    try:
        api_url = f"https://35rsnrx7il.execute-api.us-east-1.amazonaws.com/prod/api/general-chat/labs/{lab_id}/general-chat/send-message"
        payload = {
            "message": message_content,
            "user_id": user_id,
            "lab_id": lab_id_int
        }
        api_key = os.environ.get('API_KEY')
        headers = {'Content-Type': 'application/json'}
        print("[GeneralMessage] Final payload to send:", json.dumps(payload))
        print("[GeneralMessage] Type of user_id:", type(user_id))

        if api_key:
            headers['api-key'] = api_key
        req = urllib.request.Request(
            api_url,
            data=json.dumps(payload).encode('utf-8'),
            headers=headers,
            method='POST'
        )
        with urllib.request.urlopen(req, timeout=5) as response:
            response_data = response.read().decode('utf-8')
            print(f"[GeneralMessage] Persisted message: {response_data}")
    except Exception as e:
        print(f"[GeneralMessage] Failed to persist message via REST API: {e}")

    # Broadcast the message
    message = {
        "type": "general_message",
        "message": message_content,
        "user_id": user_id,
        "user_name": user_name,
        "timestamp": timestamp,
        "chat_type": "general"
    }
    print(f"[GeneralMessage] Broadcasting message: {message}")
    send_to_all_connections(lab_id, message, chat_type="general")
    return {'statusCode': 200}
def lambda_handler(event, context):
    """
    Handles websocket events. Supported routes:
    - $connect
    - $disconnect
    - sendPrompt
    - typing
    - generalTyping
    - generalMessage
    """
    route = event.get('requestContext', {}).get('routeKey') or event.get('action')
    
    if route == '$connect':
        return connect(event, context)
    elif route == '$disconnect':
        return disconnect(event, context)
    elif route == 'sendPrompt':
        return send_prompt(event, context)
    elif route == 'typing':
        return typing(event, context)
    elif route == 'generalTyping':
        return general_typing(event, context)
    elif route == 'generalMessage':
        return general_message(event, context)
    elif route == 'broadcastActiveUsers':
        return broadcast_active_users_route(event, context)
    else:
        return default(event, context)