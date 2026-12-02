"""
Real-time Collaboration Manager for Yjs CRDT synchronization, awareness, and project notifications.
"""
import asyncio
import base64
import logging
from typing import Dict, Set, Any
from uuid import UUID
from fastapi import WebSocket

logger = logging.getLogger("codesync.collab")


class CollaborationManager:
    """Manages WebSocket rooms for Yjs document sync and project-wide event notifications."""

    def __init__(self) -> None:
        # key: "{project_id}:{file_id}" -> set of (websocket, client_info)
        self.doc_rooms: Dict[str, Set[WebSocket]] = {}
        # latest binary sync states per doc room (list of raw Yjs sync update frames for replay)
        self.doc_updates: Dict[str, list[bytes]] = {}
        # latest awareness states per websocket in a doc room
        self.awareness_states: Dict[str, Dict[WebSocket, bytes]] = {}
        # project-level notification sockets: project_id -> set of WebSocket
        self.project_rooms: Dict[str, Set[WebSocket]] = {}
        # active users per project_id -> {user_id: {user_id, name, initials, active_file, color}}
        self.project_presence: Dict[str, Dict[str, Dict[str, Any]]] = {}
        self._lock = asyncio.Lock()

    async def connect_doc(self, room_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self.doc_rooms.setdefault(room_id, set()).add(websocket)
            self.awareness_states.setdefault(room_id, {})
            updates = list(self.doc_updates.get(room_id, []))
            awareness_frames = list(self.awareness_states[room_id].values())

        # Replay persisted Yjs updates & current peer awareness to the newly joined client
        for frame in updates:
            try:
                await websocket.send_bytes(frame)
            except Exception:
                break
        for frame in awareness_frames:
            try:
                await websocket.send_bytes(frame)
            except Exception:
                break

    async def disconnect_doc(self, room_id: str, websocket: WebSocket) -> None:
        async with self._lock:
            if room_id in self.doc_rooms:
                self.doc_rooms[room_id].discard(websocket)
                if not self.doc_rooms[room_id]:
                    del self.doc_rooms[room_id]
            if room_id in self.awareness_states:
                self.awareness_states[room_id].pop(websocket, None)

    async def broadcast_doc_bytes(self, room_id: str, sender: WebSocket, payload: bytes) -> None:
        """
        Relays Yjs protocol frames to peers in the same document room.
        y-websocket message types:
          0 = sync (step1=0, step2=1, update=2)
          1 = awareness
        """
        if not payload:
            return
        msg_type = payload[0]
        async with self._lock:
            if msg_type == 0 and len(payload) > 1 and payload[1] in (1, 2):
                buf = self.doc_updates.setdefault(room_id, [])
                buf.append(payload)
                if len(buf) > 250:
                    self.doc_updates[room_id] = buf[-250:]
            elif msg_type == 1:
                self.awareness_states.setdefault(room_id, {})[sender] = payload
            peers = [ws for ws in self.doc_rooms.get(room_id, set()) if ws != sender]

        for peer in peers:
            try:
                await peer.send_bytes(payload)
            except Exception:
                pass

    def get_snapshot_b64(self, room_id: str) -> str:
        updates = self.doc_updates.get(room_id, [])
        if not updates:
            return ""
        joined = b"|".join(base64.b64encode(u) for u in updates[-50:])
        return joined.decode("ascii")

    def restore_snapshot_b64(self, room_id: str, snapshot_b64: str) -> None:
        if not snapshot_b64 or room_id in self.doc_updates:
            return
        frames: list[bytes] = []
        for chunk in snapshot_b64.split("|"):
            if chunk:
                try:
                    frames.append(base64.b64decode(chunk.encode("ascii")))
                except Exception:
                    pass
        if frames:
            self.doc_updates[room_id] = frames

    async def connect_project(
        self,
        project_id: str,
        websocket: WebSocket,
        user_info: Dict[str, Any],
    ) -> None:
        await websocket.accept()
        uid = str(user_info["user_id"])
        async with self._lock:
            self.project_rooms.setdefault(project_id, set()).add(websocket)
            self.project_presence.setdefault(project_id, {})[uid] = user_info
            presence_list = list(self.project_presence[project_id].values())
        await self.broadcast_project_event(
            project_id,
            {"type": "presence", "collaborators": presence_list},
        )

    async def disconnect_project(self, project_id: str, websocket: WebSocket, user_id: UUID) -> None:
        uid = str(user_id)
        async with self._lock:
            if project_id in self.project_rooms:
                self.project_rooms[project_id].discard(websocket)
                if not self.project_rooms[project_id]:
                    del self.project_rooms[project_id]
            if project_id in self.project_presence:
                self.project_presence[project_id].pop(uid, None)
            presence_list = list(self.project_presence.get(project_id, {}).values())
        await self.broadcast_project_event(
            project_id,
            {"type": "presence", "collaborators": presence_list},
        )

    async def broadcast_project_event(self, project_id: str, event: Dict[str, Any]) -> None:
        async with self._lock:
            peers = list(self.project_rooms.get(project_id, set()))
        for peer in peers:
            try:
                await peer.send_json(event)
            except Exception:
                pass


collab_manager = CollaborationManager()
