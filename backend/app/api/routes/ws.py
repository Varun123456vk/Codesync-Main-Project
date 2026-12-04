"""
WebSocket routes for Yjs CRDT synchronization, awareness, and real-time project events.
All WebSocket endpoints verify the Supabase JWT and enforce project membership/roles.
"""
import asyncio
import logging
from uuid import UUID
import anyio
from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect, Query
from pydantic import ValidationError
from sqlalchemy import select

from app.api.deps import verify_project_access
from app.core.supabase_auth import verify_supabase_token, provision_or_sync_user
from app.db.database import AsyncSessionLocal
from app.debugging.docker_debug_manager import docker_debug_manager
from app.debugging.schemas import (
    BreakpointCommand,
    DismissCodeChangeCommand,
    RefreshSourceViewCommand,
    RestartDebugCommand,
    SelectStackFrameCommand,
    StartDebugCommand,
)
from app.models.file import ProjectFile, FileSnapshot, compute_sha256
from app.models.project import Project
from app.models.revision import YjsDocumentState
from app.models.user import MemberRole, ProjectMember
from app.services.collab_manager import collab_manager
from app.services.workspace_events import record_activity

router = APIRouter(tags=["WebSocket Collaboration"])
logger = logging.getLogger("codesync.ws")
_yjs_persist_locks: dict[str, asyncio.Lock] = {}


def _get_persist_lock(room_id: str) -> asyncio.Lock:
    lock = _yjs_persist_locks.get(room_id)
    if lock is None:
        lock = asyncio.Lock()
        _yjs_persist_locks[room_id] = lock
    return lock


async def _persist_yjs_state(
    room_id: str,
    project_uuid: UUID,
    file_uuid: UUID,
    create_file_snapshot: bool = False,
) -> None:
    snapshot_b64 = collab_manager.get_snapshot_b64(room_id)
    if not snapshot_b64:
        return
    lock = _get_persist_lock(room_id)
    async with lock:
        async with AsyncSessionLocal() as db:
            res = await db.execute(
                select(YjsDocumentState).where(YjsDocumentState.file_id == file_uuid)
            )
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
            if create_file_snapshot:
                pf_res = await db.execute(
                    select(ProjectFile).where(ProjectFile.id == file_uuid)
                )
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
    token: str = Query(default=""),
):
    """Authenticated Yjs WebSocket transport endpoint enforcing project role permissions."""
    if not token:
        await websocket.close(code=4401)
        return

    parts = room_id.split(":")
    if len(parts) < 2:
        await websocket.close(code=4403)
        return
    try:
        project_uuid = UUID(parts[0])
        file_uuid = UUID(parts[1])
    except ValueError:
        await websocket.close(code=4403)
        return

    can_edit = False
    file_path_str = ""
    yjs_user_id = ""
    yjs_user_name = "Collaborator"
    try:
        identity = await verify_supabase_token(token)
        async with AsyncSessionLocal() as db:
            user = await provision_or_sync_user(identity, db)
            yjs_user_id = str(user.id)
            yjs_user_name = user.full_name or user.username or "Collaborator"
            project = await verify_project_access(project_uuid, user, db, MemberRole.VIEWER)
            file_res = await db.execute(
                select(ProjectFile).where(
                    ProjectFile.id == file_uuid,
                    ProjectFile.project_id == project_uuid,
                )
            )
            pf = file_res.scalar_one_or_none()
            if not pf:
                await websocket.close(code=4404)
                return
            file_path_str = pf.path

            if project.owner_id == user.id:
                can_edit = True
            else:
                mem_res = await db.execute(
                    select(ProjectMember).where(
                        ProjectMember.project_id == project_uuid,
                        ProjectMember.user_id == user.id,
                    )
                )
                mem = mem_res.scalar_one_or_none()
                can_edit = bool(mem and mem.role != MemberRole.VIEWER)

            doc_res = await db.execute(
                select(YjsDocumentState).where(YjsDocumentState.file_id == file_uuid)
            )
            doc_state = doc_res.scalar_one_or_none()
            if doc_state and doc_state.snapshot_b64:
                collab_manager.restore_snapshot_b64(room_id, doc_state.snapshot_b64)
    except HTTPException as exc:
        await websocket.close(code=4401 if exc.status_code == 401 else 4403)
        return
    except Exception:
        await websocket.close(code=4403)
        return

    await collab_manager.connect_doc(room_id, websocket, user_id=yjs_user_id)
    persist_task: asyncio.Task | None = None

    async def _debounced_persist() -> None:
        try:
            await asyncio.sleep(0.25)
            await _persist_yjs_state(room_id, project_uuid, file_uuid, create_file_snapshot=False)
        except asyncio.CancelledError:
            return
        except Exception:
            logger.exception("Debounced Yjs persistence error in room %s", room_id)

    try:
        while True:
            payload = await websocket.receive_bytes()
            updated_text = await collab_manager.broadcast_doc_bytes(
                room_id, websocket, payload, can_edit=can_edit
            )
            if updated_text is not None:
                if can_edit:
                    if persist_task and not persist_task.done():
                        persist_task.cancel()
                    persist_task = asyncio.create_task(_debounced_persist())
                await docker_debug_manager.on_source_document_updated(
                    project_id=str(project_uuid),
                    file_id=str(file_uuid),
                    file_path=file_path_str,
                    new_content=updated_text,
                    editor_user_id=yjs_user_id,
                    editor_name=yjs_user_name,
                )
    except WebSocketDisconnect:
        pass
    finally:
        if persist_task and not persist_task.done():
            persist_task.cancel()
        await collab_manager.disconnect_doc(room_id, websocket)
        if can_edit:
            try:
                with anyio.CancelScope(shield=True):
                    await _persist_yjs_state(
                        room_id, project_uuid, file_uuid, create_file_snapshot=True
                    )
            except Exception:
                logger.exception("Failed persisting Yjs state on disconnect in room %s", room_id)


