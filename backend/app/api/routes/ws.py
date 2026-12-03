"""
WebSocket routes for Yjs CRDT synchronization, awareness, and real-time project events.
"""
from uuid import UUID
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query

from app.core.supabase_auth import verify_supabase_token, provision_or_sync_user
from app.db.database import AsyncSessionLocal
from app.models.file import ProjectFile, FileSnapshot
from app.models.revision import YjsDocumentState
from app.services.collab_manager import collab_manager
from sqlalchemy import select

router = APIRouter(tags=["WebSocket Collaboration"])

PRESENCE_COLORS = ["#3B82F6", "#16A34A", "#D97706", "#9333EA", "#DC2626"]


def _initials(name: str) -> str:
    parts = [p for p in name.strip().split() if p]
    if len(parts) >= 2:
        return (parts[0][0] + parts[1][0]).upper()
    return (name[:2] if name else "US").upper()


@router.websocket("/ws/yjs/{room_id}")
async def yjs_document_ws(
    websocket: WebSocket,
    room_id: str,
):
    """Yjs WebSocket transport endpoint compatible with `y-websocket`."""
    parts = room_id.split(":")
    project_uuid = None
    file_uuid = None
    if len(parts) >= 2:
        try:
            project_uuid = UUID(parts[0])
            file_uuid = UUID(parts[1])
        except ValueError:
            project_uuid = None
            file_uuid = None

    if file_uuid:
        async with AsyncSessionLocal() as db:
            res = await db.execute(select(YjsDocumentState).where(YjsDocumentState.file_id == file_uuid))
            doc_state = res.scalar_one_or_none()
            if doc_state and doc_state.snapshot_b64:
                collab_manager.restore_snapshot_b64(room_id, doc_state.snapshot_b64)

    await collab_manager.connect_doc(room_id, websocket)
    try:
        while True:
            payload = await websocket.receive_bytes()
            await collab_manager.broadcast_doc_bytes(room_id, websocket, payload)
    except WebSocketDisconnect:
        await collab_manager.disconnect_doc(room_id, websocket)
        if project_uuid and file_uuid:
            snapshot_b64 = collab_manager.get_snapshot_b64(room_id)
            if snapshot_b64:
                async with AsyncSessionLocal() as db:
                    res = await db.execute(select(YjsDocumentState).where(YjsDocumentState.file_id == file_uuid))
                    doc_state = res.scalar_one_or_none()
                    if doc_state:
                        doc_state.snapshot_b64 = snapshot_b64
                    else:
                        db.add(
                            YjsDocumentState(
                                project_id=project_uuid,
                                file_id=file_uuid,
                                snapshot_b64=snapshot_b64,
                            )
                        )
                    pf_res = await db.execute(select(ProjectFile).where(ProjectFile.id == file_uuid))
                    pf = pf_res.scalar_one_or_none()
                    if pf:
                        db.add(
                            FileSnapshot(
                                file_id=pf.id,
                                revision=pf.revision,
                                yjs_state=snapshot_b64.encode("ascii"),
                                text_content=pf.content,
                                version_hash=pf.content_hash,
                            )
                        )
                    await db.commit()


@router.websocket("/ws/projects/{project_id}")
async def project_events_ws(
    websocket: WebSocket,
    project_id: str,
    token: str = Query(default=""),
):
    """Project-level WebSocket verifying Supabase JWT for collaborator presence and revision alerts."""
    user_info = {
        "user_id": "anonymous",
        "name": "Collaborator",
        "initials": "CO",
        "active_file": "src/app.py",
        "color": PRESENCE_COLORS[0],
    }

    user_uuid = None
    if token:
        try:
            identity = await verify_supabase_token(token)
            async with AsyncSessionLocal() as db:
                u = await provision_or_sync_user(identity, db)
                user_uuid = u.id
                display = u.full_name or u.username
                color = PRESENCE_COLORS[hash(str(u.id)) % len(PRESENCE_COLORS)]
                user_info = {
                    "user_id": str(u.id),
                    "name": display,
                    "initials": _initials(display),
                    "active_file": "src/app.py",
                    "color": color,
                }
        except Exception:
            await websocket.close(code=4401)
            return

    await collab_manager.connect_project(project_id, websocket, user_info)
    try:
        while True:
            data = await websocket.receive_json()
            if data.get("type") == "active_file":
                user_info["active_file"] = data.get("file_path", "")
                await collab_manager.broadcast_project_event(
                    project_id,
                    {
                        "type": "presence",
                        "collaborators": list(collab_manager.project_presence.get(project_id, {}).values()),
                    },
                )
    except WebSocketDisconnect:
        await collab_manager.disconnect_project(project_id, websocket, user_uuid or user_info["user_id"])
