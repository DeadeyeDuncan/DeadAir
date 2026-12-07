import wave
import numpy as np


def load_wav(path: str) -> np.ndarray:
    """Load a 16 kHz mono 8/16/24/32-bit PCM WAV as float32 in [-1, 1]."""
    with wave.open(path, "rb") as w:
        if w.getframerate() != 16000 or w.getnchannels() != 1:
            raise ValueError(f"{path}: need 16kHz mono, got "
                             f"{w.getframerate()}Hz/{w.getnchannels()}ch")
        width = w.getsampwidth()
        raw = w.readframes(w.getnframes())
    if width == 1:      # 8-bit WAV is unsigned, silence at 128
        x = np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0
        scale = 128.0
    elif width == 2:
        x = np.frombuffer(raw, dtype="<i2").astype(np.float32)
        scale = 32768.0
    elif width == 3:    # little-endian 3-byte samples: widen to int32, sign-extend
        b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3).astype(np.int32)
        v = b[:, 0] | (b[:, 1] << 8) | (b[:, 2] << 16)
        x = np.where(v >= 1 << 23, v - (1 << 24), v).astype(np.float32)
        scale = float(1 << 23)
    elif width == 4:
        x = np.frombuffer(raw, dtype="<i4").astype(np.float32)
        scale = float(1 << 31)
    else:
        raise ValueError(f"{path}: unsupported sample width {width} bytes "
                         f"(need 8, 16, 24 or 32-bit PCM)")
    return (x / scale).astype(np.float32)


def to_wav_bytes(audio: np.ndarray, sr: int = 16000) -> bytes:
    import io
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())
    return buf.getvalue()
