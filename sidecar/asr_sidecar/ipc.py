"""Newline-delimited JSON protocol. stdout is protocol-ONLY; logs go to stderr."""
import json
import sys
import threading

_emit_lock = threading.Lock()


def emit(obj: dict, stream=None) -> None:
    stream = stream if stream is not None else sys.stdout
    with _emit_lock:
        stream.write(json.dumps(obj, ensure_ascii=False) + "\n")
        stream.flush()


def read_commands(stream=None, err_stream=None):
    stream = stream if stream is not None else sys.stdin
    for line in stream:
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        # Not just JSONDecodeError: an overlong integer raises a plain
        # ValueError and very deep nesting a RecursionError. Either one
        # escaping here would end the generator — and the sidecar with it.
        except (ValueError, RecursionError):
            emit({"event": "error", "where": "ipc",
                  "message": f"bad json: {line[:80]}"},
                 stream=err_stream if err_stream is not None else sys.stdout)
            continue
        yield obj
