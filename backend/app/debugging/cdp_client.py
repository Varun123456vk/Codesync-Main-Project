"""
Async Chrome DevTools Protocol (CDP) WebSocket client for Node.js Inspector.
Uses `websockets` (already in backend dependencies) without installing extra packages.
"""
import asyncio
import json
import logging
from typing import Any, Awaitable, Callable, Dict, List, Optional

import websockets

logger = logging.getLogger("codesync.debugging.cdp")


def _format_remote_object(obj: Optional[Dict[str, Any]]) -> tuple[str, str, Optional[str], bool]:
    """Extract (display_value, type_name, object_id, expandable) from a CDP RemoteObject."""
    if not obj:
        return "undefined", "undefined", None, False

    obj_type = str(obj.get("type") or "undefined")
    subtype = obj.get("subtype")
    display_type = f"{obj_type}" if not subtype else f"{obj_type} ({subtype})"

    if obj_type == "undefined":
        return "undefined", "undefined", None, False
    if subtype == "null":
        return "null", "null", None, False
    if obj_type in ("number", "boolean", "bigint"):
        if "unserializableValue" in obj:
            return str(obj["unserializableValue"]), obj_type, None, False
        return str(obj.get("value")), obj_type, None, False
    if obj_type == "string":
        raw = str(obj.get("value", ""))
        preview = raw if len(raw) <= 120 else raw[:117] + "..."
        return json.dumps(preview), "string", None, False
    if obj_type == "symbol":
        return str(obj.get("description") or "Symbol()"), "symbol", None, False
    if obj_type == "function":
        desc = str(obj.get("description") or "function()")
        first_line = desc.splitlines()[0][:80]
        return first_line, "function", None, False

    object_id = obj.get("objectId")
    desc = str(obj.get("description") or obj.get("className") or "Object")
    if subtype == "array":
        preview = obj.get("preview")
        if preview and isinstance(preview.get("properties"), list):
            items = ", ".join(
                str(p.get("value", "...")) for p in preview["properties"][:6]
            )
            suffix = ", ..." if preview.get("overflow") else ""
            return f"[{items}{suffix}]", "array", object_id, bool(object_id)
        return desc, "array", object_id, bool(object_id)

    preview = obj.get("preview")
    if preview and isinstance(preview.get("properties"), list):
        pairs = ", ".join(
            f"{p.get('name')}: {p.get('value', '...')}"
            for p in preview["properties"][:5]
        )
        suffix = ", ..." if preview.get("overflow") else ""
        return f"{{{pairs}{suffix}}}", display_type, object_id, bool(object_id)

    return desc, display_type, object_id, bool(object_id)


