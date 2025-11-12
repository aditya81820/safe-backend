from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from typing import Dict, List, Optional, Any, Awaitable
import contextlib
import urllib.request
import urllib.error

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.auth.jwt_decoder import JWTDecoder
from src.env import settings
from src.db import async_session
from src.controllers.lab_chat import LabChatController
from src.constants import MODELS


router = APIRouter()


@dataclass(frozen=True)
class ConnectedClient:
    websocket: WebSocket
    user_id: int
    user_name: str


class LabHub:
    def __init__(self) -> None:
        self.lab_id_to_clients: Dict[int, List[ConnectedClient]] = {}
        self.prompt_queue: "asyncio.Queue[dict]" = asyncio.Queue()
        self._consumer_task: Optional[asyncio.Task] = None

    async def start(self) -> None:
        if self._consumer_task is None:
            self._consumer_task = asyncio.create_task(self._consume_prompts())

    async def stop(self) -> None:
        if self._consumer_task:
            self._consumer_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._consumer_task
            self._consumer_task = None

    def _clients_for_lab(self, lab_id: int) -> List[ConnectedClient]:
        return self.lab_id_to_clients.setdefault(lab_id, [])

    async def register(self, lab_id: int, client: ConnectedClient) -> None:
        clients = self._clients_for_lab(lab_id)
        clients.append(client)
        await self.broadcast_active_users(lab_id)

    async def unregister(self, lab_id: int, client: ConnectedClient) -> None:
        clients = self._clients_for_lab(lab_id)
        self.lab_id_to_clients[lab_id] = [c for c in clients if c.websocket is not client.websocket]
        await self.broadcast_active_users(lab_id)

    async def send_json(self, lab_id: int, message: dict) -> None:
        clients = list(self._clients_for_lab(lab_id))
        stale: List[ConnectedClient] = []
        for client in clients:
            try:
                await client.websocket.send_text(json.dumps(message))
            except Exception:
                stale.append(client)
        for s in stale:
            await self.unregister(lab_id, s)

    async def broadcast_active_users(self, lab_id: int) -> None:
        users = [
            {"user_id": c.user_id, "user_name": c.user_name}
            for c in self._clients_for_lab(lab_id)
        ]
        await self.send_json(lab_id, {
            "type": "active_users",
            "lab_id": lab_id,
            "users": users,
        })

    async def queue_prompt(self, record: dict) -> None:
        await self.prompt_queue.put(record)

    async def _consume_prompts(self) -> None:
        while True:
            record = await self.prompt_queue.get()
            try:
                await self._process_prompt_record(record)
            finally:
                self.prompt_queue.task_done()

    async def _process_prompt_record(self, record: dict) -> None:
        lab_id: int = int(record["lab_id"])
        user_id: int = int(record["user_id"])
        prompt: str = str(record["prompt"])
        session_id: Optional[str] = record.get("session_id")
        # Map friendly model name to Bedrock model id
        model_name: str = record.get("model_id") or record.get("model") or "Claude Sonnet 3"
        model_id: str = MODELS.get(model_name, MODELS["Claude Sonnet 3"])

        async with async_session() as db_session:  # type: AsyncSession
            controller = LabChatController(user_id=user_id, lab_id=lab_id, db_session=db_session)

            async def stream_callback(chunk: Any) -> Awaitable[None]:
                if isinstance(chunk, dict) and chunk.get("type") == "streaming_complete":
                    await self.send_json(lab_id, chunk)
                else:
                    await self.send_json(lab_id, {
                        "type": "streaming_chunk",
                        "model_id": model_id,
                        "chunk": chunk,
                        "is_complete": False,
                    })

            await controller.handle_prompt(prompt, session_id or "local_session", stream_callback=stream_callback, model_id=model_id)


hub = LabHub()


