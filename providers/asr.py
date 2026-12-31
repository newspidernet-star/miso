#!/usr/bin/env python3
"""Pluggable ASR providers for Miso.

Supported `MISO_ASR_PROVIDER` values:
- `local_sherpa` (default, 0-key local CPU SenseVoice INT8 via sherpa-onnx)
- `openai_compatible` (OpenAI, Groq, SiliconFlow, faster-whisper-server, whisper.cpp, etc.)
- `dashscope` (Alibaba Cloud Bailian fun-asr-flash)
- `none` (skip ASR cleanly)
"""
from __future__ import annotations

import base64
import importlib.util
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import urllib.error
import urllib.request
import uuid
import wave
from pathlib import Path
from typing import Any

APP_ROOT = Path(__file__).resolve().parent.parent
DATA_ROOT = Path(os.environ.get("MISO_DATA_ROOT", APP_ROOT / "data"))
MODELS_ROOT = Path(os.environ.get("MISO_MODELS_ROOT", DATA_ROOT / "models" / "asr"))

SENSEVOICE_DIR_NAME = "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17"
SENSEVOICE_ARCHIVE = f"{SENSEVOICE_DIR_NAME}.tar.bz2"
SENSEVOICE_URLS = [
    # Official GitHub release (works globally)
    f"https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/{SENSEVOICE_ARCHIVE}",
    # China-friendly mirror fallback (HF-Mirror)
    f"https://hf-mirror.com/csukuangfj/{SENSEVOICE_DIR_NAME}/resolve/main/model.int8.onnx",
]

_SHERPA_RECOGNIZER = None


def resolve_asr_provider(explicit: str | None = None) -> str:
    raw = (explicit or os.environ.get("MISO_ASR_PROVIDER") or "local_sherpa").strip().lower()
    if raw in ("", "auto"):
        if os.environ.get("MISO_ASR_BASE_URL", "").strip():
            return "openai_compatible"
        if os.environ.get("DASHSCOPE_API_KEY", "").strip():
            return "dashscope"
        return "local_sherpa"
    if raw == "real":
        # Backward compatibility with legacy worker calls
        if os.environ.get("DASHSCOPE_API_KEY", "").strip():
            return "dashscope"
        if os.environ.get("MISO_ASR_BASE_URL", "").strip():
            return "openai_compatible"
        return "local_sherpa"
    return raw


def _model_dir_ready(model_dir: Path) -> bool:
    return (model_dir / "model.int8.onnx").is_file() and (model_dir / "tokens.txt").is_file()


