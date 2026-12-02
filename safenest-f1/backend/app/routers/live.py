"""WebSocket endpoint /ws/v1/live (Table 10). The token is never put in the URL: the first message
must be {"type":"auth","token":...} within 5 seconds."""
import asyncio
import json
import time

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.errors import ApiError
from app.live.live_hub import MAX_CONNS_PER_USER, Connection, hub
from app.services.auth_service import auth_service

router = APIRouter()
AUTH_TIMEOUT = 5
SILENCE_LIMIT = 60


@router.websocket("/ws/v1/live")
async def live(ws: WebSocket):
    await ws.accept()
    try:
        first = json.loads(await asyncio.wait_for(ws.receive_text(), AUTH_TIMEOUT))
        if first.get("type") != "auth":
            raise ApiError(401, "First message must be auth")
        user, _ = await auth_service.session_user(first.get("token", ""))
    except (asyncio.TimeoutError, ApiError, json.JSONDecodeError, WebSocketDisconnect) as e:
        try:
            await ws.send_text(json.dumps({"type": "error", "data": {"code": "UNAUTHENTICATED", "message": str(getattr(e, "message", "auth failed"))}}))
            await ws.close(4401)
        except Exception:
            pass
        return
    if hub.count_for(user.id) >= MAX_CONNS_PER_USER:
        await ws.send_text(json.dumps({"type": "error", "data": {"code": "TOO_MANY_CONNECTIONS"}}))
        await ws.close(4429)
        return
    conn = Connection(ws, user)
    await hub.accept(conn)
    await conn.send({"type": "auth.ok", "data": {"userId": user.id, "role": user.role}})
    watchdog = asyncio.create_task(_watchdog(conn))
    try:
        while True:
            msg = json.loads(await ws.receive_text())
            conn.last_ping = time.monotonic()
            t = msg.get("type")
            if t == "subscribe":
                ok = await hub.subscribe(conn, msg.get("topics", []))
                await conn.send({"type": "subscribed", "data": {"topics": ok}})
            elif t == "unsubscribe":
                for topic in msg.get("topics", []):
                    conn.topics.discard(topic)
            elif t == "resume":
                n = await hub.resume(conn, msg.get("lastSeq", {}))
                await conn.send({"type": "resumed", "data": {"replayed": n}})
            elif t == "ping":
                await conn.send({"type": "pong", "data": {}})
    except (WebSocketDisconnect, RuntimeError, json.JSONDecodeError):
        pass
    finally:
        watchdog.cancel()
        hub.remove(conn)


async def _watchdog(conn: Connection):
    """Close the link after 60 silent seconds (the browser pings every 20 s)."""
    while True:
        await asyncio.sleep(5)
        if time.monotonic() - conn.last_ping > SILENCE_LIMIT:
            await conn.close(4408)
            hub.remove(conn)
            return
