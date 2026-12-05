"""
Real-time Collaboration Manager for Yjs CRDT synchronization, awareness, and project notifications.
"""
import asyncio
import base64
import logging
from typing import Dict, Optional, Set, Any
from uuid import UUID
from fastapi import WebSocket
import pycrdt

logger = logging.getLogger("codesync.collab")


class CollaborationManager:
    """Manages WebSocket rooms for Yjs document sync and project-wide event notifications."""

    def __init__(self) -> None:
        # key: "{project_id}:{file_id}" -> set of WebSocket
        self.doc_rooms: Dict[str, Set[WebSocket]] = {}
        # doc websocket -> user_id for revoking access on member removal
        self.doc_socket_users: Dict[WebSocket, str] = {}
        # latest binary sync states per doc room (list of raw Yjs sync update frames for replay)
        self.doc_updates: Dict[str, list[bytes]] = {}
        # live server-side Yjs CRDT docs & decoded plain-text mirrors per doc room
        self.doc_crdts: Dict[str, pycrdt.Doc] = {}
        self.doc_texts: Dict[str, str] = {}
        # latest awareness states per websocket in a doc room
        self.awareness_states: Dict[str, Dict[WebSocket, bytes]] = {}
        # project-level notification sockets: project_id -> set of WebSocket
        self.project_rooms: Dict[str, Set[WebSocket]] = {}
        # socket -> user_id mapping to handle multi-tab disconnect safely
        self.project_socket_users: Dict[str, Dict[WebSocket, str]] = {}
        # active users per project_id -> {user_id: {user_id, name, initials, active_file, color}}
        self.project_presence: Dict[str, Dict[str, Dict[str, Any]]] = {}
        # user-level real-time notification sockets: user_id -> set of WebSocket
        self.notification_sockets: Dict[str, Set[WebSocket]] = {}
        self._lock = asyncio.Lock()

    async def connect_user_notifications(self, user_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self.notification_sockets.setdefault(str(user_id), set()).add(websocket)

    async def disconnect_user_notifications(self, user_id: str, websocket: WebSocket) -> None:
        uid = str(user_id)
        async with self._lock:
            conns = self.notification_sockets.get(uid)
            if conns is not None:
                conns.discard(websocket)
                if not conns:
                    del self.notification_sockets[uid]

    def is_user_online(self, user_id: str) -> bool:
        uid = str(user_id)
        if self.notification_sockets.get(uid):
            return True
        for sock_map in self.project_socket_users.values():
            if uid in sock_map.values():
                return True
        if uid in self.doc_socket_users.values():
            return True
        return False

    async def push_user_notification(self, user_id: str, payload: Dict[str, Any]) -> None:
        uid = str(user_id)
        async with self._lock:
            targets = list(self.notification_sockets.get(uid, set()))
        for ws in targets:
            try:
                await ws.send_json(payload)
            except Exception:
                pass

    async def connect_doc(self, room_id: str, websocket: WebSocket, user_id: Optional[str] = None) -> None:
        await websocket.accept()
        async with self._lock:
            self.doc_rooms.setdefault(room_id, set()).add(websocket)
            if user_id:
                self.doc_socket_users[websocket] = str(user_id)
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
            self.doc_socket_users.pop(websocket, None)
            if room_id in self.doc_rooms:
                self.doc_rooms[room_id].discard(websocket)
                if not self.doc_rooms[room_id]:
                    del self.doc_rooms[room_id]
            if room_id in self.awareness_states:
                self.awareness_states[room_id].pop(websocket, None)

    def _apply_yjs_frame(self, room_id: str, payload: bytes) -> Optional[str]:
        """Decode a y-websocket sync update/step2 frame into the room's pycrdt Doc and return updated text."""
        try:
            dec = pycrdt.Decoder(payload)
            msg_type = dec.read_var_uint()
            if msg_type != 0:
                return None
            sub_type = dec.read_var_uint()
            if sub_type not in (1, 2):
                return None
            update = dec.read_message()
            if not update:
                return None
            doc = self.doc_crdts.get(room_id)
            if doc is None:
                doc = pycrdt.Doc()
                doc.get("monaco", type=pycrdt.Text)
                self.doc_crdts[room_id] = doc
            doc.apply_update(update)
            text_val = str(doc.get("monaco", type=pycrdt.Text))
            self.doc_texts[room_id] = text_val
            return text_val
        except Exception:
            return None

    def get_doc_text(self, room_id: str) -> Optional[str]:
        """Return the live server-decoded Yjs plain text if Yjs updates have been observed."""
        return self.doc_texts.get(room_id)

    async def apply_server_text_update(self, room_id: str, new_text: str) -> Optional[str]:
        """
        Apply a server-originated text update (e.g. Gemini AI file edit) into the room's
        authoritative Yjs CRDT document and broadcast the binary sync-update frame to all
        connected Yjs WebSocket peers without disconnecting anyone.
        """
        frame: Optional[bytes] = None
        peers: list[WebSocket] = []
        async with self._lock:
            doc = self.doc_crdts.get(room_id)
            if doc is None:
                doc = pycrdt.Doc()
                doc.get("monaco", type=pycrdt.Text)
                self.doc_crdts[room_id] = doc
            ytext = doc.get("monaco", type=pycrdt.Text)
            before_state = doc.get_state()
            ytext.clear()
            if new_text:
                ytext.insert(0, new_text)
            update_bytes = doc.get_update(before_state)
            frame = pycrdt.create_update_message(update_bytes)
            buf = self.doc_updates.setdefault(room_id, [])
            buf.append(frame)
            if len(buf) > 250:
                self.doc_updates[room_id] = buf[-250:]
            self.doc_texts[room_id] = str(ytext)
            peers = list(self.doc_rooms.get(room_id, set()))

        for peer in peers:
            try:
                await peer.send_bytes(frame)
            except Exception:
                pass
        return self.doc_texts.get(room_id)

    async def broadcast_doc_bytes(
        self,
        room_id: str,
        sender: WebSocket,
        payload: bytes,
        can_edit: bool = True,
    ) -> Optional[str]:
        """
        Relays Yjs protocol frames to peers in the same document room.
        y-websocket message types:
          0 = sync (step1=0, step2=1, update=2)
          1 = awareness
        Viewers (`can_edit=False`) cannot inject document update/sync-step2 frames.
        Returns decoded Y.Text string when a valid Yjs CRDT text update is applied.
        """
        if not payload:
            return None
        msg_type = payload[0]
        is_doc_mutation = msg_type == 0 and len(payload) > 1 and payload[1] in (1, 2)
        if is_doc_mutation and not can_edit:
            return None
        updated_text: Optional[str] = None
        async with self._lock:
            if is_doc_mutation:
                buf = self.doc_updates.setdefault(room_id, [])
                buf.append(payload)
                if len(buf) > 250:
                    self.doc_updates[room_id] = buf[-250:]
                updated_text = self._apply_yjs_frame(room_id, payload)
            elif msg_type == 1:
                self.awareness_states.setdefault(room_id, {})[sender] = payload
            peers = [ws for ws in self.doc_rooms.get(room_id, set()) if ws != sender]

        for peer in peers:
            try:
                await peer.send_bytes(payload)
            except Exception:
                pass
        return updated_text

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
                    raw = base64.b64decode(chunk.encode("ascii"))
                    frames.append(raw)
                    self._apply_yjs_frame(room_id, raw)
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
            self.project_socket_users.setdefault(project_id, {})[websocket] = uid
            self.project_presence.setdefault(project_id, {})[uid] = user_info
            presence_list = list(self.project_presence[project_id].values())
        await self.broadcast_project_event(
            project_id,
            {"type": "presence", "collaborators": presence_list},
        )

    async def disconnect_project(self, project_id: str, websocket: WebSocket, user_id: UUID | str) -> bool:
        uid = str(user_id)
        still_connected = False
        async with self._lock:
            if project_id in self.project_rooms:
                self.project_rooms[project_id].discard(websocket)
                if not self.project_rooms[project_id]:
                    del self.project_rooms[project_id]
            sock_map = self.project_socket_users.get(project_id)
            if sock_map is not None:
                sock_map.pop(websocket, None)
                still_connected = any(v == uid for v in sock_map.values())
                if not sock_map:
                    del self.project_socket_users[project_id]
            if not still_connected and project_id in self.project_presence:
                self.project_presence[project_id].pop(uid, None)
                if not self.project_presence[project_id]:
                    del self.project_presence[project_id]
            presence_list = list(self.project_presence.get(project_id, {}).values())
        await self.broadcast_project_event(
            project_id,
            {"type": "presence", "collaborators": presence_list},
        )
        return still_connected

    async def broadcast_project_event(
        self,
        project_id: str,
        event: Dict[str, Any],
        exclude_user_id: Optional[str] = None,
    ) -> None:
        async with self._lock:
            sock_map = self.project_socket_users.get(project_id, {})
            excl = str(exclude_user_id) if exclude_user_id else None
            peers = [
                ws
                for ws in self.project_rooms.get(project_id, set())
                if not excl or sock_map.get(ws) != excl
            ]
        for peer in peers:
            try:
                await peer.send_json(event)
            except Exception:
                pass

    async def kick_user_from_project(self, project_id: str, user_id: str) -> None:
        """Immediately revoke and close active project and Yjs WebSockets for a removed member."""
        pid = str(project_id)
        uid = str(user_id)
        to_close: list[WebSocket] = []
        async with self._lock:
            sock_map = self.project_socket_users.get(pid, {})
            for ws, mapped_uid in list(sock_map.items()):
                if mapped_uid == uid:
                    to_close.append(ws)
            prefix = f"{pid}:"
            for room_id, sockets in list(self.doc_rooms.items()):
                if room_id.startswith(prefix):
                    for ws in list(sockets):
                        if self.doc_socket_users.get(ws) == uid:
                            to_close.append(ws)
        for ws in to_close:
            try:
                await ws.close(code=4403)
            except Exception:
                pass

    async def send_to_project_user(
        self,
        project_id: str,
        user_id: str,
        event: Dict[str, Any],
    ) -> None:
        """Deliver a private project WebSocket event strictly to one authenticated user's connections."""
        uid = str(user_id)
        async with self._lock:
            sock_map = self.project_socket_users.get(project_id, {})
            targets = [ws for ws, mapped_uid in sock_map.items() if mapped_uid == uid]
        for ws in targets:
            try:
                await ws.send_json(event)
            except Exception:
                pass


collab_manager = CollaborationManager()
