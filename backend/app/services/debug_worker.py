"""
Isolated Python Bdb Debug Worker (runs in a separate subprocess).
Communicates with the debugger service via line-delimited JSON over stdin/stdout.
"""
import bdb
import io
import json
import os
import sys
import traceback


def _safe_repr(val):
    try:
        if isinstance(val, (int, float, bool, type(None))):
            return val
        if isinstance(val, str):
            return val[:200]
        if isinstance(val, list):
            return f"List ({len(val)} items): {repr(val[:5])[:120]}"
        if isinstance(val, dict):
            keys = list(val.keys())[:5]
            return {str(k): _safe_repr(val[k]) for k in keys}
        return repr(val)[:160]
    except Exception:
        return "<unprintable>"


class CapturedOutput(io.TextIOBase):
    def __init__(self, emit_fn):
        self.emit_fn = emit_fn

    def write(self, s):
        if s:
            self.emit_fn("output", {"text": s})
        return len(s)

    def flush(self):
        pass


class IsolatedBdb(bdb.Bdb):
    def __init__(self, target_file: str, workdir: str, breakpoints: list[int]):
        super().__init__()
        self.target_file = os.path.realpath(target_file)
        self.workdir = os.path.realpath(workdir)
        self.current_frame = None
        self.pause_requested = False
        for bp in breakpoints:
            if bp > 0:
                self.set_break(self.target_file, bp)
        # When breakpoints are set, skip initial <module> stop unless line 1 has a breakpoint
        self._skip_entry = len(breakpoints) > 0

    def emit(self, event_type: str, payload: dict):
        msg = json.dumps({"event": event_type, **payload})
        sys.__stdout__.write(msg + "\n")
        sys.__stdout__.flush()

    def _is_user_frame(self, frame) -> bool:
        filename = os.path.realpath(frame.f_code.co_filename)
        return os.path.normcase(filename).startswith(os.path.normcase(self.workdir))

    def _collect_state(self, frame) -> dict:
        locals_dict = {}
        for k, v in frame.f_locals.items():
            if not k.startswith("__"):
                locals_dict[k] = _safe_repr(v)
        globals_dict = {}
        for k, v in frame.f_globals.items():
            if not k.startswith("__") and k not in locals_dict:
                globals_dict[k] = _safe_repr(v)

        stack = []
        f = frame
        while f is not None:
            fn = os.path.realpath(f.f_code.co_filename)
            if os.path.normcase(fn).startswith(os.path.normcase(self.workdir)):
                rel = os.path.relpath(fn, self.workdir).replace("\\", "/")
                stack.append({
                    "function": f.f_code.co_name,
                    "file": rel,
                    "line": f.f_lineno,
                })
            f = f.f_back

        return {
            "file": os.path.relpath(os.path.realpath(frame.f_code.co_filename), self.workdir).replace("\\", "/"),
            "line": frame.f_lineno,
            "variables": {"locals": locals_dict, "globals": globals_dict},
            "call_stack": stack,
        }

    def user_line(self, frame):
        if not self._is_user_frame(frame):
            return
        if self._skip_entry:
            self._skip_entry = False
            if not self.break_here(frame):
                self.set_continue()
                return
        self.current_frame = frame
        self.emit("paused", self._collect_state(frame))
        self._wait_for_command(frame)

    def user_exception(self, frame, exc_info):
        if not self._is_user_frame(frame):
            return
        exc_type, exc_val, _ = exc_info
        self.emit("output", {"text": f"[Exception] {exc_type.__name__}: {exc_val}\n"})

    def _wait_for_command(self, frame):
        while True:
            raw = sys.__stdin__.readline()
            if not raw:
                self.set_quit()
                return
            try:
                cmd = json.loads(raw.strip())
            except Exception:
                continue

            action = cmd.get("action")
            if action == "continue":
                self.set_continue()
                return
            elif action == "step_over":
                self.set_next(frame)
                return
            elif action == "step_into":
                self.set_step()
                return
            elif action == "step_out":
                self.set_return(frame)
                return
            elif action == "stop":
                self.set_quit()
                return
            elif action == "set_breakpoints":
                self.clear_all_breaks()
                for bp in cmd.get("breakpoints", []):
                    if isinstance(bp, int) and bp > 0:
                        self.set_break(self.target_file, bp)
                self.emit("breakpoints_updated", {"breakpoints": cmd.get("breakpoints", [])})
            elif action == "evaluate":
                expr = cmd.get("expression", "")
                try:
                    val = eval(expr, frame.f_globals, frame.f_locals)
                    self.emit("eval_result", {"expression": expr, "result": repr(val)})
                except Exception as exc:
                    self.emit("eval_result", {"expression": expr, "error": f"{type(exc).__name__}: {exc}"})


def main():
    if len(sys.argv) < 3:
        sys.exit(2)
    workdir = os.path.realpath(sys.argv[1])
    entry_file = os.path.realpath(sys.argv[2])
    breakpoints = json.loads(sys.argv[3]) if len(sys.argv) > 3 else []

    os.chdir(workdir)
    if workdir not in sys.path:
        sys.path.insert(0, workdir)

    dbg = IsolatedBdb(entry_file, workdir, breakpoints)
    cap = CapturedOutput(dbg.emit)
    old_stdout, old_stderr = sys.stdout, sys.stderr
    sys.stdout = cap
    sys.stderr = cap

    try:
        with open(entry_file, "r", encoding="utf-8") as f:
            source = f.read()
        code = compile(source, entry_file, "exec")
        dbg.emit("started", {"pid": os.getpid()})
        dbg.run(code, {"__name__": "__main__", "__file__": entry_file})
        dbg.emit("completed", {"exit_code": 0})
    except bdb.BdbQuit:
        dbg.emit("stopped", {"exit_code": 0})
    except Exception:
        dbg.emit("error", {"traceback": traceback.format_exc()})
    finally:
        sys.stdout = old_stdout
        sys.stderr = old_stderr


if __name__ == "__main__":
    main()