def _verify_token_and_params(token: str, account_id: int, user_id: int) -> dict:
    decoder = JWTDecoder(secret=settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    claims = decoder.get_all_claims(token)
    if int(claims.get("account_id", -1)) != int(account_id):
        raise ValueError("account_id_mismatch")
    if int(claims.get("user_id", -1)) != int(user_id):
        raise ValueError("user_id_mismatch")
    return claims


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    # Expect query params like production WS: lab_id, user_id, account_id, token, user_name
    params = websocket.query_params
    try:
        lab_id = int(params.get("lab_id"))
        user_id = int(params.get("user_id"))
        account_id = int(params.get("account_id"))
        token = params.get("token") or ""
        user_name = params.get("user_name") or f"User {user_id}"
    except Exception:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    # Verify token before accepting
    try:
        _ = _verify_token_and_params(token, account_id, user_id)
    except Exception:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await websocket.accept()
    client = ConnectedClient(websocket=websocket, user_id=user_id, user_name=user_name)
    await hub.register(lab_id, client)

    try:
        while True:
            raw = await websocket.receive_text()
            try:
                data = json.loads(raw)
            except Exception:
                continue

            action = data.get("action")
            if action == "broadcastActiveUsers":
                await hub.broadcast_active_users(lab_id)
            elif action == "typing":
                await hub.send_json(lab_id, {
                    "type": "typing",
                    "user_id": user_id,
                    "user_name": user_name,
                })
            elif action == "generalTyping":
                await hub.send_json(lab_id, {
                    "type": "generalTyping",
                    "user_id": user_id,
                    "user_name": user_name,
                    "chat_type": "general",
                })
            elif action == "generalMessage":
                # For local dev: broadcast only
                message_content = data.get("message")
                timestamp = data.get("timestamp")
                await hub.send_json(lab_id, {
                    "type": "general_message",
                    "message": message_content,
                    "user_id": user_id,
                    "user_name": user_name,
                    "timestamp": timestamp,
                    "chat_type": "general",
                })
                # Persist via local REST API (mirror production)
                async def _persist() -> None:
                    try:
                        # Inside the container the app listens on 8000 (8080 is mapped on host)
                        api_url = f"http://127.0.0.1:8000/api/general-chat/labs/{lab_id}/general-chat/send-message"
                        payload = {
                            "message": message_content,
                            "user_id": int(user_id),
                            "lab_id": int(lab_id),
                        }
                        headers = {"Content-Type": "application/json"}
                        api_key = settings.API_KEY
                        if api_key:
                            headers["api-key"] = api_key
                        req = urllib.request.Request(
                            api_url,
                            data=json.dumps(payload).encode("utf-8"),
                            headers=headers,
                            method="POST",
                        )
                        loop = asyncio.get_event_loop()
                        def _do_request():
                            print(f"[LocalWS] Persisting general message to {api_url} payload={payload}")
                            with urllib.request.urlopen(req, timeout=5) as response:
                                body = response.read().decode("utf-8")
                                print(f"[LocalWS] Persisted general message, status={response.status}, body={body}")
                                return body
                        await loop.run_in_executor(None, _do_request)
                    except Exception as e:
                        # Log errors so we can debug if API not hit
                        print(f"[LocalWS] Failed to persist general message: {e}")
                asyncio.create_task(_persist())
            elif action == "sendPrompt":
                prompt = data.get("prompt")
                session_id = data.get("session_id")
                model = data.get("model")

                # Immediately broadcast the user prompt (like production)
                await hub.send_json(lab_id, {
                    "type": "user_prompt",
                    "prompt": prompt,
                    "user_id": user_id,
                    "user_name": user_name,
                    "session_id": session_id,
                    "model": model,
                })

                # Queue the prompt for processing
                await hub.queue_prompt({
                    "lab_id": lab_id,
                    "user_id": user_id,
                    "prompt": prompt,
                    "session_id": session_id,
                    # Keep key name compatible with worker mapping
                    "model_id": model,
                })
            else:
                # Unknown action: ignore
                pass
    except WebSocketDisconnect:
        await hub.unregister(lab_id, client)


def init_ws_background(app) -> None:
    @app.on_event("startup")
    async def _start_ws() -> None:
        await hub.start()

    @app.on_event("shutdown")
    async def _stop_ws() -> None:
        await hub.stop()


