"""Offline neural text-to-speech narration for library content."""

from __future__ import annotations

from collections.abc import Callable
from functools import lru_cache
import io
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
from urllib.request import urlopen
import wave


class VoiceNarrationError(RuntimeError):
    """Raised when local neural text-to-speech cannot create playable narration."""


DEFAULT_PIPER_VOICE = "en_US-lessac-medium"
DEFAULT_KOKORO_VOICE = "kokoro/af_heart"
KOKORO_BUNDLE = "kokoro-multi-lang-v1_0"
KOKORO_DOWNLOAD_URL = (
    "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/"
    f"{KOKORO_BUNDLE}.tar.bz2"
)
# Speaker IDs belong to this specific v1.0 bundle, not other Kokoro exports.
KOKORO_VOICES = {
    "af_heart": (3, "Heart · US English"),
    "af_bella": (2, "Bella · US English"),
    "am_michael": (16, "Michael · US English"),
    "bf_emma": (21, "Emma · British English"),
    "bm_george": (26, "George · British English"),
    "zf_xiaoxiao": (47, "Xiaoxiao · Mandarin"),
    "zm_yunxi": (50, "Yunxi · Mandarin"),
}
_KOKORO_LOCK = threading.Lock()
NARRATION_CHUNK_CHARS = 320
MINIMUM_RECOVERY_CHARS = 48
MAXIMUM_RECOVERY_DEPTH = 4


def _voice_models_root() -> Path:
    """Keep downloaded neural voices outside the tracked source tree."""
    return Path(__file__).resolve().parents[1] / "models" / "piper"


def _installed_voice_models() -> dict[str, Path]:
    root = _voice_models_root()
    if not root.is_dir():
        return {}
    models: dict[str, Path] = {}
    for candidate in root.rglob("*.onnx"):
        config_path = candidate.with_suffix(candidate.suffix + ".json")
        if config_path.is_file():
            name = candidate.relative_to(root).with_suffix("").as_posix()
            models[name] = candidate
    return dict(sorted(models.items(), key=lambda item: item[0].casefold()))


def local_voice_options() -> tuple[str, ...]:
    """Prefer installed Kokoro voices, retaining manually added Piper models."""
    natural = tuple(f"kokoro/{name}" for name in KOKORO_VOICES) if _kokoro_installed() else ()
    return natural + tuple(_installed_voice_models())


def voice_label(voice: str) -> str:
    if voice.startswith("kokoro/"):
        entry = KOKORO_VOICES.get(voice.removeprefix("kokoro/"))
        if entry:
            return f"Kokoro · {entry[1]}"
    return f"Piper · {voice}"


def _kokoro_root() -> Path:
    return _voice_models_root().parent / "kokoro" / KOKORO_BUNDLE


def _kokoro_installed(root: Path | None = None) -> bool:
    root = root or _kokoro_root()
    return all((root / name).is_file() and (root / name).stat().st_size > 0 for name in (
        "model.onnx", "voices.bin", "tokens.txt", "lexicon-us-en.txt", "lexicon-zh.txt",
    )) and (root / "espeak-ng-data" / "en_dict").is_file()