class NodeCDPClient:
    """Minimal async CDP WebSocket client tailored for Node.js Inspector debugging."""

    def __init__(
        self,
        ws_url: str,
        on_event: Callable[[str, Dict[str, Any]], Awaitable[None]],
    ) -> None:
        self.ws_url = ws_url
        self.on_event = on_event
        self._ws: Any = None
        self._cmd_id = 0
        self._pending: Dict[int, asyncio.Future[Dict[str, Any]]] = {}
        self._reader_task: Optional[asyncio.Task] = None
        self._closed = False

    async def connect(self) -> None:
        self._ws = await websockets.connect(self.ws_url, max_size=4 * 1024 * 1024)
        self._reader_task = asyncio.create_task(self._read_loop())

    async def close(self) -> None:
        self._closed = True
        for fut in list(self._pending.values()):
            if not fut.done():
                fut.cancel()
        self._pending.clear()
        if self._reader_task and not self._reader_task.done():
            self._reader_task.cancel()
        if self._ws is not None:
            try:
                await self._ws.close()
            except Exception:
                pass
            self._ws = None

    async def send_command(
        self,
        method: str,
        params: Optional[Dict[str, Any]] = None,
        timeout: float = 6.0,
    ) -> Dict[str, Any]:
        if self._closed or self._ws is None:
            raise RuntimeError("CDP connection is closed")

        self._cmd_id += 1
        cid = self._cmd_id
        loop = asyncio.get_running_loop()
        fut: asyncio.Future[Dict[str, Any]] = loop.create_future()
        self._pending[cid] = fut

        payload = {"id": cid, "method": method, "params": params or {}}
        try:
            await self._ws.send(json.dumps(payload))
            result = await asyncio.wait_for(fut, timeout=timeout)
            return result
        finally:
            self._pending.pop(cid, None)

    async def _read_loop(self) -> None:
        assert self._ws is not None
        try:
            async for raw in self._ws:
                try:
                    msg = json.loads(raw)
                except Exception:
                    continue

                if "id" in msg:
                    cid = msg["id"]
                    fut = self._pending.get(cid)
                    if fut and not fut.done():
                        if "error" in msg:
                            err_msg = msg["error"].get("message", "CDP error")
                            fut.set_exception(RuntimeError(err_msg))
                        else:
                            fut.set_result(msg.get("result") or {})
                elif "method" in msg:
                    method = msg["method"]
                    params = msg.get("params") or {}
                    try:
                        await self.on_event(method, params)
                    except Exception:
                        logger.exception("Error handling CDP event %s", method)
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            if not self._closed:
                logger.debug("CDP reader exited: %s", exc)
                try:
                    await self.on_event("Inspector.disconnected", {"reason": str(exc)})
                except Exception:
                    pass

    async def enable_debugging(self) -> None:
        await self.send_command("Runtime.enable")
        await self.send_command("Debugger.enable")
        await self.send_command("Debugger.setPauseOnExceptions", {"state": "none"})

    async def run_if_waiting(self) -> None:
        try:
            await self.send_command("Runtime.runIfWaitingForDebugger")
        except Exception:
            pass

    async def set_breakpoint_by_url(self, url_regex: str, line_1based: int) -> Dict[str, Any]:
        return await self.send_command(
            "Debugger.setBreakpointByUrl",
            {
                "lineNumber": max(0, line_1based - 1),
                "urlRegex": url_regex,
            },
        )

    async def remove_breakpoint(self, breakpoint_id: str) -> None:
        await self.send_command("Debugger.removeBreakpoint", {"breakpointId": breakpoint_id})

    async def resume(self) -> None:
        await self.send_command("Debugger.resume")

    async def pause(self) -> None:
        await self.send_command("Debugger.pause")

    async def step_over(self) -> None:
        await self.send_command("Debugger.stepOver")

    async def step_into(self) -> None:
        await self.send_command("Debugger.stepInto")

    async def step_out(self) -> None:
        await self.send_command("Debugger.stepOut")

    async def _resolve_object_children(
        self,
        object_id: str,
        depth: int,
        max_depth: int,
        max_props: int = 25,
    ) -> List[Dict[str, Any]]:
        if depth >= max_depth:
            return []
        try:
            res = await self.send_command(
                "Runtime.getProperties",
                {
                    "objectId": object_id,
                    "ownProperties": True,
                    "accessorPropertiesOnly": False,
                    "generatePreview": True,
                },
                timeout=3.0,
            )
        except Exception:
            return []

        nodes: List[Dict[str, Any]] = []
        for prop in (res.get("result") or [])[:max_props]:
            name = str(prop.get("name", ""))
            if name in ("__proto__", "length") and prop.get("enumerable") is False:
                continue
            if not prop.get("enumerable", True) and name.startswith("__"):
                continue
            val_obj = prop.get("value")
            if not val_obj:
                continue
            val_str, type_str, child_obj_id, expandable = _format_remote_object(val_obj)
            children: List[Dict[str, Any]] = []
            if expandable and child_obj_id and depth + 1 < max_depth:
                children = await self._resolve_object_children(
                    child_obj_id, depth + 1, max_depth, max_props=15
                )
            nodes.append(
                {
                    "name": name,
                    "value": val_str,
                    "type": type_str,
                    "subtype": val_obj.get("subtype"),
                    "expandable": expandable and len(children) > 0,
                    "children": children,
                }
            )
        return nodes

    async def extract_frame_variables(
        self,
        call_frame: Dict[str, Any],
        max_depth: int = 2,
    ) -> List[Dict[str, Any]]:
        """Retrieve local/closure/script scope variables (with expandable nested children)."""
        scopes = call_frame.get("scopeChain") or []
        collected: List[Dict[str, Any]] = []
        seen_names: set[str] = set()
        ignored_module_vars = {
            "exports",
            "require",
            "module",
            "__filename",
            "__dirname",
        }

        for scope in scopes:
            stype = str(scope.get("type") or "")
            if stype == "global":
                continue
            obj = scope.get("object") or {}
            obj_id = obj.get("objectId")
            if not obj_id:
                continue
            props = await self._resolve_object_children(obj_id, 0, max_depth, max_props=40)
            for item in props:
                name = item["name"]
                if name in ignored_module_vars or name in seen_names:
                    continue
                seen_names.add(name)
                collected.append(item)

        return collected
