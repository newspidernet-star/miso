#!/usr/bin/env python3
"""Pluggable OCR providers for Miso.

Supported `MISO_OCR_PROVIDER` values:
- `local_rapidocr` (default, 0-key lightweight ONNX Chinese+English OCR)
- `local_paddleocr` (optional high-precision local PaddleOCR)
- `openai_vision` (OpenAI-compatible Vision API: Ollama, vLLM, OpenAI, etc.)
- `none` (disable OCR)
"""
from __future__ import annotations

import base64
import importlib.util
import json
import mimetypes
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

_RAPID_ENGINE = None
_PADDLE_ENGINE = None


def resolve_ocr_provider(explicit: str | None = None) -> str:
    raw = (explicit or os.environ.get("MISO_OCR_PROVIDER") or "local_rapidocr").strip().lower()
    if raw in ("", "auto"):
        if importlib.util.find_spec("rapidocr_onnxruntime") is not None:
            return "local_rapidocr"
        if importlib.util.find_spec("paddleocr") is not None:
            return "local_paddleocr"
        if os.environ.get("MISO_OCR_BASE_URL", "").strip():
            return "openai_vision"
        return "local_rapidocr"
    return raw


def check_ocr_provider(provider: str | None = None) -> dict[str, Any]:
    name = resolve_ocr_provider(provider)
    if name == "none":
        return {"ok": True, "provider": "none", "summary": "已关闭 OCR（MISO_OCR_PROVIDER=none）"}
    if name == "local_rapidocr":
        installed = importlib.util.find_spec("rapidocr_onnxruntime") is not None
        return {
            "ok": installed,
            "provider": "local_rapidocr",
            "summary": "本地 0-Key (RapidOCR ONNX)" if installed else "未安装 rapidocr-onnxruntime（运行 pip install rapidocr-onnxruntime）",
        }
    if name == "local_paddleocr":
        installed = importlib.util.find_spec("paddleocr") is not None
        return {
            "ok": installed,
            "provider": "local_paddleocr",
            "summary": "本地高精度 (PaddleOCR)" if installed else "未安装 paddleocr（运行 pip install paddleocr）",
        }
    if name == "openai_vision":
        base = os.environ.get("MISO_OCR_BASE_URL", "").strip()
        model = os.environ.get("MISO_OCR_MODEL", "").strip() or "gpt-4o-mini"
        ok = bool(base)
        return {
            "ok": ok,
            "provider": "openai_vision",
            "summary": f"Vision API ({model})" if ok else "未配置 MISO_OCR_BASE_URL",
        }
    return {"ok": False, "provider": name, "summary": f"未知 OCR 提供方：{name}"}


def _run_rapidocr(image_path: Path) -> dict[str, Any]:
    global _RAPID_ENGINE
    if _RAPID_ENGINE is None:
        try:
            from rapidocr_onnxruntime import RapidOCR
        except ImportError as exc:
            raise RuntimeError(
                "未安装 rapidocr-onnxruntime。请运行 `pip install rapidocr-onnxruntime`，"
                "或在 .env 将 MISO_OCR_PROVIDER 设为 local_paddleocr / openai_vision / none。"
            ) from exc
        _RAPID_ENGINE = RapidOCR()
    result, _ = _RAPID_ENGINE(str(image_path))
    lines: list[str] = []
    if result:
        for item in result:
            if isinstance(item, (list, tuple)) and len(item) >= 2:
                txt = str(item[1] or "").strip()
                if txt:
                    lines.append(txt)
    return {"text": "\n".join(lines).strip(), "error": None, "provider": "local_rapidocr"}


def _run_paddleocr(image_path: Path) -> dict[str, Any]:
    global _PADDLE_ENGINE
    if _PADDLE_ENGINE is None:
        try:
            from paddleocr import PaddleOCR
        except ImportError as exc:
            raise RuntimeError("未安装 paddleocr，请运行 `pip install paddleocr`") from exc
        _PADDLE_ENGINE = PaddleOCR(use_angle_cls=True, lang="ch", show_log=False)
    result = _PADDLE_ENGINE.ocr(str(image_path), cls=True)
    lines: list[str] = []
    if isinstance(result, list):
        for page in result:
            if not page:
                continue
            for item in page:
                if isinstance(item, (list, tuple)) and len(item) >= 2:
                    rec = item[1]
                    txt = str(rec[0] if isinstance(rec, (list, tuple)) else rec or "").strip()
                    if txt:
                        lines.append(txt)
    return {"text": "\n".join(lines).strip(), "error": None, "provider": "local_paddleocr"}


def _run_openai_vision(image_path: Path) -> dict[str, Any]:
    base_url = os.environ.get("MISO_OCR_BASE_URL", "").strip().rstrip("/")
    if not base_url:
        raise RuntimeError("未配置 MISO_OCR_BASE_URL")
    api_key = os.environ.get("MISO_OCR_API_KEY", "").strip()
    model = os.environ.get("MISO_OCR_MODEL", "").strip() or "gpt-4o-mini"
    endpoint = base_url if base_url.endswith("/chat/completions") else f"{base_url}/chat/completions"
    mime = mimetypes.guess_type(image_path.name)[0] or "image/png"
    b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")
    payload = json.dumps({
        "model": model,
        "temperature": 0,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": "请准确提取图片中的所有文字内容，保留原有换行与标点，不要添加任何解释或多余前后缀。",
                    },
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{mime};base64,{b64}"},
                    },
                ],
            }
        ],
    }).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    req = urllib.request.Request(endpoint, data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")[:260]
        raise RuntimeError(f"Vision OCR HTTP {exc.code}: {err_body}") from exc
    choices = data.get("choices") or []
    content = ""
    if choices:
        msg = choices[0].get("message") or {}
        content = str(msg.get("content") or "").strip()
    return {"text": content, "error": None, "provider": "openai_vision"}


def run_ocr(image_path: str | Path, provider: str | None = None) -> dict[str, Any]:
    path = Path(image_path)
    if not path.is_file():
        return {"text": "", "error": f"图片不存在：{path}", "provider": "none"}
    name = resolve_ocr_provider(provider)
    try:
        if name == "none":
            return {"text": "", "error": None, "provider": "none"}
        if name == "local_rapidocr":
            return _run_rapidocr(path)
        if name == "local_paddleocr":
            return _run_paddleocr(path)
        if name == "openai_vision":
            return _run_openai_vision(path)
        return {"text": "", "error": f"不支持的 OCR 提供方：{name}", "provider": name}
    except Exception as exc:
        return {"text": "", "error": str(exc), "provider": name}