def install_natural_voice() -> Path:
    """Install a complete Kokoro bundle atomically; synthesis never downloads."""
    try:
        import sherpa_onnx  # noqa: F401
    except ImportError as exc:
        raise VoiceNarrationError(
            "The Kokoro runtime is not installed. Update the app dependencies, then restart it."
        ) from exc
    with _KOKORO_LOCK:
        root = _kokoro_root()
        if _kokoro_installed(root):
            return root
        if root.exists():
            raise VoiceNarrationError(
                f"An incomplete Kokoro model exists at {root}. Move it aside and retry installation."
            )
        root.parent.mkdir(parents=True, exist_ok=True)
        try:
            with tempfile.TemporaryDirectory(dir=root.parent) as directory:
                staging = Path(directory).resolve()
                archive_path = staging / "model.tar.bz2"
                with urlopen(KOKORO_DOWNLOAD_URL, timeout=60) as response, archive_path.open("wb") as output:
                    shutil.copyfileobj(response, output)
                with tarfile.open(archive_path, "r:bz2") as archive:
                    for member in archive:
                        target = (staging / member.name).resolve()
                        if not target.is_relative_to(staging / KOKORO_BUNDLE) or not (member.isdir() or member.isfile()):
                            raise VoiceNarrationError("The Kokoro download contains an unexpected archive entry.")
                        if member.isdir():
                            target.mkdir(parents=True, exist_ok=True)
                        else:
                            target.parent.mkdir(parents=True, exist_ok=True)
                            source = archive.extractfile(member)
                            if source is None:
                                raise VoiceNarrationError("The Kokoro archive contains an unreadable file.")
                            with source, target.open("wb") as output:
                                shutil.copyfileobj(source, output)
                extracted = staging / KOKORO_BUNDLE
                if not _kokoro_installed(extracted):
                    raise VoiceNarrationError("The Kokoro download is incomplete. Try installation again.")
                extracted.rename(root)
        except VoiceNarrationError:
            raise
        except (OSError, tarfile.TarError, EOFError) as exc:
            raise VoiceNarrationError(f"Could not install the Kokoro voice model: {exc}") from exc
        _load_kokoro_voice.cache_clear()
        return root


def neural_voice_setup_message() -> str | None:
    """Explain the one-time local setup required before narration can run."""
    if _kokoro_installed():
        try:
            import sherpa_onnx  # noqa: F401
            return None
        except ImportError:
            if not _installed_voice_models():
                return "The Kokoro runtime is not installed. Update the app dependencies, then restart it."
    try:
        import piper  # noqa: F401
    except ImportError:
        return "The Piper neural voice runtime is not installed. Update the app dependencies, then restart it."
    if not local_voice_options():
        root = _voice_models_root()
        return (
            "No Piper voice model is installed yet. Install the bundled English voice below, "
            f"or place a Piper .onnx model and its matching .onnx.json file in {root}."
        )
    return None


def install_default_voice() -> Path:
    """Download the default open-source Piper voice after an explicit UI request."""
    try:
        import piper  # noqa: F401
    except ImportError as exc:
        raise VoiceNarrationError(
            "The Piper neural voice runtime is not installed. Update dependencies and restart the app."
        ) from exc

    root = _voice_models_root()
    root.mkdir(parents=True, exist_ok=True)
    command = [
        sys.executable,
        "-m",
        "piper.download_voices",
        DEFAULT_PIPER_VOICE,
        "--download-dir",
        str(root),
    ]
    try:
        subprocess.run(command, check=True, capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired as exc:
        raise VoiceNarrationError("Downloading the neural voice model took too long. Try again later.") from exc
    except OSError as exc:
        raise VoiceNarrationError(f"Could not start the Piper voice download: {exc}") from exc
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or "").strip()
        suffix = f" Details: {detail}" if detail else ""
        raise VoiceNarrationError(f"Could not download the Piper voice model.{suffix}") from exc

    model_path = root / f"{DEFAULT_PIPER_VOICE}.onnx"
    config_path = model_path.with_suffix(model_path.suffix + ".json")
    if not model_path.is_file() or not config_path.is_file():
        raise VoiceNarrationError("Piper finished without saving a complete voice model. Try the download again.")
    _load_piper_voice.cache_clear()
    return model_path


def prepare_narration(text: str, maximum_chars: int | None = None) -> tuple[str, bool]:
    """Normalize narration, clipping only when a caller supplies an explicit limit."""
    normalized = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]+", " ", text)
    normalized = re.sub(r"\s+", " ", normalized).strip()
    if not normalized:
        raise VoiceNarrationError("There is no extractable text available to narrate.")
    if maximum_chars is None or len(normalized) <= maximum_chars:
        return normalized, False
    boundary = normalized.rfind(" ", 0, maximum_chars)
    if boundary < maximum_chars // 2:
        boundary = maximum_chars
    return normalized[:boundary].rstrip(" ,;:") + "…", True


