"""Bug sweep: one bad command must never end the sidecar's command loop.

Any single line on stdin — valid JSON that isn't an object, or JSON that
json.loads rejects with something other than JSONDecodeError — used to raise
out of main()'s read loop, so the sidecar exited and every later command was
lost. Each must now answer with an {"event":"error","where":"ipc"} event and
the loop must go on to the next command. `shutdown` still ends the loop.

Drives main() end to end with a fake stdin/stdout (real read_commands and
real emit), so the ipc-layer path is covered too."""
import io
import json
import sys

import numpy as np
import pytest

import asr_sidecar.__main__ as main_mod


class _FakeEngine:
    name = "cpu"

    def close(self):
        pass


class _FakeCapture:
    def cancel(self):
        pass

    def start(self):
        pass

    def stop(self):
        return np.zeros(0, dtype=np.float32)


def _run(monkeypatch, lines):
    """Feed `lines` to main() as stdin; return the emitted events."""
    monkeypatch.setattr(main_mod, "create_engine", lambda cfg, emit: _FakeEngine())
    monkeypatch.setattr(main_mod, "MicCapture", lambda mic: _FakeCapture())
    monkeypatch.setattr(main_mod, "WaveformEmitter", lambda emit: type(
        "L", (), {"on_block": None})())
    out = io.StringIO()
    monkeypatch.setattr(sys, "stdin", io.StringIO("".join(l + "\n" for l in lines)))
    monkeypatch.setattr(sys, "stdout", out)
    main_mod.main()
    return [json.loads(l) for l in out.getvalue().splitlines()]


BAD_LINES = [
    pytest.param("[1]", id="array"),
    pytest.param('"x"', id="string"),
    pytest.param("5", id="number"),
    pytest.param("null", id="null"),
    pytest.param("true", id="bool"),
    # json.loads raises ValueError (not JSONDecodeError) past the int-digit limit
    pytest.param("1" * 5000, id="overlong-int"),
    # json.loads raises RecursionError on very deep nesting
    pytest.param("[" * 100000, id="deep-nesting"),
]


@pytest.mark.parametrize("bad", BAD_LINES)
def test_bad_command_emits_ipc_error_and_loop_continues(monkeypatch, bad):
    events = _run(monkeypatch, [
        bad,
        '{"cmd": "bogus"}',      # proves the loop is still reading
        '{"cmd": "shutdown"}',   # still ends the loop
        '{"cmd": "after"}',      # must never be processed
    ])
    errors = [e for e in events if e.get("event") == "error"]
    assert len(errors) == 2, events
    assert errors[0]["where"] == "ipc"
    assert errors[0]["message"]
    assert errors[1] == {"event": "error", "where": "ipc",
                         "message": "unknown cmd: bogus"}


@pytest.mark.parametrize("bad", ["[1]", '"x"', "5", "null", "true"])
def test_non_object_command_message(monkeypatch, bad):
    events = _run(monkeypatch, [bad, '{"cmd": "shutdown"}'])
    assert events == [{"event": "error", "where": "ipc",
                       "message": "bad command: expected a JSON object"}]


def test_valid_commands_still_work_after_bad_ones(monkeypatch):
    events = _run(monkeypatch, [
        "[1]",
        "1" * 5000,
        '{"cmd": "config", "engine": "cpu"}',
        '{"cmd": "start"}',
        '{"cmd": "stop"}',
        '{"cmd": "shutdown"}',
    ])
    kinds = [e["event"] for e in events]
    assert kinds == ["error", "error", "ready", "recording", "empty"], events
    assert events[2] == {"event": "ready", "engine": "cpu", "model": "small"}


def test_non_ascii_error_message_on_cp1252_stdout_keeps_loop_alive(monkeypatch):
    # On Windows a piped stdout uses the ANSI codepage (cp1252 and the like)
    # unless UTF-8 mode is on. A handler error whose message holds characters
    # that codepage can't encode (here a path under a non-Latin user folder)
    # used to make the except handler's own emit raise UnicodeEncodeError —
    # ending the loop. Protocol output must be ASCII-escaped JSON.
    monkeypatch.setattr(main_mod, "create_engine", lambda cfg, emit: _FakeEngine())
    raw = io.BytesIO()
    out = io.TextIOWrapper(raw, encoding="cp1252", newline="\n")
    path = "C:\\Users\\日本\\missing.wav"
    lines = [json.dumps({"cmd": "transcribe_wav", "path": path}),
             '{"cmd": "bogus"}',
             '{"cmd": "shutdown"}']
    monkeypatch.setattr(sys, "stdin", io.StringIO("".join(l + "\n" for l in lines)))
    monkeypatch.setattr(sys, "stdout", out)
    main_mod.main()
    out.flush()
    events = [json.loads(l) for l in raw.getvalue().decode("ascii").splitlines()]
    assert len(events) == 2, events
    assert events[0]["event"] == "error" and events[0]["where"] == "asr"
    assert "日本" in events[0]["message"]
    assert events[1] == {"event": "error", "where": "ipc",
                         "message": "unknown cmd: bogus"}


def test_undecodable_stdin_byte_keeps_loop_alive(monkeypatch):
    # On Windows a piped stdin uses the ANSI codepage (cp1252 and the like)
    # unless UTF-8 mode is on. A byte that codepage can't decode (0x81 is
    # unassigned in cp1252) used to raise UnicodeDecodeError out of the stdin
    # iterator — ending read_commands and main() with it. It must become a
    # "bad json" ipc error and the loop must answer the next command.
    monkeypatch.setattr(main_mod, "create_engine", lambda cfg, emit: _FakeEngine())
    stdin = io.TextIOWrapper(
        io.BytesIO(b'\x81\n{"cmd": "bogus"}\n{"cmd": "shutdown"}\n'),
        encoding="cp1252")
    out = io.StringIO()
    monkeypatch.setattr(sys, "stdin", stdin)
    monkeypatch.setattr(sys, "stdout", out)
    main_mod.main()
    events = [json.loads(l) for l in out.getvalue().splitlines()]
    assert len(events) == 2, events
    assert events[0]["event"] == "error" and events[0]["where"] == "ipc"
    assert events[0]["message"].startswith("bad json")
    assert events[1] == {"event": "error", "where": "ipc",
                         "message": "unknown cmd: bogus"}