@router.websocket("/ws/projects/{project_id}")
async def project_events_ws(
    websocket: WebSocket,
    project_id: str,
    token: str = Query(default=""),
):
    """Project-level WebSocket verifying Supabase JWT and membership for presence & revision alerts."""
    if not token:
        await websocket.close(code=4401)
        return

    try:
        project_uuid = UUID(project_id)
    except ValueError:
        await websocket.close(code=4403)
        return

    can_edit_project = False
    try:
        identity = await verify_supabase_token(token)
        async with AsyncSessionLocal() as db:
            u = await provision_or_sync_user(identity, db)
            proj = await verify_project_access(project_uuid, u, db, MemberRole.VIEWER)
            if proj.owner_id == u.id:
                can_edit_project = True
            else:
                m_res = await db.execute(
                    select(ProjectMember).where(
                        ProjectMember.project_id == project_uuid,
                        ProjectMember.user_id == u.id,
                    )
                )
                mem = m_res.scalar_one_or_none()
                can_edit_project = bool(mem and mem.role != MemberRole.VIEWER)
            user_uuid = u.id
            display = u.full_name or u.username
            color = PRESENCE_COLORS[hash(str(u.id)) % len(PRESENCE_COLORS)]
            user_info = {
                "user_id": str(u.id),
                "name": display,
                "initials": _initials(display),
                "active_file": "",
                "color": color,
            }
    except HTTPException as exc:
        await websocket.close(code=4401 if exc.status_code == 401 else 4403)
        return
    except Exception:
        await websocket.close(code=4403)
        return

    await collab_manager.connect_project(project_id, websocket, user_info)
    # Send current collaborative debug session snapshot to newly connected client
    try:
        cur_sess = docker_debug_manager.get_session(project_id)
        is_owner = bool(cur_sess and cur_sess.owner_user_id == str(user_uuid))
        await websocket.send_json(
            {
                "type": "debug-session-status",
                **docker_debug_manager.serialize_session_state(
                    project_id, cur_sess, include_private=is_owner
                ),
            }
        )
    except Exception:
        pass

    try:
        while True:
            data = await websocket.receive_json()
            if not isinstance(data, dict):
                continue
            msg_type = str(data.get("type") or "")

            if msg_type == "ping":
                await websocket.send_json({"type": "pong", "ts": data.get("ts")})
                continue

            if msg_type == "active_file":
                user_info["active_file"] = str(data.get("file_path", ""))[:500]
                await collab_manager.broadcast_project_event(
                    project_id,
                    {
                        "type": "presence",
                        "collaborators": list(collab_manager.project_presence.get(project_id, {}).values()),
                    },
                )
                continue

            if msg_type == "start-debug":
                if not can_edit_project:
                    await websocket.send_json(
                        {
                            "type": "debug-error",
                            "project_id": project_id,
                            "message": "Permission denied: viewers cannot start debug sessions.",
                        }
                    )
                    continue
                try:
                    cmd = StartDebugCommand.model_validate(data)
                except ValidationError as exc:
                    await websocket.send_json(
                        {
                            "type": "debug-error",
                            "project_id": project_id,
                            "message": f"Invalid start-debug payload: {exc.errors()[0].get('msg', 'invalid input')}",
                        }
                    )
                    continue

                async with AsyncSessionLocal() as db:
                    try:
                        await verify_project_access(project_uuid, u, db, MemberRole.EDITOR)
                    except HTTPException as exc:
                        await websocket.send_json(
                            {
                                "type": "debug-error",
                                "project_id": project_id,
                                "message": str(exc.detail),
                            }
                        )
                        continue
                    f_res = await db.execute(
                        select(ProjectFile).where(ProjectFile.project_id == project_uuid)
                    )
                    proj_records = f_res.scalars().all()
                    proj_files = []
                    file_records = []
                    for f in proj_records:
                        if (getattr(f, "file_type", "text") or "text") != "text":
                            continue
                        room = f"{project_id}:{f.id}"
                        live_text = collab_manager.get_doc_text(room)
                        effective_content = live_text if live_text is not None else f.content
                        proj_files.append((f.path, effective_content))
                        file_records.append((str(f.id), f.path, effective_content))
                    await record_activity(
                        db,
                        project_id=project_uuid,
                        actor_user_id=user_uuid,
                        event_type="debug_started",
                        description=f"started debugging {cmd.entry_file}",
                        meta={"entry_file": cmd.entry_file},
                    )
                    await db.commit()

                await docker_debug_manager.start_session(
                    project_id=project_id,
                    owner_user_id=str(user_uuid),
                    owner_name=user_info["name"],
                    files=proj_files,
                    entry_file=cmd.entry_file,
                    initial_breakpoints=[(b.file_path, b.line) for b in cmd.breakpoints],
                    requester_ws=websocket,
                    file_records=file_records,
                )
                continue

            if msg_type == "restart-debug":
                if not can_edit_project:
                    await websocket.send_json(
                        {
                            "type": "debug-error",
                            "project_id": project_id,
                            "message": "Permission denied: viewers cannot restart debug sessions.",
                        }
                    )
                    continue
                try:
                    rcmd = RestartDebugCommand.model_validate(data)
                except ValidationError as exc:
                    await websocket.send_json(
                        {
                            "type": "debug-error",
                            "project_id": project_id,
                            "message": f"Invalid restart-debug payload: {exc.errors()[0].get('msg', 'invalid input')}",
                        }
                    )
                    continue

                async with AsyncSessionLocal() as db:
                    try:
                        await verify_project_access(project_uuid, u, db, MemberRole.EDITOR)
                    except HTTPException as exc:
                        await websocket.send_json(
                            {
                                "type": "debug-error",
                                "project_id": project_id,
                                "message": str(exc.detail),
                            }
                        )
                        continue
                    f_res = await db.execute(
                        select(ProjectFile).where(ProjectFile.project_id == project_uuid)
                    )
                    proj_records = f_res.scalars().all()
                    proj_files = []
                    file_records = []
                    for f in proj_records:
                        if (getattr(f, "file_type", "text") or "text") != "text":
                            continue
                        room = f"{project_id}:{f.id}"
                        live_text = collab_manager.get_doc_text(room)
                        effective_content = live_text if live_text is not None else f.content
                        proj_files.append((f.path, effective_content))
                        file_records.append((str(f.id), f.path, effective_content))
                    await record_activity(
                        db,
                        project_id=project_uuid,
                        actor_user_id=user_uuid,
                        event_type="debug_restarted",
                        description=f"restarted debugging {rcmd.entry_file}",
                        meta={"entry_file": rcmd.entry_file},
                    )
                    await db.commit()

                await docker_debug_manager.restart_session(
                    project_id=project_id,
                    actor_user_id=str(user_uuid),
                    actor_name=user_info["name"],
                    files=proj_files,
                    file_records=file_records,
                    entry_file=rcmd.entry_file,
                    breakpoints=[(b.file_path, b.line) for b in rcmd.breakpoints],
                    requester_ws=websocket,
                )
                continue

            if msg_type == "refresh-source-view":
                try:
                    RefreshSourceViewCommand.model_validate(data)
                except ValidationError:
                    pass
                async with AsyncSessionLocal() as db:
                    f_res = await db.execute(
                        select(ProjectFile).where(ProjectFile.project_id == project_uuid)
                    )
                    latest_files = []
                    for f in f_res.scalars().all():
                        room = f"{project_id}:{f.id}"
                        live_text = collab_manager.get_doc_text(room)
                        effective_content = live_text if live_text is not None else f.content
                        latest_files.append(
                            {
                                "file_id": str(f.id),
                                "file_path": f.path,
                                "content": effective_content,
                                "content_hash": compute_sha256(effective_content),
                                "revision": f.revision,
                            }
                        )
                await docker_debug_manager.refresh_source_view(
                    project_id=project_id,
                    actor_user_id=str(user_uuid),
                    latest_files=latest_files,
                    requester_ws=websocket,
                )
                continue

            if msg_type == "dismiss-code-change-notification":
                try:
                    DismissCodeChangeCommand.model_validate(data)
                except ValidationError:
                    pass
                await docker_debug_manager.dismiss_notification(
                    project_id=project_id,
                    actor_user_id=str(user_uuid),
                    requester_ws=websocket,
                )
                continue

            if msg_type in (
                "stop-debug",
                "continue",
                "pause",
                "step-over",
                "step-into",
                "step-out",
            ):
                await docker_debug_manager.handle_control(
                    project_id=project_id,
                    actor_user_id=str(user_uuid),
                    command=msg_type,
                    requester_ws=websocket,
                )
                continue

            if msg_type in ("set-breakpoint", "remove-breakpoint"):
                try:
                    bp_cmd = BreakpointCommand.model_validate(data)
                except ValidationError as exc:
                    await websocket.send_json(
                        {
                            "type": "debug-error",
                            "project_id": project_id,
                            "message": f"Invalid breakpoint payload: {exc.errors()[0].get('msg', 'invalid input')}",
                        }
                    )
                    continue
                if msg_type == "set-breakpoint":
                    await docker_debug_manager.set_breakpoint(
                        project_id=project_id,
                        actor_user_id=str(user_uuid),
                        file_path=bp_cmd.file_path,
                        line=bp_cmd.line,
                        requester_ws=websocket,
                    )
                else:
                    await docker_debug_manager.remove_breakpoint(
                        project_id=project_id,
                        actor_user_id=str(user_uuid),
                        file_path=bp_cmd.file_path,
                        line=bp_cmd.line,
                        requester_ws=websocket,
                    )
                continue

            if msg_type == "select-stack-frame":
                try:
                    sf_cmd = SelectStackFrameCommand.model_validate(data)
                except ValidationError as exc:
                    await websocket.send_json(
                        {
                            "type": "debug-error",
                            "project_id": project_id,
                            "message": f"Invalid select-stack-frame payload: {exc.errors()[0].get('msg', 'invalid input')}",
                        }
                    )
                    continue
                await docker_debug_manager.select_stack_frame(
                    project_id=project_id,
                    actor_user_id=str(user_uuid),
                    frame_id=sf_cmd.frame_id,
                    frame_index=sf_cmd.frame_index,
                    requester_ws=websocket,
                )
                continue
    except WebSocketDisconnect:
        still_connected = await collab_manager.disconnect_project(
            project_id, websocket, user_uuid
        )
        if not still_connected:
            await docker_debug_manager.handle_owner_disconnect(
                project_id, str(user_uuid)
            )