def _narration_chunks(text: str, limit: int = NARRATION_CHUNK_CHARS) -> list[str]:
    """Keep every character while splitting at sentence or word boundaries."""
    chunks = []
    while len(text) > limit:
        boundary = max(text.rfind(mark, 0, limit) + 1 for mark in ".!?。！？")
        if boundary < limit // 2:
            boundary = text.rfind(" ", 0, limit)
        if boundary <= 0:
            boundary = limit
        chunks.append(text[:boundary].strip())
        text = text[boundary:].strip()
    if text:
        chunks.append(text)
    return chunks


def wav_duration_seconds(audio: bytes) -> float:
    """Return the playable duration of a validated in-memory WAV."""
    try:
        with wave.open(io.BytesIO(audio), "rb") as wav:
            if wav.getframerate() <= 0:
                raise VoiceNarrationError("The voice model returned audio with an invalid sample rate.")
            return wav.getnframes() / wav.getframerate()
    except (wave.Error, EOFError) as exc:
        raise VoiceNarrationError("The voice model returned an invalid WAV audio file.") from exc


def _minimum_duration_seconds(text: str) -> float:
    """Estimate a conservative floor that still detects a two-word truncation."""
    cjk_characters = len(re.findall(r"[\u3400-\u9fff\uf900-\ufaff]", text))
    without_cjk = re.sub(r"[\u3400-\u9fff\uf900-\ufaff]", " ", text)
    words = len(re.findall(r"\b[\w']+\b", without_cjk, flags=re.UNICODE))
    # Allow substantial room for abbreviations, punctuation, URLs, and fast voices.
    expected = words * 60 / 175 + cjk_characters / 4.5
    return max(0.18, expected * 0.42)


def _validate_segment_completion(text: str, audio: bytes) -> None:
    duration = wav_duration_seconds(audio)
    minimum = _minimum_duration_seconds(text)
    if duration < minimum:
        raise VoiceNarrationError(
            f"The voice model stopped early ({duration:.1f}s generated; at least {minimum:.1f}s expected)."
        )


