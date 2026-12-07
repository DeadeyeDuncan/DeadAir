"""Newline-delimited JSON protocol. stdout is protocol-ONLY; logs go to stderr."""
import json
import sys
import threading

_emit_lock = threading.Lock()


def emit(obj: dict, stream=None) -> None:
    stream = stream if stream is not None else sys.stdout
    with _emit_lock:
        # ASCII-escaped (\uXXXX) on purpose: on Windows a piped stdout uses
        # the ANSI codepage unless UTF-8 mode is on, and a raw non-ASCII char
        # (a path under a non-Latin user folder, a transcript) would raise
        # UnicodeEncodeError here — from the error handler too, ending the
        # loop. The escapes are lossless; the host's JSON parser decodes them.
        stream.write(json.dumps(obj) + "\n")
        stream.flush()


def read_commands(stream=None, err_stream=None):
    if stream is None:
        stream = sys.stdin
        # On Windows a piped stdin uses the ANSI codepage unless UTF-8 mode
        # is on, and a byte it can't decode would raise UnicodeDecodeError
        # from the iterator below — ending the generator and the sidecar.
        # Replaced with U+FFFD, the line is answered as bad json instead.
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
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