def check_asr_provider(provider: str | None = None) -> dict[str, Any]:
    name = resolve_asr_provider(provider)
    ffmpeg = shutil.which("ffmpeg")
    if name == "none":
        return {"ok": True, "provider": "none", "ffmpeg": bool(ffmpeg), "summary": "已关闭自动转写（MISO_ASR_PROVIDER=none）"}
    if name == "local_sherpa":
        has_pkg = importlib.util.find_spec("sherpa_onnx") is not None
        model_dir = MODELS_ROOT / SENSEVOICE_DIR_NAME
        has_model = _model_dir_ready(model_dir)
        if not has_pkg:
            return {
                "ok": False,
                "provider": "local_sherpa",
                "ffmpeg": bool(ffmpeg),
                "model_ready": has_model,
                "summary": "未安装 sherpa-onnx（运行 pip install sherpa-onnx，或改用 openai_compatible / dashscope）",
            }
        if not ffmpeg:
            return {
                "ok": False,
                "provider": "local_sherpa",
                "ffmpeg": False,
                "model_ready": has_model,
                "summary": "已安装 sherpa-onnx，但未找到 ffmpeg（请先安装 ffmpeg）",
            }
        state = "模型已就绪" if has_model else "首次转写时自动下载模型（约 228 MB）"
        return {
            "ok": True,
            "provider": "local_sherpa",
            "ffmpeg": True,
            "model_ready": has_model,
            "summary": f"本地 0-Key (sherpa-onnx SenseVoice) · {state}",
        }
    if name == "openai_compatible":
        base = os.environ.get("MISO_ASR_BASE_URL", "").strip()
        model = os.environ.get("MISO_ASR_MODEL", "whisper-1").strip() or "whisper-1"
        if not base:
            return {
                "ok": False,
                "provider": "openai_compatible",
                "ffmpeg": bool(ffmpeg),
                "summary": "未配置 MISO_ASR_BASE_URL（如 https://api.groq.com/openai/v1 或本机 http://127.0.0.1:8000/v1）",
            }
        return {
            "ok": bool(ffmpeg),
            "provider": "openai_compatible",
            "ffmpeg": bool(ffmpeg),
            "summary": f"OpenAI 兼容接口 ({model})" if ffmpeg else f"已配置 {model}，但缺少 ffmpeg",
        }
    if name == "dashscope":
        has_key = bool(os.environ.get("DASHSCOPE_API_KEY", "").strip())
        if not has_key:
            return {
                "ok": False,
                "provider": "dashscope",
                "ffmpeg": bool(ffmpeg),
                "summary": "未配置 DASHSCOPE_API_KEY",
            }
        return {
            "ok": bool(ffmpeg),
            "provider": "dashscope",
            "ffmpeg": bool(ffmpeg),
            "summary": "阿里百炼 fun-asr-flash" if ffmpeg else "已配置百炼 Key，但缺少 ffmpeg",
        }
    return {"ok": False, "provider": name, "ffmpeg": bool(ffmpeg), "summary": f"未知 ASR 提供方：{name}"}


def _download_file(url: str, dest: Path, timeout: int = 120) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "Miso/0.1"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp, tmp.open("wb") as out:
            while True:
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                out.write(chunk)
        os.replace(tmp, dest)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


def _ensure_sensevoice_model() -> Path:
    model_dir = MODELS_ROOT / SENSEVOICE_DIR_NAME
    if _model_dir_ready(model_dir):
        return model_dir
    model_dir.mkdir(parents=True, exist_ok=True)
    custom_mirror = os.environ.get("MISO_MODEL_MIRROR", "").strip().rstrip("/")
    errors: list[str] = []

    # Candidate 1: direct HuggingFace/mirror file downloads (resumable & China-friendly)
    mirror_bases = []
    if custom_mirror:
        mirror_bases.append(f"{custom_mirror}/csukuangfj/{SENSEVOICE_DIR_NAME}/resolve/main")
    mirror_bases.extend([
        f"https://hf-mirror.com/csukuangfj/{SENSEVOICE_DIR_NAME}/resolve/main",
        f"https://huggingface.co/csukuangfj/{SENSEVOICE_DIR_NAME}/resolve/main",
    ])
    for base in mirror_bases:
        try:
            _download_file(f"{base}/tokens.txt", model_dir / "tokens.txt", timeout=60)
            _download_file(f"{base}/model.int8.onnx", model_dir / "model.int8.onnx", timeout=300)
            if _model_dir_ready(model_dir):
                return model_dir
        except Exception as exc:
            errors.append(f"{base}: {exc}")

    # Candidate 2: official GitHub release tar.bz2
    archive_path = MODELS_ROOT / SENSEVOICE_ARCHIVE
    try:
        _download_file(SENSEVOICE_URLS[0], archive_path, timeout=300)
        with tarfile.open(archive_path, "r:bz2") as tf:
            tf.extractall(MODELS_ROOT)
        archive_path.unlink(missing_ok=True)
        if _model_dir_ready(model_dir):
            return model_dir
    except Exception as exc:
        errors.append(f"github-release: {exc}")

    raise RuntimeError(
        "自动下载本地语音模型 SenseVoice 失败。可在 .env 设置 MISO_MODEL_MIRROR=https://hf-mirror.com "
        f"或手动下载 {SENSEVOICE_DIR_NAME} 放入 {MODELS_ROOT}。详情：{'; '.join(errors[-2:])}"
    )