@router.websocket("/ws/notifications")
async def user_notifications_ws(
    websocket: WebSocket,
    token: str = Query(default=""),
):
    """Authenticated user-level WebSocket for real-time bell notifications & online presence."""
    if not token:
        await websocket.close(code=4401)
        return

    try:
        identity = await verify_supabase_token(token)
        async with AsyncSessionLocal() as db:
            from datetime import datetime, timezone

            user = await provision_or_sync_user(identity, db)
            user.status = "Online"
            user.last_active = datetime.now(timezone.utc)
            await db.commit()
            user_id = user.id
    except Exception:
        await websocket.close(code=4401)
        return

    await collab_manager.connect_user_notifications(str(user_id), websocket)
    try:
        while True:
            data = await websocket.receive_json()
            if isinstance(data, dict) and data.get("type") == "ping":
                from datetime import datetime, timezone
                from app.models.user import User

                async with AsyncSessionLocal() as db:
                    u = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
                    if u:
                        u.status = "Online"
                        u.last_active = datetime.now(timezone.utc)
                        await db.commit()
                await websocket.send_json({"type": "pong", "ts": data.get("ts")})
    except WebSocketDisconnect:
        await collab_manager.disconnect_user_notifications(str(user_id), websocket)
        async with AsyncSessionLocal() as db:
            from datetime import datetime, timezone
            from app.models.user import User

            if not collab_manager.is_user_online(str(user_id)):
                u = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
                if u:
                    u.status = "Offline"
                    u.last_active = datetime.now(timezone.utc)
                    await db.commit()
