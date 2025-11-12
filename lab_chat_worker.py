### handler.py

import os
import json
import boto3
import asyncio
import logging
from boto3.dynamodb.conditions import Key
from src.db import async_session
from src.controllers.lab_chat import LabChatController
from src.constants import MODELS


# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Setup AWS clients
dynamodb = boto3.resource('dynamodb')
table = dynamodb.Table(os.environ['DYNAMODB_TABLE'])  # type: ignore
apigw = boto3.client('apigatewaymanagementapi', endpoint_url=os.environ['API_GATEWAY_ENDPOINT'])
sqs = boto3.client('sqs')

def send_to_all_connections(lab_id, message):
    resp = table.query(
        KeyConditionExpression=Key('lab_id').eq(str(lab_id))
    )
    for item in resp['Items']:
        connection_id = item['connection_id']
        try:
            apigw.post_to_connection(
                ConnectionId=connection_id,
                Data=json.dumps(message).encode('utf-8')
            )
        except apigw.exceptions.GoneException:
            table.delete_item(Key={'lab_id': str(lab_id), 'connection_id': str(connection_id)})

async def process_record(record):
    try:
        logger.info("Starting to process SQS record")
        start_time = asyncio.get_event_loop().time()
        
        body = json.loads(record['body'])
        lab_id = body['lab_id']
        user_id = body['user_id']
        prompt = body['prompt']
        session_id = body.get('session_id')
        model_id = MODELS[body.get('model_id', "anthropic.claude-3-sonnet-20240229-v1:0")]

        logger.info(f"Processing prompt for lab_id={lab_id}, user_id={user_id}, prompt_length={len(prompt)}")

        async with async_session() as db_session:
            logger.info("Database session created, creating controller")
            controller = LabChatController(user_id=user_id, lab_id=lab_id, db_session=db_session)

            async def stream_callback(chunk):
                if isinstance(chunk, dict) and chunk.get("type") == "streaming_complete":
                    logger.info("Streaming complete, sending final message")
                    send_to_all_connections(lab_id, chunk)
                else:
                    logger.info(f"Sending streaming chunk: {len(str(chunk))} chars")
                    send_to_all_connections(lab_id, {
                        "type": "streaming_chunk",
                        "model_id": model_id,
                        "chunk": chunk,
                        "is_complete": False
                    })

            logger.info("Starting handle_prompt call")
            await controller.handle_prompt(prompt, session_id, stream_callback=stream_callback, model_id=model_id)
            
            end_time = asyncio.get_event_loop().time()
            logger.info(f"Completed processing in {end_time - start_time:.2f} seconds")
            
            # ✅ CRITICAL: Delete the message from SQS after successful processing
            try:
                sqs.delete_message(
                    QueueUrl=os.environ['LAB_CHAT_SQS_URL'],
                    ReceiptHandle=record['receiptHandle']
                )
                logger.info(f"Successfully deleted message from SQS for lab_id={lab_id}")
            except Exception as delete_error:
                logger.error(f"Failed to delete message from SQS: {delete_error}")
                # Don't re-raise here - the message was processed successfully
                # It will be retried by SQS if deletion fails
                
    except Exception as e:
        logger.error(f"Error processing record: {e}", exc_info=True)
        # Re-raise to trigger SQS retry mechanism
        raise

async def process_sqs_records(records):
    # Process records sequentially to avoid database connection conflicts
    # This is safer for database operations and prevents connection pool exhaustion
    for record in records:
        await process_record(record)

def handler(event, context):
    import asyncio
    logger.info(f"Received event: {json.dumps(event, default=str)}")

    if 'Records' in event and event['Records']:
        first_record = event['Records'][0]
        if 'eventSource' in first_record and first_record['eventSource'] == 'aws:sqs':
            logger.info("Processing SQS event")
            try:
                loop = None
                try:
                    loop = asyncio.get_event_loop()
                except RuntimeError:
                    loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(loop)
                loop.run_until_complete(process_sqs_records(event['Records']))
            except Exception as e:
                logger.error(f"Error running process_sqs_records: {e}", exc_info=True)
                raise
            return {'statusCode': 200}
        else:
            logger.error(f"Unknown event source: {first_record.get('eventSource', 'unknown')}")
            return {'statusCode': 400, 'body': 'Unknown event source'}

    elif 'requestContext' in event and 'routeKey' in event['requestContext']:
        logger.info(f"Processing WebSocket event: {event['requestContext']['routeKey']}")
        from websocket_handlers import lambda_handler as ws_handler
        return ws_handler(event, context)

    else:
        logger.error(f"Unknown event type: {event}")
        return {'statusCode': 400, 'body': 'Unknown event type'}
