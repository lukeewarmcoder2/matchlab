"""Real-time WebSocket chat + REST fallback with cookie/header auth and rate limiting."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import (
    APIRouter,
    Cookie,
    Depends,
    HTTPException,
    WebSocket,
    WebSocketDisconnect,
    status,
)
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import rate_limit_dependency, rate_limiter
from app.core.security import (
    decode_access_token,
    get_current_user_claims,
    verify_csrf_double_submit,
)
from app.db.models import Block, Match, Message
from app.db.session import AsyncSessionLocal, get_db_session
from app.schemas import ChatMessageCreate, ChatMessageResponse

router = APIRouter(prefix="/chat", tags=["chat"])


class ConnectionManager:
    """In-memory WebSocket connection registry keyed by match_id."""

    def __init__(self) -> None:
        self._rooms: dict[UUID, list[WebSocket]] = {}

    def register(self, match_id: UUID, ws: WebSocket) -> None:
        self._rooms.setdefault(match_id, []).append(ws)

    def disconnect(self, match_id: UUID, ws: WebSocket) -> None:
        conns = self._rooms.get(match_id, [])
        if ws in conns:
            conns.remove(ws)

    async def broadcast(self, match_id: UUID, payload: dict[str, Any]) -> None:
        for ws in list(self._rooms.get(match_id, [])):
            try:
                await ws.send_json(payload)
            except Exception:
                self.disconnect(match_id, ws)


manager = ConnectionManager()


async def _authorize_match_participant(
    session: AsyncSession, match_id: UUID, user_id: UUID
) -> Match:
    """Verify match exists, is active, user is a participant, and no block exists."""
    match = (
        await session.execute(select(Match).where(Match.id == match_id))
    ).scalar_one_or_none()
    if match is None or not match.is_active:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Match not found")
    if user_id not in (match.user1_id, match.user2_id):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access this match conversation",
        )
    partner_id = match.user2_id if match.user1_id == user_id else match.user1_id
    block = (
        await session.execute(
            select(Block.id).where(
                or_(
                    and_(Block.blocker_id == user_id, Block.blocked_id == partner_id),
                    and_(Block.blocker_id == partner_id, Block.blocked_id == user_id),
                )
            )
        )
    ).scalar_one_or_none()
    if block is not None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Conversation unavailable due to safety block",
        )
    return match


def _extract_ws_token(websocket: WebSocket, access_cookie: str | None) -> str | None:
    """Extract JWT from httpOnly cookie, Authorization header, or Sec-WebSocket-Protocol (never query URL)."""
    if access_cookie:
        return access_cookie
    auth_header = websocket.headers.get("authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header.removeprefix("Bearer ").strip()
    subproto = websocket.headers.get("sec-websocket-protocol", "")
    if subproto.startswith("bearer,"):
        parts = [p.strip() for p in subproto.split(",", 1)]
        if len(parts) == 2 and parts[1]:
            return parts[1]
    return None


@router.get("/{match_id}/messages", response_model=list[ChatMessageResponse])
async def list_messages(
    match_id: UUID,
    claims: dict[str, Any] = Depends(get_current_user_claims),
    session: AsyncSession = Depends(get_db_session),
) -> list[ChatMessageResponse]:
    """REST fallback to fetch chronological text messages for an authorized match."""
    user_id = UUID(str(claims["sub"]))
    await _authorize_match_participant(session, match_id, user_id)
    stmt = (
        select(Message)
        .where(Message.match_id == match_id)
        .order_by(Message.created_at.asc())
        .limit(200)
    )
    rows = list((await session.execute(stmt)).scalars().all())
    return [
        ChatMessageResponse(
            id=m.id,
            match_id=m.match_id,
            sender_id=m.sender_id,
            content=m.content,
            created_at=m.created_at,
            read_at=m.read_at,
        )
        for m in rows
    ]


@router.post(
    "/{match_id}/messages",
    response_model=ChatMessageResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[
        Depends(verify_csrf_double_submit),
        Depends(rate_limit_dependency("chat_msg", max_requests=30, window_seconds=60)),
    ],
)
async def send_message_rest(
    match_id: UUID,
    payload: ChatMessageCreate,
    claims: dict[str, Any] = Depends(get_current_user_claims),
    session: AsyncSession = Depends(get_db_session),
) -> ChatMessageResponse:
    """REST fallback to send a text message and broadcast to active WebSockets."""
    user_id = UUID(str(claims["sub"]))
    await _authorize_match_participant(session, match_id, user_id)
    msg = Message(match_id=match_id, sender_id=user_id, content=payload.content)
    session.add(msg)
    await session.flush()

    resp = ChatMessageResponse(
        id=msg.id,
        match_id=msg.match_id,
        sender_id=msg.sender_id,
        content=msg.content,
        created_at=msg.created_at,
        read_at=msg.read_at,
    )
    payload_dict = (
        resp.model_dump(mode="json") if hasattr(resp, "model_dump") else resp.dict()
    )
    await manager.broadcast(match_id, payload_dict)
    return resp


@router.websocket("/ws/{match_id}")
async def chat_websocket(
    websocket: WebSocket,
    match_id: UUID,
    access_cookie: str | None = Cookie(default=None, alias="matchlab_access"),
) -> None:
    """Real-time async WebSocket endpoint authenticated via cookie/header (never query string)."""
    await websocket.accept()
    token = _extract_ws_token(websocket, access_cookie)
    if not token:
        await websocket.send_json({"error": "Missing authentication token"})
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    try:
        claims = decode_access_token(token)
        user_id = UUID(str(claims["sub"]))
        async with AsyncSessionLocal() as session:
            await _authorize_match_participant(session, match_id, user_id)
    except HTTPException as exc:
        await websocket.send_json({"error": exc.detail})
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    manager.register(match_id, websocket)
    try:
        while True:
            raw_data = await websocket.receive_json()
            try:
                await rate_limiter.check_rate_limit(
                    f"ws_chat:{user_id}", max_requests=30, window_seconds=60
                )
                validated = (
                    ChatMessageCreate.model_validate(raw_data)
                    if hasattr(ChatMessageCreate, "model_validate")
                    else ChatMessageCreate.parse_obj(raw_data)
                )
                async with AsyncSessionLocal() as session:
                    await _authorize_match_participant(session, match_id, user_id)
                    msg = Message(
                        match_id=match_id,
                        sender_id=user_id,
                        content=validated.content,
                    )
                    session.add(msg)
                    await session.commit()
                    await session.refresh(msg)
                    resp = ChatMessageResponse(
                        id=msg.id,
                        match_id=msg.match_id,
                        sender_id=msg.sender_id,
                        content=msg.content,
                        created_at=msg.created_at,
                        read_at=msg.read_at,
                    )
                payload_dict = (
                    resp.model_dump(mode="json") if hasattr(resp, "model_dump") else resp.dict()
                )
                await manager.broadcast(match_id, payload_dict)
            except HTTPException as exc:
                await websocket.send_json({"error": exc.detail})
                if exc.status_code in (401, 403, 429):
                    await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
                    break
            except ValueError as exc:
                await websocket.send_json({"error": str(exc)})
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(match_id, websocket)