def _get_sherpa_recognizer():
    global _SHERPA_RECOGNIZER
    if _SHERPA_RECOGNIZER is not None:
        return _SHERPA_RECOGNIZER
    try:
        import sherpa_onnx
    except ImportError as exc:
        raise RuntimeError(
            "未安装 sherpa-onnx。请运行 `pip install sherpa-onnx` 启用本地 0-Key 语音转写，"
            "或在 .env 中将 MISO_ASR_PROVIDER 切换为 openai_compatible / dashscope / none。"
        ) from exc
    model_dir = _ensure_sensevoice_model()
    threads = max(1, min(4, os.cpu_count() or 2))
    _SHERPA_RECOGNIZER = sherpa_onnx.OfflineRecognizer.from_sense_voice(
        model=str(model_dir / "model.int8.onnx"),
        tokens=str(model_dir / "tokens.txt"),
        num_threads=threads,
        use_itn=True,
        language="auto",
        provider="cpu",
    )
    return _SHERPA_RECOGNIZER


def _split_audio_chunks(audio_path: Path, chunk_dir: Path, chunk_seconds: int = 28, fmt: str = "wav") -> list[tuple[Path, float, float]]:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("未找到 ffmpeg，无法切片音频进行语音转写")
    chunk_dir.mkdir(parents=True, exist_ok=True)
    ext = "wav" if fmt == "wav" else "mp3"
    pattern = chunk_dir / f"chunk_%04d.{ext}"
    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(audio_path),
        "-ac", "1", "-ar", "16000",
        "-f", "segment", "-segment_time", str(chunk_seconds),
        "-reset_timestamps", "1",
    ]
    if fmt == "wav":
        cmd += ["-c:a", "pcm_s16le", str(pattern)]
    else:
        cmd += ["-c:a", "libmp3lame", "-b:a", "64k", str(pattern)]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg 音频切片失败：{proc.stderr.strip()[:200]}")

    files = sorted(chunk_dir.glob(f"chunk_*.{ext}"))
    chunks: list[tuple[Path, float, float]] = []
    offset = 0.0
    for f in files:
        dur = float(chunk_seconds)
        if fmt == "wav":
            try:
                with wave.open(str(f), "rb") as wf:
                    frames = wf.getnframes()
                    rate = wf.getframerate() or 16000
                    dur = round(frames / float(rate), 2)
            except Exception:
                pass
        chunks.append((f, round(offset, 2), round(offset + dur, 2)))
        offset += dur
    return chunks


def _read_wav_float32(path: Path) -> tuple[list[float], int]:
    import array
    with wave.open(str(path), "rb") as wf:
        rate = wf.getframerate()
        nframes = wf.getnframes()
        raw = wf.readframes(nframes)
    samples = array.array("h")
    samples.frombytes(raw)
    return [s / 32768.0 for s in samples], rate


def _clean_sensevoice_text(text: str) -> str:
    # Strip SenseVoice special tags like <|zh|><|NEUTRAL|><|Speech|><|withitn|>
    cleaned = re.sub(r"<\|[^|>]+\|>", "", str(text or ""))
    return " ".join(cleaned.split()).strip()


def _transcribe_local_sherpa(audio_path: Path) -> dict[str, Any]:
    recognizer = _get_sherpa_recognizer()
    segments: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="miso-sherpa-") as tmp:
        chunks = _split_audio_chunks(audio_path, Path(tmp), chunk_seconds=28, fmt="wav")
        for chunk_path, start_s, end_s in chunks:
            samples, rate = _read_wav_float32(chunk_path)
            if not samples:
                continue
            stream = recognizer.create_stream()
            stream.accept_waveform(rate, samples)
            recognizer.decode_stream(stream)
            text = _clean_sensevoice_text(getattr(stream.result, "text", ""))
            if text:
                segments.append({
                    "start_time": start_s,
                    "end_time": end_s,
                    "speaker": "说话人1",
                    "text": text,
                    "timestamp_precision": "chunk",
                })
    return {
        "provider": "local_sherpa",
        "model": SENSEVOICE_DIR_NAME,
        "timestamp_granularity": "chunk",
        "no_speech": len(segments) == 0,
        "segments": segments,
    }