def _split_for_recovery(text: str) -> list[str]:
    """Split a failed segment more aggressively without dropping any words."""
    target = max(MINIMUM_RECOVERY_CHARS, len(text) // 2)
    pieces = _narration_chunks(text, target)
    if len(pieces) > 1:
        return pieces
    midpoint = len(text) // 2
    right_boundary = text.find(" ", midpoint)
    left_boundary = text.rfind(" ", 0, midpoint)
    boundary = right_boundary if 0 < right_boundary < len(text) else left_boundary
    if boundary <= 0:
        boundary = midpoint
    return [part.strip() for part in (text[:boundary], text[boundary:]) if part.strip()]


def _synthesize_complete_segment(
    text: str,
    engine: Callable[[str, str], bytes],
    voice: str,
    *,
    depth: int = 0,
) -> list[bytes]:
    """Synthesize one segment, recursively shrinking it if a model truncates."""
    last_error: VoiceNarrationError | None = None
    for _attempt in range(2):
        try:
            audio = engine(text, voice)
            _validate_segment_completion(text, audio)
            return [audio]
        except VoiceNarrationError as exc:
            last_error = exc

    if depth < MAXIMUM_RECOVERY_DEPTH and len(text) > MINIMUM_RECOVERY_CHARS:
        pieces = _split_for_recovery(text)
        if len(pieces) > 1:
            recovered: list[bytes] = []
            for piece in pieces:
                recovered.extend(
                    _synthesize_complete_segment(piece, engine, voice, depth=depth + 1)
                )
            return recovered

    detail = str(last_error) if last_error else "unknown neural voice-model failure"
    raise VoiceNarrationError(f"The narration segment could not be completed: {detail}")


def _join_wav_segments(segments: list[bytes]) -> bytes:
    """Combine decoded PCM frames so browsers receive one valid WAV container."""
    if not segments:
        raise VoiceNarrationError("The voice model did not return any narration segments.")
    output = io.BytesIO()
    with wave.open(output, "wb") as joined:
        parameters: tuple[int, int, int] | None = None
        for audio in segments:
            try:
                with wave.open(io.BytesIO(audio), "rb") as wav:
                    current = (wav.getnchannels(), wav.getsampwidth(), wav.getframerate())
                    if parameters is None:
                        parameters = current
                        joined.setnchannels(current[0])
                        joined.setsampwidth(current[1])
                        joined.setframerate(current[2])
                        joined.setcomptype("NONE", "not compressed")
                    elif current != parameters:
                        raise VoiceNarrationError(
                            "The voice model changed audio format between narration segments."
                        )
                    joined.writeframes(wav.readframes(wav.getnframes()))
            except (wave.Error, EOFError) as exc:
                raise VoiceNarrationError("The voice model returned an invalid WAV audio segment.") from exc
    return output.getvalue()


def _piper_voice_path(voice: str) -> Path:
    model_path = _installed_voice_models().get(voice)
    if model_path is None:
        raise VoiceNarrationError(
            f"The Piper voice '{voice}' is not installed. Choose an available neural voice model."
        )
    return model_path


@lru_cache(maxsize=4)
def _load_piper_voice(model_path: str) -> object:
    try:
        from piper import PiperVoice
    except ImportError as exc:
        raise VoiceNarrationError(
            "The Piper neural voice runtime is not installed. Update dependencies and restart the app."
        ) from exc
    try:
        return PiperVoice.load(model_path)
    except Exception as exc:
        raise VoiceNarrationError(f"Could not load the Piper voice model: {exc}") from exc


def _piper_safe_text(text: str) -> str:
    """Keep document text from opting into Piper's raw-phoneme syntax."""
    return text.replace("[[", "open bracket open bracket").replace(
        "]]", "close bracket close bracket"
    )


def _validate_wav_bytes(audio: bytes) -> bytes:
    if len(audio) < 44 or not audio.startswith(b"RIFF") or audio[8:12] != b"WAVE":
        raise VoiceNarrationError("The voice model returned an invalid WAV audio file.")
    try:
        with wave.open(io.BytesIO(audio), "rb") as wav:
            if wav.getcomptype() != "NONE" or wav.getsampwidth() != 2:
                raise VoiceNarrationError("The voice model returned unsupported audio.")
            frames = wav.readframes(wav.getnframes())
            expected = wav.getnframes() * wav.getnchannels() * wav.getsampwidth()
            if not expected or len(frames) != expected:
                raise VoiceNarrationError("The voice model produced empty or incomplete audio.")
            if not any(frames):
                raise VoiceNarrationError("The voice model produced silent audio.")
            # Rewrite a standard PCM WAV, removing model/runtime-specific chunks.
            output = io.BytesIO()
            with wave.open(output, "wb") as clean:
                clean.setparams(wav.getparams())
                clean.writeframes(frames)
            return output.getvalue()
    except (wave.Error, EOFError) as exc:
        raise VoiceNarrationError("The voice model returned an invalid WAV audio file.") from exc


def _read_wav(path: Path) -> bytes:
    """Read and validate a WAV file; retained for filesystem-level validation tests."""
    try:
        return _validate_wav_bytes(path.read_bytes())
    except OSError as exc:
        raise VoiceNarrationError(f"The voice model did not produce an audio file: {exc}") from exc


def _synthesize_with_piper(text: str, voice: str) -> bytes:
    model_path = _piper_voice_path(voice)
    model = _load_piper_voice(str(model_path))
    sample_rate = int(getattr(getattr(model, "config", None), "sample_rate", 0))
    if sample_rate <= 0:
        raise VoiceNarrationError("The Piper voice model has an invalid sample rate.")
    output = io.BytesIO()
    try:
        with wave.open(output, "wb") as wav:
            # Piper otherwise sets the WAV header lazily. Initializing it here
            # converts a punctuation-only model response into a clear empty-audio
            # error instead of a low-level wave-module exception.
            wav.setnchannels(1)
            wav.setsampwidth(2)
            wav.setframerate(sample_rate)
            getattr(model, "synthesize_wav")(_piper_safe_text(text), wav, set_wav_format=False)
    except VoiceNarrationError:
        raise
    except Exception as exc:
        raise VoiceNarrationError(f"The Piper voice model could not create narration: {exc}") from exc
    return _validate_wav_bytes(output.getvalue())


@lru_cache(maxsize=1)
def _load_kokoro_voice(model_root: str) -> object:
    try:
        import sherpa_onnx
        root = Path(model_root)
        config = sherpa_onnx.OfflineTtsConfig(
            model=sherpa_onnx.OfflineTtsModelConfig(
                kokoro=sherpa_onnx.OfflineTtsKokoroModelConfig(
                    model=str(root / "model.onnx"),
                    voices=str(root / "voices.bin"),
                    tokens=str(root / "tokens.txt"),
                    data_dir=str(root / "espeak-ng-data"),
                    lexicon=",".join(str(root / name) for name in ("lexicon-us-en.txt", "lexicon-zh.txt")),
                ),
                num_threads=2,
                provider="cpu",
            ),
            max_num_sentences=1,
        )
        if not config.validate():
            raise VoiceNarrationError("The Kokoro model configuration is incomplete. Reinstall the voice model.")
        return sherpa_onnx.OfflineTts(config)
    except ImportError as exc:
        raise VoiceNarrationError("The Kokoro runtime is not installed. Update dependencies and restart the app.") from exc
    except VoiceNarrationError:
        raise
    except Exception as exc:
        raise VoiceNarrationError(f"Could not load the Kokoro voice model: {exc}") from exc


def _validate_kokoro_voice(voice: str) -> int:
    entry = KOKORO_VOICES.get(voice.removeprefix("kokoro/"))
    if entry is None:
        raise VoiceNarrationError(f"Unknown Kokoro voice '{voice}'. Choose an installed voice.")
    if not _kokoro_installed():
        raise VoiceNarrationError("The Kokoro model is not installed. Select Install natural voices first.")
    return entry[0]


def _synthesize_with_kokoro(text: str, voice: str) -> bytes:
    speaker = _validate_kokoro_voice(voice)
    try:
        import numpy as np
        with _KOKORO_LOCK:
            model = _load_kokoro_voice(str(_kokoro_root()))
            audio = model.generate(text, sid=speaker, speed=1.0)
        samples = np.asarray(audio.samples, dtype=np.float32)
        if samples.ndim != 1 or not samples.size or not np.isfinite(samples).all() or audio.sample_rate <= 0:
            raise VoiceNarrationError("Kokoro returned empty or invalid audio samples.")
        pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2").tobytes()
        output = io.BytesIO()
        with wave.open(output, "wb") as wav:
            wav.setparams((1, 2, int(audio.sample_rate), 0, "NONE", "not compressed"))
            wav.writeframes(pcm)
        return _validate_wav_bytes(output.getvalue())
    except VoiceNarrationError:
        raise
    except Exception as exc:
        raise VoiceNarrationError(f"Kokoro could not create narration: {exc}") from exc


def synthesize_speech(text: str, voice: str | None = None) -> bytes:
    """Synthesize all text locally and return one complete PCM WAV."""
    narration, _ = prepare_narration(text)
    if voice is None:
        options = local_voice_options()
        voice = next(
            (preferred for preferred in (DEFAULT_KOKORO_VOICE, DEFAULT_PIPER_VOICE) if preferred in options),
            options[0] if options else DEFAULT_PIPER_VOICE,
        )
    # Resolve the voice before consuming time on chunk synthesis, so a missing
    # model is reported once with an actionable message.
    if voice.startswith("kokoro/"):
        _validate_kokoro_voice(voice)
        engine = _synthesize_with_kokoro
    else:
        _piper_voice_path(voice)
        engine = _synthesize_with_piper
    chunks = _narration_chunks(narration)
    segments: list[bytes] = []
    for index, chunk in enumerate(chunks, start=1):
        try:
            segments.extend(_synthesize_complete_segment(chunk, engine, voice))
        except VoiceNarrationError as exc:
            raise VoiceNarrationError(
                f"Narration part {index} of {len(chunks)} failed: {exc}"
            ) from exc
    completed = _join_wav_segments(segments)
    _validate_segment_completion(narration, completed)
    return completed
