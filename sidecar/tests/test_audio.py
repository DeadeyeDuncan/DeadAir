import struct
import wave

import numpy as np
import pytest

from asr_sidecar.audio import load_wav


def _write_wav(path, width, frames, rate=16000, channels=1):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(width)
        w.setframerate(rate)
        w.writeframes(frames)
    return str(path)


def _check(path, expected):
    audio = load_wav(path)
    assert audio.dtype == np.float32
    assert len(audio) == len(expected)
    np.testing.assert_allclose(audio, np.array(expected, dtype=np.float32),
                               rtol=0, atol=1e-7)
    assert np.all(audio >= -1.0) and np.all(audio <= 1.0)


def test_8bit_unsigned(tmp_path):
    # 8-bit WAV is unsigned with silence at 128.
    path = _write_wav(tmp_path / "a.wav", 1, bytes([255, 128, 0, 192]))
    _check(path, [127 / 128, 0.0, -1.0, 0.5])


def test_16bit_signed(tmp_path):
    samples = [32767, 0, -32768, 16384]
    path = _write_wav(tmp_path / "a.wav", 2, struct.pack("<4h", *samples))
    _check(path, [32767 / 32768, 0.0, -1.0, 0.5])


def test_24bit_signed_little_endian(tmp_path):
    samples = [2**23 - 1, 0, -2**23, 2**22, -1]
    raw = b"".join(s.to_bytes(3, "little", signed=True) for s in samples)
    path = _write_wav(tmp_path / "a.wav", 3, raw)
    _check(path, [(2**23 - 1) / 2**23, 0.0, -1.0, 0.5, -1 / 2**23])


def test_32bit_signed(tmp_path):
    samples = [2**31 - 1, 0, -2**31, 2**30]
    path = _write_wav(tmp_path / "a.wav", 4, struct.pack("<4i", *samples))
    _check(path, [(2**31 - 1) / 2**31, 0.0, -1.0, 0.5])


def test_unsupported_width_names_it(tmp_path):
    # wave won't write a 5-byte width, so build the header by hand (40-bit PCM).
    data = bytes(10)  # two frames
    fmt = struct.pack("<HHIIHH", 1, 1, 16000, 16000 * 5, 5, 40)
    body = (b"WAVE" + b"fmt " + struct.pack("<I", len(fmt)) + fmt
            + b"data" + struct.pack("<I", len(data)) + data)
    path = tmp_path / "a.wav"
    path.write_bytes(b"RIFF" + struct.pack("<I", len(body)) + body)
    with pytest.raises(ValueError, match="sample width 5"):
        load_wav(str(path))


def test_still_requires_16k_mono(tmp_path):
    path = _write_wav(tmp_path / "a.wav", 2, bytes(8), rate=44100)
    with pytest.raises(ValueError, match="need 16kHz mono, got 44100Hz/1ch"):
        load_wav(path)
    path = _write_wav(tmp_path / "b.wav", 2, bytes(8), channels=2)
    with pytest.raises(ValueError, match="need 16kHz mono, got 16000Hz/2ch"):
        load_wav(path)