def _encode_multipart(fields: dict[str, str], file_field: str, file_path: Path, mime: str) -> tuple[bytes, str]:
    boundary = f"----MisoBoundary{uuid.uuid4().hex}"
    body = bytearray()
    for k, v in fields.items():
        body.extend(f"--{boundary}\r\n".encode("utf-8"))
        body.extend(f'Content-Disposition: form-data; name="{k}"\r\n\r\n'.encode("utf-8"))
        body.extend(str(v).encode("utf-8"))
        body.extend(b"\r\n")
    body.extend(f"--{boundary}\r\n".encode("utf-8"))
    body.extend(f'Content-Disposition: form-data; name="{file_field}"; filename="{file_path.name}"\r\n'.encode("utf-8"))
    body.extend(f"Content-Type: {mime}\r\n\r\n".encode("utf-8"))
    body.extend(file_path.read_bytes())
    body.extend(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    return bytes(body), f"multipart/form-data; boundary={boundary}"


def _transcribe_openai_compatible(audio_path: Path) -> dict[str, Any]:
    base_url = os.environ.get("MISO_ASR_BASE_URL", "").strip().rstrip("/")
    if not base_url:
        raise RuntimeError("未配置 MISO_ASR_BASE_URL")
    api_key = os.environ.get("MISO_ASR_API_KEY", "").strip()
    model = os.environ.get("MISO_ASR_MODEL", "whisper-1").strip() or "whisper-1"
    endpoint = base_url if base_url.endswith("/audio/transcriptions") else f"{base_url}/audio/transcriptions"

    segments: list[dict[str, Any]] = []
    granularity = "chunk"
    with tempfile.TemporaryDirectory(prefix="miso-oai-asr-") as tmp:
        # 180s MP3 chunks stay well under 25 MB API limits even for long podcasts
        chunks = _split_audio_chunks(audio_path, Path(tmp), chunk_seconds=180, fmt="mp3")
        for chunk_path, start_s, end_s in chunks:
            fields = {"model": model, "response_format": "verbose_json"}
            lang = os.environ.get("MISO_ASR_LANGUAGE", "").strip()
            if lang:
                fields["language"] = lang
            payload, ctype = _encode_multipart(fields, "file", chunk_path, "audio/mpeg")
            headers = {"Content-Type": ctype, "Accept": "application/json"}
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"
            req = urllib.request.Request(endpoint, data=payload, headers=headers, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=180) as resp:
                    raw = resp.read().decode("utf-8", errors="replace")
            except urllib.error.HTTPError as exc:
                err_body = exc.read().decode("utf-8", errors="replace")[:300]
                # Fallback if server does not support verbose_json
                if exc.code == 400 and "verbose_json" in err_body.lower():
                    fields["response_format"] = "json"
                    payload, ctype = _encode_multipart(fields, "file", chunk_path, "audio/mpeg")
                    headers["Content-Type"] = ctype
                    req2 = urllib.request.Request(endpoint, data=payload, headers=headers, method="POST")
                    with urllib.request.urlopen(req2, timeout=180) as resp2:
                        raw = resp2.read().decode("utf-8", errors="replace")
                else:
                    raise RuntimeError(f"ASR 接口返回 HTTP {exc.code}: {err_body}") from exc
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                txt = raw.strip()
                if txt:
                    segments.append({
                        "start_time": start_s,
                        "end_time": end_s,
                        "speaker": "说话人1",
                        "text": txt,
                        "timestamp_precision": "chunk",
                    })
                continue
            api_segs = data.get("segments") if isinstance(data, dict) else None
            if isinstance(api_segs, list) and api_segs:
                granularity = "sentence"
                for s in api_segs:
                    txt = str(s.get("text") or "").strip()
                    if not txt:
                        continue
                    segments.append({
                        "start_time": round(start_s + float(s.get("start") or 0.0), 2),
                        "end_time": round(start_s + float(s.get("end") or 0.0), 2),
                        "speaker": "说话人1",
                        "text": txt,
                        "timestamp_precision": "sentence",
                    })
            else:
                txt = str((data or {}).get("text") or "").strip()
                if txt:
                    segments.append({
                        "start_time": start_s,
                        "end_time": end_s,
                        "speaker": "说话人1",
                        "text": txt,
                        "timestamp_precision": "chunk",
                    })
    return {
        "provider": "openai_compatible",
        "model": model,
        "timestamp_granularity": granularity,
        "no_speech": len(segments) == 0,
        "segments": segments,
    }


def _transcribe_dashscope(audio_path: Path) -> dict[str, Any]:
    api_key = os.environ.get("DASHSCOPE_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("未配置 DASHSCOPE_API_KEY")
    model = os.environ.get("MISO_DASHSCOPE_ASR_MODEL", "qwen3-asr-flash").strip() or "qwen3-asr-flash"
    endpoint = "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation"
    segments: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="miso-ds-asr-") as tmp:
        chunks = _split_audio_chunks(audio_path, Path(tmp), chunk_seconds=55, fmt="mp3")
        for chunk_path, start_s, end_s in chunks:
            b64 = base64.b64encode(chunk_path.read_bytes()).decode("ascii")
            body = json.dumps({
                "model": model,
                "input": {
                    "messages": [
                        {
                            "role": "user",
                            "content": [{"audio": f"data:audio/mp3;base64,{b64}"}],
                        }
                    ]
                },
                "parameters": {"asr_options": {"enable_itn": True}},
            }).encode("utf-8")
            req = urllib.request.Request(
                endpoint,
                data=body,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=120) as resp:
                    data = json.loads(resp.read().decode("utf-8", errors="replace"))
            except urllib.error.HTTPError as exc:
                err_raw = exc.read().decode("utf-8", errors="replace").strip()
                # Battle-tested fix: pure BGM / silent chunks may return HTTP 400 with empty body
                if exc.code == 400 and not err_raw:
                    continue
                raise RuntimeError(f"DashScope ASR HTTP {exc.code}: {err_raw[:240]}") from exc
            choices = ((data.get("output") or {}).get("choices") or [])
            texts: list[str] = []
            for ch in choices:
                content = ((ch.get("message") or {}).get("content") or [])
                if isinstance(content, list):
                    for part in content:
                        if isinstance(part, dict) and part.get("text"):
                            texts.append(str(part["text"]).strip())
                elif isinstance(content, str) and content.strip():
                    texts.append(content.strip())
            joined = " ".join(t for t in texts if t).strip()
            if joined:
                segments.append({
                    "start_time": start_s,
                    "end_time": end_s,
                    "speaker": "说话人1",
                    "text": joined,
                    "timestamp_precision": "chunk",
                })
    return {
        "provider": "dashscope",
        "model": model,
        "timestamp_granularity": "chunk",
        "no_speech": len(segments) == 0,
        "segments": segments,
    }


def transcribe_audio(audio_path: str | Path, provider: str | None = None) -> dict[str, Any]:
    path = Path(audio_path)
    if not path.is_file():
        raise RuntimeError(f"音频文件不存在：{path}")
    name = resolve_asr_provider(provider)
    if name == "none":
        return {
            "provider": "none",
            "model": "",
            "timestamp_granularity": "none",
            "no_speech": True,
            "segments": [],
        }
    if name == "local_sherpa":
        return _transcribe_local_sherpa(path)
    if name == "openai_compatible":
        return _transcribe_openai_compatible(path)
    if name == "dashscope":
        return _transcribe_dashscope(path)
    raise RuntimeError(f"不支持的 ASR 提供方：{name}")
