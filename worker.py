#!/usr/bin/env python3
"""Cross-platform standalone media worker for Miso.

Handles:
- Douyin short/full link resolution & streaming download (video, image sets, Live Photos)
- Local video/audio extraction & pluggable ASR (`local_sherpa` / `openai_compatible` / `dashscope` / `none`)
- Pluggable image/frame OCR (`local_rapidocr` / `local_paddleocr` / `openai_vision` / `none`)
- Manual video frame capture with optional OCR & surrounding transcript context
- One-command `test-providers` environment self-check
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

APP_ROOT = Path(__file__).resolve().parent
if str(APP_ROOT) not in sys.path:
    sys.path.insert(0, str(APP_ROOT))


def _load_dotenv() -> None:
    env_file = APP_ROOT / ".env"
    if not env_file.is_file():
        return
    try:
        for raw in env_file.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k and k not in os.environ:
                os.environ[k] = v
    except OSError:
        pass


_load_dotenv()

from providers.asr import check_asr_provider, transcribe_audio  # noqa: E402
from providers.ocr import check_ocr_provider, run_ocr  # noqa: E402

DATA_ROOT = Path(os.environ.get("MISO_DATA_ROOT", APP_ROOT / "data"))
COW_ROOT = Path(os.environ.get("COW_REVIEW_COW_ROOT", DATA_ROOT))
DRAFTS_DIR = Path(os.environ.get("COW_REVIEW_DRAFTS_DIR", COW_ROOT / "intake" / "drafts"))
JOBS_DIR = Path(os.environ.get("COW_REVIEW_JOBS_DIR", COW_ROOT / "intake" / "jobs"))
CACHE_ROOT = Path(os.environ.get("COW_REVIEW_CACHE_ROOT", DATA_ROOT / "cache"))

DOUYIN_DESKTOP_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
DOUYIN_HOSTS = {"v.douyin.com", "www.douyin.com", "douyin.com", "www.iesdouyin.com", "iesdouyin.com", "m.douyin.com"}
URL_RE = re.compile(r"https?://[^\s<>\"'\]\)]+", re.IGNORECASE)
DOWNLOAD_CHUNK_SIZE = 256 * 1024


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def atomic_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    finally:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass


def is_douyin_url(url: str) -> bool:
    try:
        host = (urlsplit(str(url or "")).hostname or "").lower()
        return host in DOUYIN_HOSTS or host.endswith(".douyin.com")
    except Exception:
        return False


def local_ocr(path: str | Path) -> dict[str, Any]:
    """Compatibility entry point used by server.py and tests."""
    return run_ocr(path)


def parse_timecode(value: str) -> float:
    raw = str(value or "").strip()
    if not raw:
        raise RuntimeError("时间码不能为空")
    if re.fullmatch(r"\d+(?:\.\d+)?", raw):
        return max(0.0, float(raw))
    parts = raw.split(":")
    if len(parts) == 2:
        return max(0.0, int(parts[0]) * 60 + float(parts[1]))
    if len(parts) == 3:
        return max(0.0, int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2]))
    raise RuntimeError(f"无法解析时间码：{raw}")


def media_duration(path: str | Path) -> float:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return 0.0
    try:
        proc = subprocess.run(
            [ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)],
            capture_output=True, text=True, timeout=20, check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return round(max(0.0, float(proc.stdout.strip())), 2)
    except Exception:
        pass
    return 0.0


def extract_audio(video_path: str | Path, output_dir: str | Path) -> dict[str, Any]:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("未找到 ffmpeg，无法从视频提取音轨")
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    audio_dest = out_dir / "extracted_audio.wav"
    proc = subprocess.run(
        [
            ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(video_path),
            "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le",
            str(audio_dest),
        ],
        capture_output=True, text=True, timeout=300, check=False,
    )
    if proc.returncode != 0 or not audio_dest.is_file() or audio_dest.stat().st_size < 128:
        raise RuntimeError(f"音轨提取失败（视频可能无音轨）：{proc.stderr.strip()[:180]}")
    return {
        "path": str(audio_dest),
        "duration": media_duration(audio_dest) or media_duration(video_path),
        "size": audio_dest.stat().st_size,
    }


def _find_play_url(value: Any) -> str | None:
    stack = [value]
    while stack:
        current = stack.pop()
        if isinstance(current, dict):
            for key in ("play_addr", "play_addr_h264", "play_addr_265", "play_addr_bytevc1", "download_addr"):
                addr = current.get(key)
                if isinstance(addr, dict):
                    for candidate in addr.get("url_list") or []:
                        if isinstance(candidate, str) and candidate.startswith(("http://", "https://")):
                            return candidate
            stack.extend(current.values())
        elif isinstance(current, list):
            stack.extend(current)
    return None


def _extract_douyin_aweme_id(url: str) -> str | None:
    m = re.search(r"/(?:video|note)/(\d+)", str(url or ""))
    if m:
        return m.group(1)
    q = parse_qs(urlsplit(str(url or "")).query)
    for k in ("aweme_id", "modal_id"):
        vals = q.get(k) or []
        if vals and vals[0].isdigit():
            return vals[0]
    return None


def _douyin_image_urls(detail: dict[str, Any]) -> list[dict[str, Any]]:
    images = detail.get("images") or detail.get("image_list") or []
    out: list[dict[str, Any]] = []
    for idx, img in enumerate(images, 1):
        if not isinstance(img, dict):
            continue
        candidates = img.get("download_url_list") or img.get("url_list") or []
        url = next((c for c in candidates if isinstance(c, str) and c.startswith(("http://", "https://"))), None)
        if not url:
            continue
        live_url = None
        if isinstance(img.get("video"), dict):
            live_url = _find_play_url({"video": img["video"]})
        entry: dict[str, Any] = {
            "index": idx,
            "url": url,
            "width": img.get("width"),
            "height": img.get("height"),
        }
        if live_url:
            entry["live_video_url"] = live_url
        out.append(entry)
    return out


def _extract_douyin_meta(detail: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(detail, dict):
        return {"description": "", "author": "", "tags": []}
    desc = str(detail.get("desc") or "").strip()
    author_obj = detail.get("author")
    author = str(author_obj.get("nickname") or "").strip() if isinstance(author_obj, dict) else ""
    tags: list[str] = []
    seen: set[str] = set()
    for extra in detail.get("text_extra") or []:
        if isinstance(extra, dict):
            name = str(extra.get("hashtag_name") or "").strip().lstrip("#")
            if name and name not in seen:
                seen.add(name)
                tags.append(name)
    for m in re.finditer(r"#([^\s#@\[\]()（）,，。!！?？;；:：]+)", desc):
        name = m.group(1).strip()
        if name and name not in seen:
            seen.add(name)
            tags.append(name)
    return {"description": desc, "author": author, "tags": tags}


def _resolve_short_url(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": DOUYIN_DESKTOP_UA})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return str(resp.geturl() or url)
    except Exception:
        return url


def _download_streaming(url: str, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    part = destination.with_suffix(destination.suffix + ".part")
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": DOUYIN_DESKTOP_UA,
            "Referer": "https://www.douyin.com/",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp, part.open("wb") as out:
            while True:
                chunk = resp.read(DOWNLOAD_CHUNK_SIZE)
                if not chunk:
                    break
                out.write(chunk)
        os.replace(part, destination)
    finally:
        if part.exists():
            part.unlink(missing_ok=True)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(DOWNLOAD_CHUNK_SIZE), b""):
            h.update(chunk)
    return h.hexdigest()


def _fetch_douyin_detail_with_browser(aweme_id: str, page_kind: str = "video") -> dict[str, Any]:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise RuntimeError(
            "解析抖音链接需要 Playwright。请运行 `pip install playwright && playwright install chromium`。"
        ) from exc

    proxy_raw = os.environ.get("MISO_DOUYIN_PROXY", "").strip()
    proxy_cfg = {"server": proxy_raw} if proxy_raw else None
    detail_marker = "/aweme/v1/web/aweme/detail/"
    page_url = f"https://www.douyin.com/{'note' if page_kind == 'note' else 'video'}/{aweme_id}"

    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            headless=True,
            args=["--disable-blink-features=AutomationControlled", "--disable-gpu"],
            proxy=proxy_cfg,
        )
        try:
            ctx = browser.new_context(
                user_agent=DOUYIN_DESKTOP_UA,
                locale="zh-CN",
                timezone_id="Asia/Shanghai",
                viewport={"width": 1440, "height": 900},
            )
            ctx.add_init_script(
                "Object.defineProperty(navigator, 'webdriver', {get: () => undefined});"
            )
            page = ctx.new_page()
            # Abort heavy video segments during metadata lookup
            page.route(
                re.compile(r"(douyinvod\.com|zjcdn\.com|bytevcloudcdn\.com|amemv\.com).*\.(mp4|m4s|flv)", re.I),
                lambda route: route.abort(),
            )
            with page.expect_response(lambda r: detail_marker in r.url, timeout=45_000) as resp_info:
                page.goto(page_url, wait_until="domcontentloaded", timeout=45_000)
            resp = resp_info.value
            if not resp.ok:
                raise RuntimeError(f"抖音详情接口 HTTP {resp.status}")
            payload = resp.json()
            detail = (payload or {}).get("aweme_detail")
            if not isinstance(detail, dict):
                raise RuntimeError("DOUYIN_SOURCE_UNAVAILABLE: 作品不可访问或已删除")
            return detail
        finally:
            browser.close()


def download_douyin(url: str, output_dir: Path) -> dict[str, Any]:
    resolved = _resolve_short_url(url) if "v.douyin.com" in url else url
    aweme_id = _extract_douyin_aweme_id(resolved) or _extract_douyin_aweme_id(url)
    if not aweme_id:
        raise RuntimeError(f"无法从链接解析抖音作品 ID：{url}")
    page_kind = "note" if "/note/" in resolved else "video"
    detail = _fetch_douyin_detail_with_browser(aweme_id, page_kind=page_kind)
    meta = _extract_douyin_meta(detail)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Image set / Live Photo post
    images = _douyin_image_urls(detail)
    if images:
        downloaded = []
        for img in images:
            suffix = Path(urlsplit(img["url"]).path).suffix.lower()
            if suffix not in {".jpg", ".jpeg", ".png", ".webp"}:
                suffix = ".jpg"
            dest = output_dir / f"douyin_image_{int(img['index']):03d}{suffix}"
            if not dest.is_file() or dest.stat().st_size == 0:
                _download_streaming(img["url"], dest)
            live_video_path = None
            if img.get("live_video_url"):
                live_dest = output_dir / f"douyin_image_{int(img['index']):03d}_live.mp4"
                try:
                    if not live_dest.is_file() or live_dest.stat().st_size == 0:
                        _download_streaming(str(img["live_video_url"]).replace("/playwm/", "/play/"), live_dest)
                    if live_dest.is_file() and live_dest.stat().st_size > 0:
                        live_video_path = str(live_dest)
                except Exception:
                    live_video_path = None
            entry = {
                **img,
                "name": dest.name,
                "path": str(dest),
                "sha256": _sha256_file(dest),
                "size": dest.stat().st_size,
            }
            if live_video_path:
                entry["live_video_path"] = live_video_path
            downloaded.append(entry)
        return {
            "content_type": "image_set",
            "original_url": url,
            "resolved_url": resolved,
            "aweme_id": aweme_id,
            "description": meta["description"],
            "author": meta["author"],
            "tags": meta["tags"],
            "images": downloaded,
        }

    play_url = _find_play_url(detail.get("video") or detail)
    if not play_url:
        raise RuntimeError("DOUYIN_VIDEO_URL_MISSING: 未找到视频播放地址")
    dest = output_dir / "douyin_video.mp4"
    if not dest.is_file() or dest.stat().st_size == 0:
        _download_streaming(play_url.replace("/playwm/", "/play/"), dest)
    return {
        "content_type": "video",
        "path": str(dest),
        "original_url": url,
        "resolved_url": resolved,
        "video_id": aweme_id,
        "description": meta["description"],
        "author": meta["author"],
        "tags": meta["tags"],
        "sha256": _sha256_file(dest),
        "size": dest.stat().st_size,
    }


def _sync_draft(draft_id: str) -> dict[str, Any]:
    draft_path = DRAFTS_DIR / f"{draft_id}.json"
    draft = read_json(draft_path)
    if not isinstance(draft, dict):
        raise RuntimeError(f"草稿不存在：{draft_id}")
    job_path = JOBS_DIR / f"{draft_id}.json"
    job = read_json(job_path) or {}
    if not isinstance(job, dict) or not job.get("source_id"):
        job = {
            "source_id": draft_id,
            "draft_id": draft_id,
            "state": "queued",
            "platform": draft.get("platform") or "local",
            "content_type": draft.get("kind") or "text",
            "original_urls": draft.get("urls") or [],
            "canonical_urls": draft.get("canonical_urls") or [],
            "raw_text": draft.get("raw_text") or "",
            "created_at": now_iso(),
            "updated_at": now_iso(),
            "media": {},
            "segments": [],
            "ocr": [],
            "frames": [],
            "source_results": [],
        }
    else:
        job["original_urls"] = draft.get("urls") or job.get("original_urls") or []
        job["canonical_urls"] = draft.get("canonical_urls") or job.get("canonical_urls") or []
        job["raw_text"] = draft.get("raw_text") or job.get("raw_text") or ""
        if job.get("state") in ("failed", "failed_asr", "failed_download"):
            job["state"] = "queued"
            job["error"] = None
        job["updated_at"] = now_iso()
    atomic_json(job_path, job)
    return {"ok": True, "source_id": draft_id, "state": job["state"]}


def _process_job(source_id: str, provider: str | None = None) -> dict[str, Any]:
    draft_path = DRAFTS_DIR / f"{source_id}.json"
    draft = read_json(draft_path) or {}
    job_path = JOBS_DIR / f"{source_id}.json"
    job = read_json(job_path)
    if not isinstance(job, dict):
        _sync_draft(source_id)
        job = read_json(job_path) or {}

    job["state"] = "processing"
    job["error"] = None
    job["updated_at"] = now_iso()
    atomic_json(job_path, job)

    item_cache = CACHE_ROOT / source_id
    item_cache.mkdir(parents=True, exist_ok=True)

    try:
        urls = list(draft.get("urls") or job.get("original_urls") or [])
        dy_urls = [u for u in urls if is_douyin_url(u)]
        attachments = list(draft.get("attachments") or [])
        media_atts = [a for a in attachments if a.get("kind") in ("video", "audio") and a.get("staging_path")]

        media_info: dict[str, Any] = dict(job.get("media") or {})
        audio_to_transcribe: Path | None = None

        if dy_urls:
            dl = download_douyin(dy_urls[0], item_cache)
            job["content_type"] = dl["content_type"]
            media_info["description"] = dl.get("description") or ""
            media_info["author"] = dl.get("author") or ""
            media_info["tags"] = dl.get("tags") or []
            if dl["content_type"] == "image_set":
                media_info["images"] = dl.get("images") or []
            else:
                media_info["video"] = {
                    "path": dl["path"],
                    "description": dl.get("description") or "",
                    "author": dl.get("author") or "",
                    "tags": dl.get("tags") or [],
                    "sha256": dl.get("sha256"),
                    "size": dl.get("size"),
                    "source_item_id": "S001",
                }
                media_info["videos"] = [media_info["video"]]
                try:
                    audio_meta = extract_audio(dl["path"], item_cache)
                    audio_meta["source_item_id"] = "S001"
                    media_info["audio"] = audio_meta
                    media_info["audios"] = [audio_meta]
                    audio_to_transcribe = Path(audio_meta["path"])
                except Exception:
                    # Silent / no-audio video is still valid
                    audio_to_transcribe = None
            # Enrich draft metadata non-destructively (never overwrite custom user title)
            if isinstance(draft, dict) and draft_path.is_file():
                changed = False
                if dl.get("author") and not draft.get("author"):
                    draft["author"] = dl["author"]
                    changed = True
                if dl.get("description") and not draft.get("title"):
                    draft["title"] = dl["description"][:400]
                    changed = True
                if changed:
                    draft["updated_at"] = now_iso()
                    atomic_json(draft_path, draft)
        elif media_atts:
            first = media_atts[0]
            src_path = Path(str(first["staging_path"]))
            if not src_path.is_file():
                raise RuntimeError(f"本地媒体附件不存在：{src_path}")
            if first.get("kind") == "video":
                job["content_type"] = "video"
                v_entry = {"path": str(src_path), "source_item_id": first.get("source_item_id") or "S001"}
                media_info["video"] = v_entry
                media_info["videos"] = [v_entry]
                audio_meta = extract_audio(src_path, item_cache)
                audio_meta["source_item_id"] = first.get("source_item_id") or "S001"
                media_info["audio"] = audio_meta
                media_info["audios"] = [audio_meta]
                audio_to_transcribe = Path(audio_meta["path"])
            else:
                job["content_type"] = "audio"
                a_entry = {
                    "path": str(src_path),
                    "duration": media_duration(src_path),
                    "source_item_id": first.get("source_item_id") or "S001",
                }
                media_info["audio"] = a_entry
                media_info["audios"] = [a_entry]
                audio_to_transcribe = src_path

        asr_meta: dict[str, Any] = job.get("asr") or {}
        segments = list(job.get("segments") or [])
        if audio_to_transcribe is not None:
            asr_res = transcribe_audio(audio_to_transcribe, provider=provider)
            segments = asr_res.get("segments") or []
            asr_meta = {
                "provider": asr_res.get("provider"),
                "model": asr_res.get("model"),
                "timestamp_granularity": asr_res.get("timestamp_granularity") or "chunk",
                "no_speech": bool(asr_res.get("no_speech")),
                "completed_at": now_iso(),
            }

        job["media"] = media_info
        job["segments"] = segments
        job["asr"] = asr_meta
        job["state"] = "ready_for_confirmation"
        job["error"] = None
        job["updated_at"] = now_iso()
        atomic_json(job_path, job)
        return {
            "ok": True,
            "source_id": source_id,
            "state": job["state"],
            "content_type": job.get("content_type"),
            "segment_count": len(segments),
        }
    except Exception as exc:
        msg = str(exc)
        code = "DOUYIN_SOURCE_UNAVAILABLE" if "DOUYIN_SOURCE_UNAVAILABLE" in msg else "WORKER_PROCESS_ERROR"
        job["state"] = "failed_source_unavailable" if code == "DOUYIN_SOURCE_UNAVAILABLE" else "failed"
        job["error"] = {
            "code": code,
            "message": msg[:400],
            "user_message": msg[:240],
            "retryable": code != "DOUYIN_SOURCE_UNAVAILABLE",
        }
        job["updated_at"] = now_iso()
        atomic_json(job_path, job)
        return {"ok": False, "source_id": source_id, "error": job["error"]}


def _ocr_assets(source_id: str, asset_ids: list[str]) -> dict[str, Any]:
    draft = read_json(DRAFTS_DIR / f"{source_id}.json") or {}
    job_path = JOBS_DIR / f"{source_id}.json"
    job = read_json(job_path) or {
        "source_id": source_id,
        "draft_id": source_id,
        "state": "ready_for_confirmation",
        "media": {},
        "ocr": [],
    }
    results = []
    ocr_list = list(job.get("ocr") or [])
    for aid in asset_ids:
        target: Path | None = None
        if aid.startswith("source-image-"):
            idx = int(aid.split("-")[-1])
            imgs = (job.get("media") or {}).get("images") or []
            if 0 <= idx < len(imgs):
                target = Path(str(imgs[idx].get("path") or ""))
        elif aid.startswith("attachment-"):
            idx = int(aid.split("-")[-1])
            atts = draft.get("attachments") or []
            if 0 <= idx < len(atts):
                target = Path(str(atts[idx].get("staging_path") or ""))
        elif aid.startswith("frame-"):
            idx = int(aid.split("-")[-1])
            frames = job.get("frames") or []
            if 0 <= idx < len(frames):
                target = Path(str(frames[idx].get("path") or ""))
        if not target or not target.is_file():
            results.append({"asset_id": aid, "text": "", "error": "原件不存在"})
            continue
        res = run_ocr(target)
        entry = {
            "asset_id": aid,
            "source": "auto_ocr",
            "path": str(target),
            "image_name": target.name,
            "text": res.get("text") or "",
            "error": res.get("error"),
            "recognized_at": now_iso(),
        }
        ocr_list = [e for e in ocr_list if not (e.get("asset_id") == aid and e.get("source") != "crop_ocr")]
        ocr_list.append(entry)
        results.append({"asset_id": aid, "text": entry["text"], "error": entry["error"]})
    job["ocr"] = ocr_list
    job["updated_at"] = now_iso()
    atomic_json(job_path, job)
    return {"ok": True, "source_id": source_id, "results": results}


def _capture_frame(source_id: str, timecode: str, do_ocr: bool, do_context: bool) -> dict[str, Any]:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("未找到 ffmpeg，无法抽取视频帧")
    seconds = parse_timecode(timecode)
    job_path = JOBS_DIR / f"{source_id}.json"
    job = read_json(job_path) or {}
    media = job.get("media") or {}
    video = media.get("video") or ((media.get("videos") or [None])[0])
    video_path = Path(str((video or {}).get("path") or ""))
    if not video_path.is_file():
        raise RuntimeError("当前记录没有可用的本地视频文件")
    frames_dir = CACHE_ROOT / source_id / "frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    stamp = f"{seconds:.3f}".replace(".", "-")
    out_path = frames_dir / f"frame-{stamp}.jpg"
    proc = subprocess.run(
        [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{seconds:.3f}", "-i", str(video_path), "-frames:v", "1", "-q:v", "2", str(out_path)],
        capture_output=True, text=True, timeout=30, check=False,
    )
    if proc.returncode != 0 or not out_path.is_file():
        raise RuntimeError(f"视频抽帧失败：{proc.stderr.strip()[:160]}")
    entry: dict[str, Any] = {
        "path": str(out_path),
        "image_name": out_path.name,
        "time": seconds,
        "video_time": seconds,
        "captured_at": now_iso(),
    }
    if do_ocr:
        entry["ocr"] = run_ocr(out_path)
    if do_context:
        ctx = [
            s for s in (job.get("segments") or [])
            if abs(float(s.get("start_time") or 0) - seconds) <= 25.0
        ]
        entry["context"] = ctx
        entry["context_source"] = "timeline"
    frames = list(job.get("frames") or [])
    frames.append(entry)
    job["frames"] = frames
    job["updated_at"] = now_iso()
    atomic_json(job_path, job)
    return {"ok": True, "source_id": source_id, "frame": entry}


def _retry_failed(*, run: bool = False, include_stuck: bool = True, provider: str | None = None) -> dict[str, Any]:
    """List or re-run failed (and optionally stuck processing) download/ASR jobs."""
    import time as _t
    now_ts = _t.time()
    candidates: list[dict[str, Any]] = []
    if JOBS_DIR.is_dir():
        for jp in sorted(JOBS_DIR.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
            jd = read_json(jp)
            if not isinstance(jd, dict):
                continue
            sid = str(jd.get("source_id") or jp.stem)
            st = str(jd.get("state") or "")
            err = jd.get("error") if isinstance(jd.get("error"), dict) else {}
            is_failed = st in ("failed", "failed_asr", "failed_download")
            is_stuck = include_stuck and st == "processing" and (now_ts - jp.stat().st_mtime > 900)
            if not is_failed and not is_stuck:
                continue
            if err.get("retryable") is False:
                continue
            candidates.append({
                "source_id": sid,
                "state": "stuck_processing" if is_stuck else st,
                "error_code": err.get("code") or ("E-ASR-STUCK" if is_stuck else "WORKER_ERROR"),
                "message": err.get("user_message") or err.get("message") or ("处理超过 15 分钟疑似卡住" if is_stuck else ""),
                "updated_at": jd.get("updated_at") or "",
            })
    retried: list[dict[str, Any]] = []
    if run:
        for item in candidates:
            res = _process_job(item["source_id"], provider=provider)
            retried.append({"source_id": item["source_id"], "ok": bool(res.get("ok")), "state": res.get("state")})
    return {
        "ok": True,
        "count": len(candidates),
        "candidates": candidates,
        "retried": retried,
    }


def _test_providers() -> dict[str, Any]:
    asr_check = check_asr_provider()
    ocr_check = check_ocr_provider()
    ffmpeg_path = shutil.which("ffmpeg")
    has_playwright = importlib.util.find_spec("playwright") is not None
    return {
        "ok": True,
        "python": sys.version.split()[0],
        "ffmpeg": {"installed": bool(ffmpeg_path), "path": ffmpeg_path or ""},
        "playwright": {"installed": has_playwright},
        "asr": asr_check,
        "ocr": ocr_check,
        "data_root": str(DATA_ROOT),
        "cache_root": str(CACHE_ROOT),
    }


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Miso pluggable media worker")
    sub = p.add_subparsers(dest="command", required=True)

    p_sync = sub.add_parser("sync-draft")
    p_sync.add_argument("draft_id")

    p_proc = sub.add_parser("process")
    p_proc.add_argument("--provider", default="")
    p_proc.add_argument("source_id")

    p_ocr = sub.add_parser("ocr-assets")
    p_ocr.add_argument("source_id")
    p_ocr.add_argument("asset_ids", nargs="+")

    p_frame = sub.add_parser("frame")
    p_frame.add_argument("source_id")
    p_frame.add_argument("timecode")
    p_frame.add_argument("--ocr", action="store_true")
    p_frame.add_argument("--context", action="store_true")

    sub.add_parser("run-next")
    sub.add_parser("test-providers")

    p_retry = sub.add_parser("retry-failed", help="List or retry failed/stuck media download & ASR jobs")
    p_retry.add_argument("--run", action="store_true", help="Actually re-process retryable failed jobs (default lists only)")
    p_retry.add_argument("--provider", default="", help="Optional ASR provider override")
    return p


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    try:
        if args.command == "sync-draft":
            res = _sync_draft(args.draft_id)
        elif args.command == "process":
            res = _process_job(args.source_id, provider=args.provider or None)
        elif args.command == "ocr-assets":
            res = _ocr_assets(args.source_id, args.asset_ids)
        elif args.command == "frame":
            res = _capture_frame(args.source_id, args.timecode, args.ocr, args.context)
        elif args.command == "run-next":
            queued = []
            if JOBS_DIR.is_dir():
                for jp in sorted(JOBS_DIR.glob("*.json"), key=lambda x: x.stat().st_mtime):
                    jd = read_json(jp) or {}
                    if jd.get("state") == "queued":
                        queued.append(str(jd.get("source_id") or jp.stem))
            res = _process_job(queued[0]) if queued else {"ok": True, "idle": True}
        elif args.command == "retry-failed":
            res = _retry_failed(run=args.run, provider=args.provider or None)
        elif args.command == "test-providers":
            res = _test_providers()
        else:
            res = {"ok": False, "error": f"unknown command: {args.command}"}
        print(json.dumps(res, ensure_ascii=False, indent=2))
        sys.exit(0 if res.get("ok") else 1)
    except Exception as exc:
        print(json.dumps({"ok": False, "error": {"user_message": str(exc)}}, ensure_ascii=False))
        sys.exit(1)


if __name__ == "__main__":
    main()
