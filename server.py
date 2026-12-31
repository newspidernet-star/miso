#!/usr/bin/env python3
"""Miso — Multimodal Personal Inbox & AI-Ready Review Workbench.

The core HTTP server is intentionally dependency-free (pure Python stdlib).
It manages local drafts, media streaming with HTTP Range support, full-text
search, layered AI understanding write-back, optional passphrase auth, and
background media worker orchestration.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import hmac
import json
import mimetypes
import os
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import shutil
import gzip
import zipfile
from datetime import datetime
from email.parser import BytesParser
from email.policy import default as email_policy
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from urllib.parse import quote, unquote, urlparse, parse_qs

try:
    import douyin_login_cdp
except ImportError:
    douyin_login_cdp = None

MISO_VERSION = "0.1.0"


def _load_dotenv() -> None:
    env_file = Path(__file__).parent / ".env"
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


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


APP_ROOT = Path(__file__).resolve().parent
DATA_ROOT = Path(os.environ.get("MISO_DATA_ROOT", APP_ROOT / "data"))
COW_ROOT = Path(os.environ.get("COW_REVIEW_COW_ROOT", DATA_ROOT))
DRAFTS_DIR = Path(os.environ.get("COW_REVIEW_DRAFTS_DIR", COW_ROOT / "intake/drafts"))
JOBS_DIR = Path(os.environ.get("COW_REVIEW_JOBS_DIR", COW_ROOT / "intake/jobs"))
BATCHES_DIR = Path(os.environ.get("COW_REVIEW_BATCHES_DIR", COW_ROOT / "intake/batches"))
REVIEW_DIR = Path(os.environ.get("COW_REVIEW_STATE_DIR", COW_ROOT / "intake/review"))
STATIC_DIR = Path(os.environ.get("COW_REVIEW_STATIC_DIR", APP_ROOT / "static"))
INTAKE_SCRIPT = Path(os.environ.get("COW_REVIEW_INTAKE_SCRIPT", APP_ROOT / "intake.py"))
WORKER_SCRIPT = Path(os.environ.get("COW_REVIEW_WORKER_SCRIPT", APP_ROOT / "worker.py"))
WORKER_CACHE_ROOT = Path(os.environ.get("COW_REVIEW_CACHE_ROOT", DATA_ROOT / "cache"))
STAGING_ROOT = Path(os.environ.get("COW_REVIEW_STAGING_ROOT", COW_ROOT / "intake/staging"))
SESSIONS_ROOT = Path(os.environ.get("COW_REVIEW_SESSIONS_ROOT", COW_ROOT / "intake/sessions"))
HANDOFF_ROOT = Path(os.environ.get("COW_REVIEW_HANDOFF_ROOT", DATA_ROOT / "agent-inbox"))
PRESERVE_ROOT = Path(
    os.environ.get("MISO_MEDIA_ROOT")
    or os.environ.get("COW_REVIEW_PRESERVE_ROOT")
    or (DATA_ROOT / "media")
)
EXPORT_TMP_ROOT = Path(os.environ.get("COW_REVIEW_EXPORT_TMP_ROOT", WORKER_CACHE_ROOT / ".review-exports"))
_VAULT_ENV = (os.environ.get("MISO_VAULT_ROOT") or os.environ.get("COW_REVIEW_VAULT_ROOT") or "").strip()
VAULT_ROOT = Path(_VAULT_ENV) if _VAULT_ENV else (DATA_ROOT / "vault")
DAILY_TEMPLATE = Path(os.environ.get("COW_REVIEW_DAILY_TEMPLATE", VAULT_ROOT / "99-日记模板/日记模板.md"))
DAILY_DIR = Path(os.environ.get("COW_REVIEW_DAILY_DIR", VAULT_ROOT / "6-日记"))
PUBLIC_REVIEW_URL = (
    os.environ.get("MISO_PUBLIC_URL")
    or os.environ.get("COW_REVIEW_PUBLIC_URL")
    or "http://127.0.0.1:8788"
).rstrip("/")
AUTH_TOKEN = os.environ.get("MISO_AUTH_TOKEN", "").strip()
DISABLE_DAILY_SYNC = _env_bool("MISO_DISABLE_DAILY_SYNC", default=(not bool(_VAULT_ENV)))
_EXPLICIT_DISABLE_DOUYIN = _env_bool("MISO_DISABLE_DOUYIN_CONSOLE", default=False)
ENABLE_DOUYIN = (not _EXPLICIT_DISABLE_DOUYIN) and _env_bool("MISO_ENABLE_DOUYIN", default=False)
DISABLE_DOUYIN_CONSOLE = not ENABLE_DOUYIN


def _auth_cookie_token() -> str:
    if not AUTH_TOKEN:
        return ""
    return hmac.new(AUTH_TOKEN.encode("utf-8"), b"miso-session-v1", hashlib.sha256).hexdigest()


def _is_request_authorized(headers) -> bool:
    if not AUTH_TOKEN:
        return True
    auth_header = str(headers.get("Authorization") or "").strip()
    if auth_header.lower().startswith("bearer "):
        supplied = auth_header[7:].strip()
        if supplied and hmac.compare_digest(supplied, AUTH_TOKEN):
            return True
    token_header = str(headers.get("X-Miso-Token") or "").strip()
    if token_header and hmac.compare_digest(token_header, AUTH_TOKEN):
        return True
    raw_cookie = str(headers.get("Cookie") or "")
    if raw_cookie:
        jar = SimpleCookie()
        try:
            jar.load(raw_cookie)
            morsel = jar.get("miso_session")
            if morsel and hmac.compare_digest(morsel.value, _auth_cookie_token()):
                return True
        except Exception:
            pass
    return False


def _render_login_html() -> bytes:
    html = """<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>登录 · Miso</title>
  <style>
    *{box-sizing:border-box}
    body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;
      background:#f4f6f9;color:#152256;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Noto Sans SC",sans-serif}
    .card{width:min(380px,92vw);padding:32px 28px;border-radius:18px;background:#fff;
      box-shadow:0 16px 48px rgba(15,23,42,.08),0 1px 3px rgba(15,23,42,.06)}
    .brand{display:flex;align-items:center;gap:12px;margin-bottom:20px}
    .brand span{font-size:22px;font-weight:700;letter-spacing:-.02em}
    p{margin:0 0 18px;color:#475569;font-size:14px;line-height:1.5}
    input{width:100%;padding:11px 13px;border:1px solid #cbd5e1;border-radius:10px;font-size:15px;outline:none}
    input:focus{border-color:#0880F7;box-shadow:0 0 0 3px rgba(8,128,247,.14)}
    button{margin-top:14px;width:100%;padding:11px;border:0;border-radius:10px;background:#152256;
      color:#fff;font-size:15px;font-weight:600;cursor:pointer}
    button:hover{background:#0880F7}
    .err{margin-top:10px;min-height:18px;color:#dc2626;font-size:13px}
  </style>
</head>
<body>
  <form class="card" id="loginForm">
    <div class="brand">
      <svg width="42" height="26" viewBox="0 0 56 34" fill="none" aria-hidden="true">
        <defs>
          <linearGradient id="g" x1="2" y1="2" x2="54" y2="32" gradientUnits="userSpaceOnUse">
            <stop stop-color="#152256"/><stop offset="1" stop-color="#0880F7"/>
          </linearGradient>
          <mask id="m"><rect width="56" height="34" fill="white"/><rect x="20.4" y="6.8" width="5.4" height="20.4" rx="2.7" fill="black"/></mask>
        </defs>
        <g mask="url(#m)">
          <path d="M 2 14 C 2 7.4 7.4 2 14 2 C 20.6 2 26 7.4 26 14 V 31 H 2 Z" fill="url(#g)"/>
          <path d="M 20.5 10 C 20.5 5 24.8 2 30.8 2 C 36.5 2 40 5.4 40 9.6 C 40 13.5 37 15.6 32.8 17 C 37.5 18.4 40.5 21 40.5 25.2 C 40.5 29.5 36.5 32 30.5 32 C 24.5 32 20.5 29 20.5 24 Z" fill="url(#g)"/>
        </g>
        <circle cx="48.5" cy="24.5" r="5.5" fill="#0880F7"/>
      </svg>
      <span>miso</span>
    </div>
    <p>此 Miso 实例已开启访问保护，请输入 <code>MISO_AUTH_TOKEN</code> 口令继续。</p>
    <input id="tok" type="password" autocomplete="current-password" placeholder="输入访问口令…" autofocus required />
    <button type="submit">进入 Miso</button>
    <div class="err" id="err"></div>
  </form>
  <script>
    document.getElementById('loginForm').addEventListener('submit', async (e) => {
      e.preventDefault();
      const err = document.getElementById('err');
      err.textContent = '';
      const res = await fetch('/api/auth/login', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ token: document.getElementById('tok').value })
      });
      if (res.ok) { location.replace('/'); return; }
      const data = await res.json().catch(() => ({}));
      err.textContent = data.error || '口令不正确';
    });
  </script>
</body>
</html>"""
    return html.encode("utf-8")


def _load_legacy_path_map() -> list[tuple[str, Path]]:
    raw = os.environ.get("MISO_LEGACY_PATH_MAP", "").strip()
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return [(str(k).replace("\\", "/"), Path(str(v))) for k, v in parsed.items() if k and v]
    except Exception:
        pass
    return []


_LEGACY_PATH_MAP = _load_legacy_path_map()


def _remap_legacy_path(raw: str | Path) -> Path:
    s = str(raw or "").strip()
    if not s:
        return Path("")
    p = Path(s)
    if p.exists():
        return p
    norm = s.replace("\\", "/")
    for prefix, target_root in _LEGACY_PATH_MAP:
        if norm.startswith(prefix):
            return target_root / norm[len(prefix):]
    return p
STATE_LOCK = threading.Lock()
ID_RE = re.compile(r"^[A-Za-z0-9._-]{4,160}$")
ASSET_ID_RE = re.compile(r"^(attachment|source-image|video|audio|frame)-(\d+)$")
MAX_WEB_INTAKE_BYTES = 96 * 1024 * 1024
MAX_WEB_INTAKE_FILE_BYTES = 64 * 1024 * 1024
MAX_WEB_INTAKE_FILES = 20


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def parse_last_json_object(output: str) -> dict:
    """Accept tools that print harmless initialization logs before final JSON."""
    text = str(output or "").strip()
    candidates = [0] + [match.end() for match in re.finditer(r"\n(?=\{)", text)]
    for start in reversed(candidates):
        try:
            value = json.loads(text[start:])
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    raise json.JSONDecodeError("no JSON object found", text, 0)


def atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp_name, 0o600)
        os.replace(tmp_name, path)
    finally:
        try:
            os.unlink(tmp_name)
        except FileNotFoundError:
            pass


def valid_id(item_id: str) -> bool:
    return bool(ID_RE.fullmatch(item_id))


def load_batch_index() -> dict[str, dict]:
    index: dict[str, dict] = {}
    for path in sorted(BATCHES_DIR.glob("*.json")):
        data = read_json(path, {}) or {}
        batch_id = str(data.get("id") or path.stem)
        for entry in data.get("items") or data.get("sources") or []:
            draft_id = entry.get("draft_id") or entry.get("source_id") or entry.get("id")
            if draft_id:
                index[str(draft_id)] = {
                    "batch_id": batch_id,
                    "sequence": entry.get("sequence") or entry.get("index"),
                    "batch_state": entry.get("state") or entry.get("status"),
                }
    return index


def load_review(item_id: str) -> dict:
    return read_json(REVIEW_DIR / f"{item_id}.json", {}) or {}


def save_review(item_id: str, updates: dict, event: dict | None = None) -> dict:
    with STATE_LOCK:
        state = load_review(item_id)
        state.update(updates)
        if event:
            recorded = dict(event)
            recorded.setdefault("at", now_iso())
            recorded.setdefault("event_id", f"ev-{datetime.now().strftime('%Y%m%d%H%M%S%f')}")
            state.setdefault("events", []).append(recorded)
            state["events"] = state["events"][-500:]
        state["item_id"] = item_id
        state["updated_at"] = now_iso()
        atomic_json(REVIEW_DIR / f"{item_id}.json", state)
        return state


def parse_datetime(value) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.astimezone()
    return parsed.astimezone()


def event_label(event_type: str, detail: str | None = None) -> str:
    labels = {
        "collected": "收纳资料",
        "title_added": "添加标题",
        "note_added": "添加本人备注",
        "ai_analysis_saved": "写入 AI 理解",
        "ocr_completed": "完成图片 OCR",
        "frame_saved": "保存人工选帧",
        "assets_preserved": "保留原件到媒体库",
        "dispatched": "交给智能体",
        "completed_vault": "完成并写入 Obsidian",
        "project_absorbed": "项目已吸收",
        "source_saved": "仅保存来源",
        "discarded": "无价值，不入库",
    }
    return labels.get(event_type, detail or event_type)


def item_activity(item_id: str, title: str, draft: dict, review: dict) -> list[dict]:
    """Build an append-only-looking activity stream without rewriting legacy data."""
    events: list[dict] = []

    def add(event_type: str, at, *, detail: str = "", destination=None, significant=True, event_id=None):
        parsed = parse_datetime(at)
        if not parsed:
            return
        events.append({
            "event_id": event_id or f"legacy-{event_type}-{item_id}-{parsed.isoformat()}",
            "item_id": item_id,
            "title": title,
            "type": event_type,
            "label": event_label(event_type, detail),
            "detail": str(detail or ""),
            "destination": destination,
            "significant": bool(significant),
            "at": parsed.isoformat(timespec="seconds"),
            "date": parsed.date().isoformat(),
        })

    add("collected", draft.get("created_at"), detail=draft.get("kind") or "资料")
    explicit = review.get("events") if isinstance(review.get("events"), list) else []
    explicit_types = {str(value.get("type")) for value in explicit if isinstance(value, dict)}
    for value in explicit:
        if not isinstance(value, dict):
            continue
        add(
            str(value.get("type") or "activity"), value.get("at"),
            detail=str(value.get("detail") or ""), destination=value.get("destination"),
            significant=value.get("significant", True), event_id=value.get("event_id"),
        )

    source_items, _ = normalized_source_items(draft)
    if "note_added" not in explicit_types:
        for value in source_items:
            if value.get("role") == "user_note":
                add("note_added", value.get("received_at"), detail=value.get("item_id") or "本人备注")
    if "dispatched" not in explicit_types and review.get("dispatched_at"):
        add("dispatched", review.get("dispatched_at"), detail=review.get("dispatch_method") or "交接",
            destination=review.get("agent_destination"))
    outcome = str(review.get("outcome") or "")
    if outcome and outcome not in explicit_types and review.get("completed_at"):
        add(outcome, review.get("completed_at"), detail=review.get("final_destination") or "",
            destination=review.get("final_destination"))
    if "assets_preserved" not in explicit_types and review.get("preserved_at"):
        add("assets_preserved", review.get("preserved_at"), detail=f"{len(review.get('preserved_assets') or [])} 个原件")

    deduped = {}
    for event in events:
        deduped[event["event_id"]] = event
    return sorted(deduped.values(), key=lambda value: value["at"])


def calendar_events(month: str | None = None, day: str | None = None, query: str = "") -> dict:
    if month and not re.fullmatch(r"\d{4}-\d{2}", month):
        raise RuntimeError("月份格式应为 YYYY-MM")
    if day and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        raise RuntimeError("日期格式应为 YYYY-MM-DD")
    needle = str(query or "").strip().lower()
    events = []
    for draft_path in DRAFTS_DIR.glob("*.json"):
        draft = read_json(draft_path, {}) or {}
        item_id = str(draft.get("id") or draft_path.stem)
        if not valid_id(item_id):
            continue
        review = load_review(item_id)
        title = compact_title(draft, review)
        for event in item_activity(item_id, title, draft, review):
            if month and not event["date"].startswith(month):
                continue
            if day and event["date"] != day:
                continue
            haystack = f"{title} {event.get('label')} {event.get('detail')} {event.get('destination') or ''}".lower()
            if needle and needle not in haystack:
                continue
            events.append(event)
    events.sort(key=lambda value: value["at"], reverse=True)
    days = {}
    for event in events:
        bucket = days.setdefault(event["date"], {
            "date": event["date"], "total": 0, "collected": 0, "notes": 0,
            "dispatched": 0, "completed": 0, "background": 0,
        })
        bucket["total"] += 1
        if event["type"] == "collected":
            bucket["collected"] += 1
        elif event["type"] == "note_added":
            bucket["notes"] += 1
        elif event["type"] == "dispatched":
            bucket["dispatched"] += 1
        elif event["type"] in {"completed_vault", "project_absorbed", "source_saved", "discarded"}:
            bucket["completed"] += 1
        if not event.get("significant", True):
            bucket["background"] += 1
    return {"events": events, "days": sorted(days.values(), key=lambda value: value["date"])}


def daily_note_summary(day: str) -> dict:
    payload = calendar_events(day=day)
    events = payload["events"]
    counts = payload["days"][0] if payload["days"] else {
        "date": day, "total": 0, "collected": 0, "notes": 0,
        "dispatched": 0, "completed": 0, "background": 0,
    }
    meaningful = [event for event in events if event.get("significant", True)]
    seen = set()
    recent = []
    for event in meaningful:
        if event["item_id"] in seen:
            continue
        seen.add(event["item_id"])
        recent.append(event)
        if len(recent) >= 5:
            break
    lines = [
        "<!-- cow-review-daily:start -->",
        "> [!info]- 当天资料处理（Cow Review）",
        f"> - 收纳 {counts['collected']} 条 · 本人备注 {counts['notes']} 条 · 交给智能体 {counts['dispatched']} 条 · 完成 {counts['completed']} 条",
        f"> - [在审核台查看当天记录]({PUBLIC_REVIEW_URL}/?view=calendar&date={day})",
    ]
    if recent:
        lines.append("> - 最近相关记录：")
        for event in recent:
            title = str(event.get("title") or "未命名收纳").replace("[", "［").replace("]", "］").replace("\n", " ")[:72]
            item_url = f"{PUBLIC_REVIEW_URL}/?item={quote(event['item_id'])}"
            lines.append(f">   - [{title}]({item_url}) · {event['label']}")
    lines.append("<!-- cow-review-daily:end -->")
    return {"markdown": "\n".join(lines), "counts": counts, "events": len(events)}


def sync_daily_note(day: str) -> dict:
    if DISABLE_DAILY_SYNC:
        return {"disabled": True, "path": None, "events": 0}
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(day or "")):
        raise RuntimeError("日期格式应为 YYYY-MM-DD")
    summary = daily_note_summary(day)
    DAILY_DIR.mkdir(parents=True, exist_ok=True)
    target = DAILY_DIR / f"{day}.md"
    if target.exists():
        text = target.read_text(encoding="utf-8")
    elif DAILY_TEMPLATE.is_file():
        text = DAILY_TEMPLATE.read_text(encoding="utf-8").replace("{{date:YYYY-MM-DD}}", day)
    else:
        text = (
            f"---\ntags:\n  - 日记\n  - 隐身\ndate: \"{day}\"\n---\n\n"
            "## 今天顺手要做的小事\n\n- [ ]\n\n---\n\n## 灵感与碎碎念\n\n-\n\n---\n\n"
            "## 睡前一句话复盘\n\n-\n\n---\n\n> [!info]- 今天知识库发生了什么\n"
        )
    block = summary["markdown"]
    marker = re.compile(r"<!-- cow-review-daily:start -->.*?<!-- cow-review-daily:end -->", re.S)
    if marker.search(text):
        updated = marker.sub(block, text)
    else:
        ledger = "\n---\n\n> [!info]- 今天知识库发生了什么"
        if ledger in text:
            updated = text.replace(ledger, f"\n\n{block}{ledger}", 1)
        else:
            updated = text.rstrip() + f"\n\n{block}\n"
    if updated != text:
        fd, tmp_name = tempfile.mkstemp(prefix=f".{day}.", suffix=".tmp", dir=DAILY_DIR)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(updated)
                if not updated.endswith("\n"):
                    handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, target)
        finally:
            Path(tmp_name).unlink(missing_ok=True)
    return {"path": str(target), **summary}


def smart_title_cut(value: str, limit: int = 160) -> str:
    """Truncate a caption to `limit` chars while preserving original line breaks."""
    lines = [" ".join(ln.split()) for ln in str(value or "").splitlines() if ln.strip()]
    text = "\n".join(lines)
    if len(text) <= limit:
        return text
    cut = text[:limit]
    # Drop a trailing incomplete hashtag token (e.g. "#MyS")
    cut = re.sub(r"\s*#[^\s#]*$", "", cut)
    # Drop a trailing incomplete word if we are mid-token
    if len(cut) == limit and text[limit] not in " \t\n#，。、；：！？,.!?;:":
        cut = re.sub(r"[A-Za-z0-9]+$", "", cut).rstrip()
    cut = cut.rstrip(" .,-、，。；：:;·#")
    return cut or text[:limit]


def compact_title(draft: dict, review: dict, job: dict | None = None) -> str:
    placeholders = {"", "等待解析标题", "添加标题", "未命名收纳", "未命名记录"}

    def meaningful(value) -> str:
        compact = "\n".join(" ".join(ln.split()) for ln in str(value or "").splitlines() if ln.strip())
        attachment_counter = re.fullmatch(r"[（(]\s*\d+\s*个[^）)]*附件\s*[）)]", compact)
        return "" if compact in placeholders or attachment_counter else compact

    job_desc = ""
    if isinstance(job, dict):
        media = job.get("media") or {}
        job_desc = str(((media.get("video") or {}).get("description")) or media.get("description") or "").strip()
    draft_title = meaningful(draft.get("title"))
    best_auto = job_desc if (job_desc and len(job_desc) > len(draft_title)) else draft_title
    for value in (
        review.get("title"),
        best_auto,
        draft.get("content_preview"),
        draft.get("display_preview"),
        draft.get("preview"),
    ):
        if title := meaningful(value):
            return smart_title_cut(title, 400)

    for source in draft.get("source_items") or []:
        if not isinstance(source, dict) or source.get("role") == "user_note":
            continue
        if title := meaningful(source.get("text") or source.get("raw_text")):
            return smart_title_cut(title, 160)

    kind = str(draft.get("kind") or "").lower()
    labels = {"image": "图片记录", "image_set": "图文记录", "video": "视频记录", "audio": "音频记录", "file": "文档记录", "mixed": "混合记录"}
    label = labels.get(kind, "未命名记录")
    created = parse_datetime(draft.get("created_at"))
    return f"{label} · {created.strftime('%m月%d日 %H:%M')}" if created else label


def item_status(draft: dict, job: dict, review: dict) -> tuple[str, bool]:
    outcome = review.get("outcome")
    if outcome:
        return str(outcome), True
    draft_status = draft.get("status")
    if draft_status == "confirmed":
        return "completed_vault", True
    if draft_status == "cancelled":
        return "discarded", True
    if review.get("dispatched_at"):
        return "agent_processing", False
    job_state = job.get("state")
    if job_state == "ready_for_confirmation" or not job:
        return "pending_review", False
    error_code = str((job.get("error") or {}).get("code") or "")
    if job_state in {"skipped_unavailable", "failed_source_unavailable"} or error_code == "DOUYIN_SOURCE_UNAVAILABLE":
        return "unavailable", True
    if str(job_state).startswith("failed_"):
        return "error", False
    return str(job_state or "pending_review"), False


def media_summary(item_id: str, draft: dict, job: dict) -> dict:
    media = job.get("media") or {}
    images = media.get("images") or []
    frames = job.get("frames") or []
    attachments = draft.get("attachments") or []
    videos = media.get("videos") or ([media.get("video")] if media.get("video") else [])
    audios = media.get("audios") or ([media.get("audio")] if media.get("audio") else [])
    video = videos[0] if videos else {}
    audio = audios[0] if audios else {}
    return {
        "has_video": bool(video.get("path")),
        "video_url": f"/api/media/{item_id}/video" if video.get("path") else None,
        "duration": audio.get("duration"),
        "videos": [
            {"index": i, "url": f"/api/media/{item_id}/video/{i}", "source_item_id": x.get("source_item_id")}
            for i, x in enumerate(videos) if x.get("path")
        ],
        "audios": [
            {"index": i, "url": f"/api/media/{item_id}/audio/{i}", "source_item_id": x.get("source_item_id"), "duration": x.get("duration")}
            for i, x in enumerate(audios) if x.get("path")
        ],
        "images": [
            {
                "index": i, "asset_id": f"source-image-{i}",
                "url": f"/api/media/{item_id}/image/{i}",
                "name": x.get("name") or f"抖音原图-{i + 1}.jpg",
                "source_item_id": x.get("source_item_id") or "S001",
                "width": x.get("width"), "height": x.get("height"),
                "live_video_url": f"/api/media/{item_id}/live-image/{i}" if x.get("live_video_path") else None,
            }
            for i, x in enumerate(images)
        ],
        "frames": [
            {
                "index": i, "asset_id": f"frame-{i}",
                "url": f"/api/media/{item_id}/frame/{i}",
                "name": x.get("image_name") or f"人工选帧-{i + 1}.jpg",
                "source_item_id": x.get("source_item_id") or "S001",
                "time": x.get("time") or x.get("video_time"),
            }
            for i, x in enumerate(frames)
        ],
        "attachments": [
            {
                "index": i, "asset_id": f"attachment-{i}",
                "url": f"/api/media/{item_id}/attachment/{i}",
                "name": x.get("name") or f"附件 {i + 1}",
                "source_item_id": x.get("source_item_id") or "S001",
            }
            for i, x in enumerate(attachments)
        ],
    }


def ocr_asset_id(entry: dict, draft: dict, job: dict) -> str | None:
    """Bind old and new OCR results to the exact preview/download asset."""
    explicit = entry.get("asset_id")
    if isinstance(explicit, str) and ASSET_ID_RE.fullmatch(explicit):
        return explicit
    path_value = entry.get("path")
    if path_value:
        try:
            target = Path(path_value).resolve()
            for index, image in enumerate((job.get("media") or {}).get("images") or []):
                if image.get("path") and Path(image["path"]).resolve() == target:
                    return f"source-image-{index}"
            for index, attachment in enumerate(draft.get("attachments") or []):
                if attachment.get("staging_path") and Path(attachment["staging_path"]).resolve() == target:
                    return f"attachment-{index}"
        except (OSError, RuntimeError):
            pass
    digest = entry.get("attachment_sha256") or entry.get("sha256")
    for index, attachment in enumerate(draft.get("attachments") or []):
        if digest and digest == attachment.get("sha256"):
            return f"attachment-{index}"
    return None


def preview_image_index(asset_id: str | None, draft: dict, job: dict) -> int | None:
    if not asset_id:
        return None
    match = ASSET_ID_RE.fullmatch(asset_id)
    if not match:
        return None
    kind, index_text = match.groups()
    index = int(index_text)
    image_count = len(((job.get("media") or {}).get("images") or []))
    attachment_count = len(draft.get("attachments") or [])
    if kind == "source-image":
        return index
    if kind == "attachment":
        return image_count + index
    if kind == "frame":
        return image_count + attachment_count + index
    return None


def user_notes(draft: dict) -> list[dict]:
    """Normalize schema-v2 notes while keeping old drafts compatible."""
    notes = []
    for index, value in enumerate(draft.get("user_notes") or [], 1):
        if isinstance(value, dict):
            text = str(value.get("text") or "").strip()
            sequence = value.get("sequence")
            received_at = value.get("received_at")
        else:
            text = str(value).strip()
            sequence = index
            received_at = None
        if text:
            notes.append({"sequence": sequence, "received_at": received_at, "text": text})
    return notes



_HASH_TAG_RE = re.compile(r"#([^\s#，。、；：,.!！?？]+)")


def _extract_hash_tags(text: str) -> tuple[list[str], str]:
    """Extract #tags (1-12 chars) and return (deduped_tags, remaining_note_text)."""
    raw = str(text or "")
    tags: list[str] = []
    seen: set[str] = set()

    def _repl(match: re.Match) -> str:
        t = match.group(1).strip()
        if 1 <= len(t) <= 12:
            if t not in seen:
                seen.add(t)
                tags.append(t)
            return ""
        return match.group(0)

    cleaned = _HASH_TAG_RE.sub(_repl, raw)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned).strip()
    return tags, cleaned


def _collect_item_tags_split(draft: dict, review: dict, job: dict | None = None) -> tuple[list[str], list[str], list[str]]:
    """Return (all_tags, author_tags, user_tags) keeping provenance strictly distinct."""
    author_tags: list[str] = []
    user_tags: list[str] = []
    seen_author: set[str] = set()
    seen_user: set[str] = set()

    def _add(target: list[str], seen: set[str], raw):
        val = str(raw or "").strip().lstrip("#")
        key = val.lower()
        if val and key not in seen:
            seen.add(key)
            target.append(val)

    # Author hashtags from media metadata and original captions
    if isinstance(job, dict):
        media = job.get("media") or {}
        for src in ((media.get("video") or {}).get("tags") or [], media.get("tags") or []):
            if isinstance(src, list):
                for t in src:
                    _add(author_tags, seen_author, t)
    for text_src in (draft.get("title"), draft.get("raw_text"), draft.get("preview")):
        if text_src:
            extracted, _ = _extract_hash_tags(str(text_src))
            for t in extracted:
                _add(author_tags, seen_author, t)

    # User manual tags from draft.tags / review.tags
    has_explicit = isinstance(review.get("tags"), list)
    for src in (draft.get("tags") or [], review.get("tags") or []):
        if isinstance(src, list):
            for t in src:
                _add(user_tags, seen_user, t)

    # Unified display list honors explicit review.tags overrides (when user edits/deletes tags)
    if has_explicit:
        combined: list[str] = []
        seen_all: set[str] = set()
        for src in (draft.get("tags") or [], review.get("tags") or []):
            if isinstance(src, list):
                for t in src:
                    _add(combined, seen_all, t)
    else:
        combined = []
        seen_all = set()
        for t in user_tags + author_tags:
            _add(combined, seen_all, t)
    return combined, author_tags, user_tags


def _collect_item_tags(draft: dict, review: dict, job: dict | None = None) -> list[str]:
    combined, _, _ = _collect_item_tags_split(draft, review, job)
    return combined


def _load_ai_analyses(review: dict) -> list[dict]:
    """Return normalized layered AI understanding entries (never mixed with user_notes)."""
    raw = review.get("ai_analyses")
    if not isinstance(raw, list):
        return []
    out: list[dict] = []
    for entry in raw:
        if not isinstance(entry, dict):
            continue
        content = str(entry.get("content") or "").strip()
        if not content:
            continue
        out.append({
            "id": str(entry.get("id") or f"ai-{len(out) + 1}"),
            "title": str(entry.get("title") or "").strip()[:120],
            "content": content,
            "source_agent": str(entry.get("source_agent") or "AI Agent").strip()[:80],
            "model": str(entry.get("model") or "").strip()[:80],
            "tags": [str(t).strip().lstrip("#")[:24] for t in (entry.get("tags") or []) if str(t or "").strip()][:16],
            "created_at": entry.get("created_at") or "",
            "updated_at": entry.get("updated_at") or entry.get("created_at") or "",
        })
    return out


def save_ai_analysis(
    item_id: str,
    content: str,
    *,
    title: str = "",
    source_agent: str = "",
    model: str = "",
    tags: list[str] | None = None,
    analysis_id: str = "",
) -> dict:
    """Persist an AI agent's understanding into review/<id>.json strictly separate from user_notes."""
    clean_content = str(content or "").strip()
    if not clean_content:
        raise RuntimeError("AI 理解正文不能为空")
    if len(clean_content.encode("utf-8")) > 120_000:
        raise RuntimeError("AI 理解正文过长（上限 120 KB）")
    clean_title = " ".join(str(title or "").split())[:120]
    clean_agent = " ".join(str(source_agent or "AI Agent").split())[:80] or "AI Agent"
    clean_model = " ".join(str(model or "").split())[:80]
    clean_tags: list[str] = []
    if isinstance(tags, list):
        seen = set()
        for t in tags:
            val = str(t or "").strip().lstrip("#")[:24]
            if val and val.lower() not in seen:
                seen.add(val.lower())
                clean_tags.append(val)
    ts = now_iso()
    with STATE_LOCK:
        state = load_review(item_id)
        entries = _load_ai_analyses(state)
        saved_entry = None
        if analysis_id:
            for existing in entries:
                if existing["id"] == analysis_id:
                    existing["title"] = clean_title
                    existing["content"] = clean_content
                    existing["source_agent"] = clean_agent
                    existing["model"] = clean_model
                    existing["tags"] = clean_tags
                    existing["updated_at"] = ts
                    saved_entry = existing
                    break
        if saved_entry is None:
            saved_entry = {
                "id": analysis_id or f"ai-{datetime.now().strftime('%Y%m%d%H%M%S')}-{secrets.token_hex(3)}",
                "title": clean_title,
                "content": clean_content,
                "source_agent": clean_agent,
                "model": clean_model,
                "tags": clean_tags,
                "created_at": ts,
                "updated_at": ts,
            }
            entries.insert(0, saved_entry)
        entries = entries[:50]
        state["ai_analyses"] = entries
        state["item_id"] = item_id
        state["updated_at"] = ts
        state.setdefault("events", []).append({
            "event_id": f"ev-{datetime.now().strftime('%Y%m%d%H%M%S%f')}",
            "type": "ai_analysis_saved",
            "detail": f"{clean_agent}{f' ({clean_model})' if clean_model else ''}",
            "significant": True,
            "at": ts,
        })
        state["events"] = state["events"][-500:]
        atomic_json(REVIEW_DIR / f"{item_id}.json", state)
    _SEARCH_INDEX_CACHE["ts"] = 0.0
    return {"ok": True, "analysis": saved_entry, "ai_analyses": entries}


def delete_ai_analysis(item_id: str, analysis_id: str) -> dict:
    aid = str(analysis_id or "").strip()
    if not aid:
        raise RuntimeError("缺少 analysis_id")
    ts = now_iso()
    removed = 0
    with STATE_LOCK:
        state = load_review(item_id)
        entries = _load_ai_analyses(state)
        kept = [e for e in entries if e["id"] != aid]
        removed = len(entries) - len(kept)
        if removed:
            state["ai_analyses"] = kept
            state["item_id"] = item_id
            state["updated_at"] = ts
            atomic_json(REVIEW_DIR / f"{item_id}.json", state)
    if removed:
        _SEARCH_INDEX_CACHE["ts"] = 0.0
    return {"ok": True, "removed": removed, "ai_analyses": kept}


def normalized_source_items(draft: dict) -> tuple[list[dict], bool]:
    """Return ordered v3 material/note entries without rewriting old drafts."""
    raw_items = draft.get("source_items")
    if isinstance(raw_items, list) and raw_items:
        items = []
        for index, value in enumerate(raw_items, 1):
            if not isinstance(value, dict):
                continue
            role = value.get("role") or value.get("content_role") or "source"
            item_id = value.get("item_id") or f"{'N' if role == 'user_note' else 'S'}{index:03d}"
            public_attachments = []
            for attachment in value.get("attachments") or []:
                if not isinstance(attachment, dict):
                    continue
                public_attachments.append({
                    key: attachment.get(key)
                    for key in ("name", "kind", "mime", "size", "source_item_id")
                    if attachment.get(key) is not None
                })
            items.append({
                "item_id": item_id,
                "sequence": value.get("sequence") or index,
                "role": role,
                "kind": value.get("kind") or ("note" if role == "user_note" else "text"),
                "received_at": value.get("received_at"),
                "text": value.get("text") or value.get("raw_text") or "",
                "urls": value.get("urls") or [],
                # Never expose staging_path or other server-only filesystem
                # metadata through the browser API.
                "attachments": public_attachments,
            })
        return sorted(items, key=lambda x: int(x.get("sequence") or 0)), bool(draft.get("source_order_known", True))
    # Legacy drafts did not retain interleaving. Expose the uncertainty rather
    # than inventing chronology.
    items = []
    if ((draft.get("raw_text") or "") + "\n" + (draft.get("extracted_text") or "")).strip() or draft.get("attachments"):
        items.append({
            "item_id": "S001", "sequence": 1, "role": "source",
            "kind": draft.get("kind") or "text", "received_at": draft.get("created_at"),
            "text": draft.get("raw_text") or "", "urls": draft.get("urls") or [],
            "attachments": draft.get("attachments") or [],
        })
    for index, note in enumerate(user_notes(draft), 1):
        items.append({
            "item_id": f"N{index:03d}", "sequence": len(items) + 1,
            "role": "user_note", "kind": "note", "received_at": note.get("received_at"),
            "text": note.get("text") or "", "urls": [], "attachments": [],
        })
    return items, False


def safe_download_name(name: str, fallback: str) -> str:
    value = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "-", str(name or "")).strip(" .")
    return value[:180] or fallback


def path_metadata(path: Path | None) -> tuple[int | None, str | None]:
    if not path or not path.is_file():
        return None, None
    return path.stat().st_size, mimetypes.guess_type(path.name)[0] or "application/octet-stream"


def asset_catalog(item_id: str, draft: dict, job: dict) -> list[dict]:
    """Build a stable, allow-listed list of files for download/export/preserve."""
    assets = []
    media = job.get("media") or {}
    attachment_paths: set[str] = set()
    for index, value in enumerate(draft.get("attachments") or []):
        path = media_path(item_id, "attachment", index, _skip_load=True, draft=draft, job=job)
        if path:
            attachment_paths.add(str(path))
        size, mime = path_metadata(path)
        kind = value.get("kind") or ((mime or "").split("/", 1)[0] if mime else "file")
        assets.append({
            "asset_id": f"attachment-{index}", "source_item_id": value.get("source_item_id"),
            "role": "original", "kind": kind, "name": value.get("name") or f"附件-{index + 1}",
            "size": size, "mime": mime, "available": bool(path),
            "url": f"/api/download/{item_id}/attachment-{index}",
            "preview_url": f"/api/media/{item_id}/attachment/{index}",
            "extracted_text": value.get("extracted_text") or "",
            "default_selected": kind == "image",
        })
    for index, value in enumerate(media.get("images") or []):
        path = media_path(item_id, "image", index, _skip_load=True, draft=draft, job=job)
        size, mime = path_metadata(path)
        assets.append({
            "asset_id": f"source-image-{index}", "source_item_id": value.get("source_item_id") or "S001",
            "role": "original", "kind": "image", "name": value.get("name") or f"抖音原图-{index + 1}.jpg",
            "size": size, "mime": mime, "available": bool(path),
            "url": f"/api/download/{item_id}/source-image-{index}",
            "preview_url": f"/api/media/{item_id}/image/{index}", "default_selected": True,
            "live_video_url": f"/api/media/{item_id}/live-image/{index}" if value.get("live_video_path") else None,
        })
    videos = media.get("videos") or ([media.get("video")] if media.get("video") else [])
    for index, video in enumerate(videos):
        if not video.get("path"):
            continue
        path = media_path(item_id, "video", index, _skip_load=True, draft=draft, job=job)
        if path and str(path) in attachment_paths:
            continue
        size, mime = path_metadata(path)
        assets.append({
            "asset_id": f"video-{index}", "source_item_id": video.get("source_item_id") or "S001",
            "role": "original", "kind": "video", "name": Path(video.get("path") or "source.mp4").name,
            "size": size, "mime": mime, "available": bool(path),
            "url": f"/api/download/{item_id}/video-{index}", "preview_url": f"/api/media/{item_id}/video/{index}",
            "default_selected": False,
        })
    audios = media.get("audios") or ([media.get("audio")] if media.get("audio") else [])
    for index, audio in enumerate(audios):
        if not audio.get("path"):
            continue
        path = media_path(item_id, "audio", index, _skip_load=True, draft=draft, job=job)
        if path and str(path) in attachment_paths:
            continue
        size, mime = path_metadata(path)
        assets.append({
            "asset_id": f"audio-{index}", "source_item_id": audio.get("source_item_id") or "S001",
            "role": "original", "kind": "audio", "name": Path(audio.get("path") or "source.mp3").name,
            "size": size, "mime": mime, "available": bool(path),
            "url": f"/api/download/{item_id}/audio-{index}", "preview_url": None,
            "default_selected": False,
        })
    for index, value in enumerate(job.get("frames") or []):
        path = media_path(item_id, "frame", index, _skip_load=True, draft=draft, job=job)
        size, mime = path_metadata(path)
        stamp = str(value.get("time") or value.get("video_time") or index).replace(".", "-")
        assets.append({
            "asset_id": f"frame-{index}", "source_item_id": value.get("source_item_id") or "S001",
            "role": "derived", "kind": "frame", "name": f"人工选帧-{stamp}.jpg",
            "size": size, "mime": mime, "available": bool(path),
            "url": f"/api/download/{item_id}/frame-{index}",
            "preview_url": f"/api/media/{item_id}/frame/{index}", "default_selected": True,
        })
    return assets


def build_item(draft: dict, job: dict, review: dict, batch: dict, include_detail: bool = False) -> dict:
    item_id = str(draft.get("id") or job.get("draft_id") or job.get("source_id"))
    status, terminal = item_status(draft, job, review)
    content_type = job.get("content_type") or draft.get("kind") or "text"
    source_urls = draft.get("urls") or job.get("original_urls") or []
    media = media_summary(item_id, draft, job)
    notes = user_notes(draft)
    all_tags, author_tags, user_tags = _collect_item_tags_split(draft, review, job)
    ai_analyses = _load_ai_analyses(review)
    media_author = ""
    if isinstance(job, dict):
        jmedia = job.get("media") or {}
        media_author = str(((jmedia.get("video") or {}).get("author")) or jmedia.get("author") or "").strip()
    result = {
        "id": item_id,
        "title": compact_title(draft, review, job),
        "custom_title": review.get("title") or draft.get("title") or "",
        "kind": content_type,
        "platform": draft.get("platform"),
        "author": media_author or draft.get("author") or "",
        "created_at": draft.get("created_at") or job.get("created_at"),
        "status": status,
        "terminal": terminal,
        "draft_status": draft.get("status"),
        "job_state": job.get("state"),
        "job_error": job.get("error"),
        "source_url": source_urls[0] if source_urls else None,
        "sequence": batch.get("sequence"),
        "batch_id": batch.get("batch_id"),
        "preview": (draft.get("display_preview") or draft.get("preview") or "")[:320],
        "tags": all_tags,
        "author_tags": author_tags,
        "user_tags": user_tags,
        "user_note_count": len(notes),
        "user_note_preview": (notes[0]["text"][:160] if notes else ""),
        "ai_analysis_count": len(ai_analyses),
        "media": media,
        "review": review,
    }
    if include_detail:
        source_items, order_known = normalized_source_items(draft)
        note_ids = [entry.get("item_id") for entry in source_items if entry.get("role") == "user_note"]
        for index, note in enumerate(notes):
            note["item_id"] = note_ids[index] if index < len(note_ids) else f"N{index + 1:03d}"
        blocks = []
        for i, seg in enumerate(job.get("segments") or [], 1):
            blocks.append({
                "id": f"S{i:03d}", "type": "speech", "start": seg.get("start_time", 0),
                "end": seg.get("end_time"), "speaker": seg.get("speaker") or "说话人1", "text": seg.get("text") or "",
                "source_item_id": seg.get("source_item_id"),
                "timestamp_precision": seg.get("timestamp_precision") or (job.get("asr") or {}).get("timestamp_granularity") or "legacy-chunk",
            })
        for i, entry in enumerate(job.get("ocr") or [], 1):
            asset_id = ocr_asset_id(entry, draft, job)
            blocks.append({
                "id": f"P{i:03d}", "type": "image", "start": entry.get("video_time"),
                "speaker": "图片 OCR", "text": entry.get("text") or "（未识别到文字）",
                "image_index": preview_image_index(asset_id, draft, job),
                "asset_id": asset_id, "image_name": entry.get("image_name"),
                "source_item_id": entry.get("source_item_id"), "source": entry.get("source") or "",
            })
        for i, entry in enumerate(job.get("frames") or [], 1):
            frame_ocr = entry.get("ocr") or {}
            frame_text = frame_ocr.get("text") or entry.get("ocr_text") or entry.get("text")
            text_parts = [f"画面 OCR：{frame_text}" if frame_text else "已保存用户指定视频帧。"]
            context = entry.get("context") or []
            if context:
                text_parts.append("当时语境：")
                for segment in context:
                    start = format_seconds(float(segment.get("start_time") or 0))
                    end = format_seconds(float(segment.get("end_time") or 0))
                    text_parts.append(
                        f"[{start}–{end}] {segment.get('speaker') or '说话人1'}：{segment.get('text') or ''}"
                    )
            elif entry.get("context_error"):
                context_error = entry.get("context_error") or {}
                text_parts.append(f"当时语境：生成失败（{context_error.get('user_message') or '请稍后重试'}）")
            else:
                text_parts.append("当时语境：尚未生成。")
            blocks.append({
                "id": f"F{i:03d}", "type": "video_frame", "start": entry.get("time") or entry.get("video_time"),
                "speaker": "人工截帧", "text": "\n".join(text_parts), "frame_index": i - 1,
                "context": context, "context_source": entry.get("context_source"),
                "source_item_id": entry.get("source_item_id"),
            })
        source_position = {entry.get("item_id"): index for index, entry in enumerate(source_items)}
        blocks.sort(key=lambda block: (
            source_position.get(block.get("source_item_id"), 10**9),
            float(block["start"]) if isinstance(block.get("start"), (int, float)) else float("inf"),
            1 if block.get("type") == "video_frame" else 0,
        ))
        source_results = []
        for entry in job.get("source_results") or []:
            if not isinstance(entry, dict):
                continue
            error = entry.get("error") if isinstance(entry.get("error"), dict) else {}
            source_results.append({
                "source_item_id": entry.get("source_item_id"),
                "state": entry.get("state"),
                "content_type": entry.get("content_type"),
                "asset_count": entry.get("asset_count"),
                "segment_count": entry.get("segment_count"),
                "error": {
                    "code": error.get("code"),
                    "user_message": error.get("user_message"),
                    "user_action": error.get("user_action"),
                    "retryable": error.get("retryable"),
                } if error else None,
            })
        result.update({
            "raw_text": draft.get("raw_text") or job.get("raw_text") or "",
            "user_notes": notes,
            "ai_analyses": ai_analyses,
            "canonical_urls": draft.get("canonical_urls") or job.get("canonical_urls") or [],
            "timeline": blocks,
            "error": job.get("error"),
            "vault_path": draft.get("vault_path"),
            "asr": job.get("asr") or {},
            "source_items": source_items,
            "source_order_known": order_known,
            "source_results": source_results,
            "assets": asset_catalog(item_id, draft, job),
            "activity": item_activity(item_id, compact_title(draft, review, job), draft, review),
        })
    return result


def load_all_items(include_terminal: bool = True) -> list[dict]:
    batch_index = load_batch_index()
    items = []
    for draft_path in DRAFTS_DIR.glob("*.json"):
        draft = read_json(draft_path, {}) or {}
        item_id = str(draft.get("id") or draft_path.stem)
        if not valid_id(item_id):
            continue
        job = read_json(JOBS_DIR / f"{item_id}.json", {}) or {}
        item = build_item(draft, job, load_review(item_id), batch_index.get(item_id, {}))
        if include_terminal or not item["terminal"]:
            items.append(item)
    items.sort(key=lambda x: (
        0 if x.get("batch_id") else 1,
        x.get("batch_id") or "",
        x.get("sequence") if isinstance(x.get("sequence"), int) else 10**9,
        x.get("created_at") or "",
    ))
    return items



def _build_preview_excerpt(text: str, tokens: list[str], radius: int = 75, max_chars: int = 460) -> str:
    clean = re.sub(r"\s+", " ", str(text or "")).strip()
    if not clean:
        return ""
    if not tokens:
        return clean[:max_chars] + ("…" if len(clean) > max_chars else "")
    lower = clean.lower()
    ranges = []
    for tok in tokens:
        idx = lower.find(tok)
        if idx != -1:
            ranges.append((max(0, idx - radius), min(len(clean), idx + len(tok) + radius)))
    if not ranges:
        return clean[:max_chars] + ("…" if len(clean) > max_chars else "")
    ranges.sort()
    merged = [ranges[0]]
    for start, end in ranges[1:]:
        p_start, p_end = merged[-1]
        if start <= p_end + 20:
            merged[-1] = (p_start, max(p_end, end))
        else:
            merged.append((start, end))
    parts = []
    used = 0
    for start, end in merged:
        if used >= max_chars:
            break
        chunk = clean[start:end]
        remain = max_chars - used
        if len(chunk) > remain:
            chunk = chunk[:remain]
            end = start + remain
        prefix = "…" if start > 0 else ""
        suffix = "…" if end < len(clean) else ""
        parts.append(prefix + chunk + suffix)
        used += len(chunk)
    return "\n……\n".join(parts)


def _extract_snippet(text: str, tokens: list[str], radius: int = 38) -> str:
    clean = re.sub(r"\s+", " ", str(text or "")).strip()
    if not clean:
        return ""
    lower = clean.lower()
    pos = -1
    for tok in tokens:
        idx = lower.find(tok)
        if idx != -1 and (pos == -1 or idx < pos):
            pos = idx
    if pos == -1:
        return clean[: radius * 2] + ("…" if len(clean) > radius * 2 else "")
    start = max(0, pos - radius)
    end = min(len(clean), pos + radius + 24)
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(clean) else ""
    return prefix + clean[start:end] + suffix


_SEARCH_INDEX_CACHE = {"ts": 0.0, "docs": []}


def _get_search_docs() -> list[dict]:
    import time as _t
    now = _t.time()
    if _SEARCH_INDEX_CACHE["docs"] and (now - _SEARCH_INDEX_CACHE["ts"]) < 300.0:
        return _SEARCH_INDEX_CACHE["docs"]
    all_items = load_all_items()
    all_items.sort(key=lambda x: (x.get("created_at") or "", x.get("id") or ""), reverse=True)
    docs: list[dict] = []
    for summary in all_items:
        if summary.get("draft_status") == "cancelled" or summary.get("terminal"):
            continue
        item_id = summary.get("id")
        detail = load_item(item_id) if item_id else None
        src = detail or summary
        title = str(src.get("title") or summary.get("title") or "")
        source_url = str(src.get("source_url") or summary.get("source_url") or "")
        raw_text = "" if source_url else str(src.get("raw_text") or src.get("body") or "")
        notes_list = src.get("user_notes") or []
        notes_text = " ".join(
            str(n.get("text") if isinstance(n, dict) else n or "") for n in notes_list
        ).strip() or str(summary.get("user_note_preview") or "")
        ai_list = src.get("ai_analyses") or []
        ai_text = " ".join(
            f"{a.get('title') or ''} {a.get('content') or ''}".strip()
            for a in ai_list
            if isinstance(a, dict)
        ).strip()
        timeline = src.get("timeline") or []
        asr_parts, ocr_parts, crop_parts = [], [], []
        for seg in timeline:
            if not isinstance(seg, dict):
                continue
            seg_text = str(seg.get("text") or "").strip()
            if not seg_text:
                continue
            src_tag = str(seg.get("source") or "").lower()
            kind = str(seg.get("kind") or src_tag).lower()
            if src_tag == "crop_ocr":
                crop_parts.append(seg_text)
            elif "ocr" in kind:
                ocr_parts.append(seg_text)
            else:
                asr_parts.append(seg_text)
        tags_list = summary.get("tags") or src.get("tags") or []
        tags_text = " ".join(f"#{t}" for t in tags_list if t)
        author_text = str(src.get("author") or (src.get("media") or {}).get("author") or summary.get("author") or "").strip()
        attach_names = [str(a.get("name") or "") for a in (src.get("assets") or []) if isinstance(a, dict) and a.get("name")]
        attach_text = " ".join(attach_names).strip()
        asr_text = " ".join(asr_parts)
        ocr_text = " ".join(ocr_parts)
        crop_text = " ".join(crop_parts)
        preview_parts = []
        if raw_text and raw_text.strip() != title.strip():
            preview_parts.append(re.sub(r"\s+", " ", raw_text).strip()[:220])
        if asr_text:
            preview_parts.append(re.sub(r"\s+", " ", asr_text).strip()[:320])
        elif ocr_text:
            preview_parts.append(re.sub(r"\s+", " ", ocr_text).strip()[:320])
        preview_text = "\n\n".join([p for p in preview_parts if p])[:460]
        cover_url = ""
        video_url = ""
        for asset in (src.get("assets") or []):
            if not isinstance(asset, dict):
                continue
            akind = str(asset.get("kind") or asset.get("type") or "").lower()
            url = asset.get("url") or asset.get("preview_url") or ""
            if not url:
                continue
            if not cover_url and ("image" in akind or "frame" in akind or str(url).endswith((".png", ".jpg", ".jpeg", ".webp"))):
                cover_url = str(url)
            if not video_url and ("video" in akind or str(url).endswith((".mp4", ".mov", ".webm"))):
                video_url = str(url)
        media = src.get("media") or {}
        if not cover_url:
            imgs = media.get("images") or []
            if imgs:
                first_img = imgs[0]
                cover_url = first_img.get("url") if isinstance(first_img, dict) else str(first_img)
        if not video_url:
            v = media.get("video")
            if isinstance(v, dict) and v.get("url"):
                video_url = str(v["url"])
            elif isinstance(v, str) and v:
                video_url = v
        docs.append({
            "id": item_id,
            "title": title,
            "created_at": summary.get("created_at") or "",
            "source_url": source_url,
            "raw_text": raw_text,
            "tags_text": tags_text,
            "author_text": author_text,
            "attach_text": attach_text,
            "notes_text": notes_text,
            "ai_text": ai_text,
            "asr_text": asr_text,
            "ocr_text": ocr_text,
            "crop_text": crop_text,
            "combined": f"{title} {tags_text} {author_text} {attach_text} {raw_text} {notes_text} {ai_text} {crop_text} {asr_text} {ocr_text}".lower(),
            "preview_text": preview_text,
            "cover_url": cover_url,
            "video_url": video_url,
        })
    _SEARCH_INDEX_CACHE["ts"] = now
    _SEARCH_INDEX_CACHE["docs"] = docs
    return docs


def search_items(query: str, limit: int = 40) -> list[dict]:
    tokens = [t for t in str(query or "").strip().lower().split() if t]
    docs = _get_search_docs()
    results: list[dict] = []
    for d in docs:
        if len(results) >= limit:
            break
        if tokens and not all((tok in d["combined"]) or ((tok.startswith("wx-") or len(tok) >= 8) and tok in str(d["id"] or "").lower()) for tok in tokens):
            continue
        fields = [
            ("标签", d["tags_text"]),
            ("作者", d.get("author_text") or ""),
            ("备注", d["notes_text"]),
            ("AI 理解", d.get("ai_text") or ""),
            ("附件", d.get("attach_text") or ""),
            ("框选", d.get("crop_text") or ""),
            ("转写", d["asr_text"]),
            ("OCR", d["ocr_text"]),
            ("正文", d["raw_text"]),
            ("标题", d["title"]),
        ]
        match_field, snippet = "", ""
        if tokens:
            for label, val in fields:
                if val and any(tok in val.lower() for tok in tokens):
                    match_field = label
                    snippet = _extract_snippet(val, tokens)
                    break
        if not snippet:
            for label, val in [("转写", d["asr_text"]), ("正文", d["raw_text"]), ("OCR", d["ocr_text"]), ("备注", d["notes_text"])]:
                if val:
                    match_field = label
                    snippet = _extract_snippet(val, [], 42)
                    break
        results.append({
            "id": d["id"],
            "title": d["title"],
            "created_at": d["created_at"],
            "source_url": d["source_url"],
            "match_field": match_field,
            "snippet": snippet,
            "preview_text": "\n\n".join(
                f"【{lbl}】{_build_preview_excerpt(val, tokens, radius=65, max_chars=230)}"
                for lbl, val in [("AI 理解", d.get("ai_text") or ""), ("框选", d.get("crop_text") or ""), ("备注", d["notes_text"]), ("转写", d["asr_text"]), ("OCR", d["ocr_text"]), ("正文", d["raw_text"])]
                if val and (not tokens or any(tok in val.lower() for tok in tokens))
            )[:500] or d["preview_text"],
            "cover_url": d["cover_url"],
            "video_url": d["video_url"],
            "has_asr": bool(d["asr_text"]),
            "has_ocr": bool(d["ocr_text"]),
            "has_ai": bool(d.get("ai_text")),
        })
    return results

def load_item(item_id: str) -> dict | None:
    if not valid_id(item_id):
        return None
    draft = read_json(DRAFTS_DIR / f"{item_id}.json")
    if not isinstance(draft, dict):
        return None
    job = read_json(JOBS_DIR / f"{item_id}.json", {}) or {}
    return build_item(draft, job, load_review(item_id), load_batch_index().get(item_id, {}), include_detail=True)


def handoff_markdown(item: dict, asset_paths: dict[str, str] | None = None) -> str:
    """Deterministic handoff document. No model calls and no source rewriting."""
    lines = [
        f"# {item['title']}", "",
        f"- 任务 ID：`{item['id']}`",
        f"- 创建时间：{item.get('created_at') or '未知'}",
        f"- 处理状态：{item.get('status') or '未知'}",
    ]
    if item.get("source_url"):
        lines.append(f"- 主来源：{item['source_url']}")
    notes = [
        (str(note.get("item_id") or f"N{index:03d}"), str(note.get("text") if isinstance(note, dict) else note).strip())
        for index, note in enumerate(item.get("user_notes") or [], 1)
        if str(note.get("text") if isinstance(note, dict) else note).strip()
    ]
    if not notes:
        notes = [
        (str(note.get("item_id") or f"N{index:03d}"), str(note.get("text") or "").strip())
        for index, note in enumerate(item.get("source_items") or [], 1)
        if note.get("role") == "user_note" and str(note.get("text") or "").strip()
        ]
    if notes:
        lines.extend(["", "## 我的备注索引"])
        lines.extend(f"- **{note_id}**：{text}" for note_id, text in notes)
    lines.extend(["", "## 来源材料（按收纳顺序）"])
    if not item.get("source_order_known", False):
        lines.extend(["> [!warning] 历史记录：素材顺序未知", "> 旧版记录没有保存文字、附件与备注的精确交错顺序；以下只展示可确认内容。", ""])
    source_items = item.get("source_items") or []
    if source_items:
        for source in source_items:
            sid = source.get("item_id") or "S???"
            if source.get("role") == "user_note":
                lines.append(f"- `{sid}`：本人备注（正文见上方备注索引）")
                continue
            lines.extend([f"### {sid} · {source.get('kind') or '来源'}", ""])
            if (source.get("text") or "").strip():
                lines.append(str(source.get("text")).strip())
                lines.append("")
            for attachment in source.get("attachments") or []:
                lines.append(f"- 附件：{attachment.get('name') or '未命名附件'}")
    elif item.get("raw_text"):
        lines.extend([item["raw_text"].strip(), ""])
    if item.get("timeline"):
        lines.extend(["", "## ASR / OCR 时间线"])
        for block in item["timeline"]:
            start = block.get("start")
            stamp = format_seconds(start) if isinstance(start, (int, float)) else "图片"
            lines.append(f"- [{stamp}] {block.get('speaker') or ''}：{block.get('text') or ''}")
    assets = item.get("assets") or []
    legacy_originals = list((item.get("media") or {}).get("attachments") or []) + list((item.get("media") or {}).get("images") or [])
    if legacy_originals and not assets:
        lines.extend([
            "", f"原始图片 / 附件：{len(legacy_originals)} 个（不嵌入剪贴板文字）。",
            "请使用审核台的“发送原始附件”或新版原件下载功能，把原件一并交给智能体。",
        ])
    if assets:
        lines.extend(["", "## 附件索引"])
        for asset in assets:
            location = (asset_paths or {}).get(asset["asset_id"])
            suffix = f" → `{location}`" if location else ""
            size = asset.get("size")
            size_text = f" · {size} bytes" if isinstance(size, int) else ""
            lines.append(f"- `{asset['asset_id']}` · {asset.get('kind')} · {asset.get('name')}{size_text}{suffix}")
    lines.extend(["", "---", "请结合当前项目资料判断价值，不要把来源观点直接当成已经证实的事实；处理后保留任务 ID，并说明最终去向。"])
    return "\n".join(lines).strip() + "\n"


def clipboard_payload(item: dict) -> str:
    return handoff_markdown(item)


def selected_assets(item: dict, requested: list[str] | None) -> list[dict]:
    catalog = {asset["asset_id"]: asset for asset in item.get("assets") or [] if asset.get("available")}
    ids = requested if isinstance(requested, list) else [key for key, value in catalog.items() if value.get("default_selected")]
    if len(ids) > 500:
        raise RuntimeError("选择的附件过多")
    values = []
    for asset_id in ids:
        if not isinstance(asset_id, str) or asset_id not in catalog:
            raise RuntimeError("包含无效或不可用的附件")
        values.append(catalog[asset_id])
    return values


def asset_path(item_id: str, asset_id: str) -> Path | None:
    match = ASSET_ID_RE.fullmatch(asset_id)
    if not match:
        return None
    kind, index_text = match.groups()
    mapping = {"attachment": "attachment", "source-image": "image", "video": "video", "audio": "audio", "frame": "frame"}
    return media_path(item_id, mapping[kind], int(index_text))


def mark_dispatched(item_id: str, destination: str, method: str) -> dict:
    return save_review(item_id, {
        "status": "agent_processing", "dispatched_at": now_iso(),
        "agent_destination": destination or "待指定项目", "dispatch_method": method,
        "outcome": None, "completed_at": None,
    }, event={
        "type": "dispatched", "detail": method,
        "destination": destination or "待指定项目", "significant": True,
    })


def create_handoff_directory(item: dict, assets: list[dict]) -> tuple[Path, dict[str, str]]:
    target = HANDOFF_ROOT / item["id"]
    target.mkdir(parents=True, exist_ok=True)
    os.chmod(target, 0o700)
    relative = {}
    assets_dir = target / "assets"
    if assets:
        assets_dir.mkdir(parents=True, exist_ok=True)
    for position, asset in enumerate(assets, 1):
        source = asset_path(item["id"], asset["asset_id"])
        if not source:
            raise RuntimeError(f"附件不可用：{asset['asset_id']}")
        name = safe_download_name(asset.get("name"), f"asset-{position}")
        destination = assets_dir / f"{position:03d}-{name}"
        shutil.copy2(source, destination)
        relative[asset["asset_id"]] = str(destination.relative_to(target))
    (target / "00-交接说明.md").write_text(handoff_markdown(item, relative), encoding="utf-8")
    return target / "00-交接说明.md", relative


def create_export_zip(item: dict, assets: list[dict]) -> Path:
    EXPORT_TMP_ROOT.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f"{item['id']}-", suffix=".zip", dir=EXPORT_TMP_ROOT)
    os.close(fd)
    target = Path(tmp_name)
    relative = {}
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, allowZip64=True) as archive:
        for position, asset in enumerate(assets, 1):
            source = asset_path(item["id"], asset["asset_id"])
            if not source:
                raise RuntimeError(f"附件不可用：{asset['asset_id']}")
            name = safe_download_name(asset.get("name"), f"asset-{position}")
            arcname = f"assets/{position:03d}-{name}"
            archive.write(source, arcname)
            relative[asset["asset_id"]] = arcname
        archive.writestr("00-交接说明.md", handoff_markdown(item, relative))
    return target


def preserve_assets(item: dict, assets: list[dict]) -> list[dict]:
    target = PRESERVE_ROOT / item["id"]
    target.mkdir(parents=True, exist_ok=True)
    os.chmod(target, 0o700)
    records = []
    for position, asset in enumerate(assets, 1):
        source = asset_path(item["id"], asset["asset_id"])
        if not source:
            raise RuntimeError(f"附件不可用：{asset['asset_id']}")
        name = safe_download_name(asset.get("name"), f"asset-{position}")
        destination = target / f"{position:03d}-{name}"
        if not destination.exists():
            shutil.copy2(source, destination)
        records.append({
            "asset_id": asset["asset_id"], "path": str(destination),
            "size": destination.stat().st_size, "saved_at": now_iso(),
        })
    return records


def rename_pending_draft(item_id: str, title: str) -> dict | None:
    """Persist a review rename into the pending source draft as well."""
    draft = read_json(DRAFTS_DIR / f"{item_id}.json", {}) or {}
    if draft.get("status") != "pending":
        return None
    STAGING_ROOT.mkdir(parents=True, exist_ok=True)
    os.chmod(STAGING_ROOT, 0o700)
    fd, tmp_name = tempfile.mkstemp(prefix="review-title-", suffix=".txt", dir=STAGING_ROOT)
    title_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(title)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(title_path, 0o600)
        return run_intake("rename", item_id, "--title-file", str(title_path))
    finally:
        title_path.unlink(missing_ok=True)


def append_pending_note(item_id: str, note: str) -> dict:
    """Append an exact user note through the intake authority."""
    STAGING_ROOT.mkdir(parents=True, exist_ok=True)
    os.chmod(STAGING_ROOT, 0o700)
    fd, tmp_name = tempfile.mkstemp(prefix="review-note-", suffix=".txt", dir=STAGING_ROOT)
    note_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(note)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(note_path, 0o600)
        return run_intake("note", item_id, "--input-file", str(note_path))
    finally:
        note_path.unlink(missing_ok=True)


def safe_upload_name(value: str, position: int) -> str:
    """Keep a useful display name while preventing paths and control bytes."""
    name = str(value or "").replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join("_" if ord(char) < 32 else char for char in name).strip(" .")
    if not name:
        name = f"附件-{position:03d}"
    stem, suffix = os.path.splitext(name)
    suffix = suffix[:20]
    return f"{stem[:140] or f'附件-{position:03d}'}{suffix}"


def stage_web_text(directory: Path, name: str, value: str) -> Path:
    target = directory / name
    with target.open("x", encoding="utf-8") as handle:
        handle.write(value)
        handle.flush()
        os.fsync(handle.fileno())
    os.chmod(target, 0o600)
    return target



_UPLOAD_VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi", ".flv", ".wmv"}
_UPLOAD_AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac", ".opus", ".wma"}
_UPLOAD_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".heic", ".heif", ".avif", ".svg"}
_UPLOAD_TEXT_EXTS = {".txt", ".md", ".markdown", ".csv", ".json", ".yaml", ".yml", ".xml", ".log", ".py", ".js", ".ts", ".html", ".css", ".sql", ".sh", ".ini", ".toml"}


def _detect_upload_kind(name: str) -> str:
    ext = Path(str(name or "")).suffix.lower()
    if ext in _UPLOAD_VIDEO_EXTS:
        return "video"
    if ext in _UPLOAD_AUDIO_EXTS:
        return "audio"
    if ext in _UPLOAD_IMAGE_EXTS:
        return "image"
    return "file"


def _extract_document_text(path: Path, max_chars: int = 30000) -> str:
    if not path or not path.is_file():
        return ""
    ext = path.suffix.lower()
    try:
        if ext in _UPLOAD_TEXT_EXTS:
            raw = path.read_bytes()[:max_chars * 4]
            try:
                return raw.decode("utf-8").strip()[:max_chars]
            except UnicodeDecodeError:
                return raw.decode("gb18030", errors="ignore").strip()[:max_chars]
        if ext == ".pdf":
            res = subprocess.run(["pdftotext", str(path), "-"], capture_output=True, text=True, timeout=15, check=False)
            if res.returncode == 0:
                return (res.stdout or "").strip()[:max_chars]
            return ""
        if ext == ".docx":
            import xml.etree.ElementTree as ET
            with zipfile.ZipFile(path) as zf:
                if "word/document.xml" not in zf.namelist():
                    return ""
                root = ET.fromstring(zf.read("word/document.xml"))
                paras = []
                for p_el in root.iter():
                    if p_el.tag.endswith("}p"):
                        texts = [t.text for t in p_el.iter() if t.tag.endswith("}t") and t.text]
                        if texts:
                            paras.append("".join(texts))
                return "\n".join(paras).strip()[:max_chars]
        if ext == ".pptx":
            import xml.etree.ElementTree as ET
            with zipfile.ZipFile(path) as zf:
                slides = sorted(n for n in zf.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n))
                chunks = []
                for sl in slides:
                    root = ET.fromstring(zf.read(sl))
                    texts = [t.text for t in root.iter() if t.tag.endswith("}t") and t.text]
                    if texts:
                        chunks.append(" ".join(texts))
                return "\n".join(chunks).strip()[:max_chars]
        if ext == ".xlsx":
            import xml.etree.ElementTree as ET
            with zipfile.ZipFile(path) as zf:
                shared = []
                if "xl/sharedStrings.xml" in zf.namelist():
                    sroot = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                    for si in sroot.iter():
                        if si.tag.endswith("}si"):
                            shared.append("".join(t.text or "" for t in si.iter() if t.tag.endswith("}t")))
                sheets = sorted(n for n in zf.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n))
                rows_out = []
                for sh in sheets[:5]:
                    root = ET.fromstring(zf.read(sh))
                    for row in root.iter():
                        if row.tag.endswith("}row"):
                            vals = []
                            for c in row:
                                if not c.tag.endswith("}c"):
                                    continue
                                t_attr = c.attrib.get("t", "")
                                v_el = next((ch for ch in c if ch.tag.endswith("}v")), None)
                                if v_el is not None and v_el.text:
                                    if t_attr == "s" and v_el.text.isdigit() and int(v_el.text) < len(shared):
                                        vals.append(shared[int(v_el.text)])
                                    else:
                                        vals.append(v_el.text)
                            if vals:
                                rows_out.append(" | ".join(vals))
                return "\n".join(rows_out).strip()[:max_chars]
    except Exception:
        return ""
    return ""


_QUEUE_WAKE_EVENT = threading.Event()
_PENDING_SYNC_LOCK = threading.Lock()
_PENDING_SYNC_DRAFTS: list[str] = []
_QUEUE_WATCHER_STARTED = False


@contextlib.contextmanager
def _try_queue_runner_lock(lock_path: Path):
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o600)
    acquired = False
    try:
        if os.name == "nt":
            import msvcrt
            if os.fstat(fd).st_size == 0:
                os.write(fd, b"0")
            os.lseek(fd, 0, os.SEEK_SET)
            try:
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                acquired = True
            except OSError:
                acquired = False
        else:
            import fcntl
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                acquired = True
            except OSError:
                acquired = False
        yield acquired
    finally:
        if acquired:
            try:
                if os.name == "nt":
                    import msvcrt
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fd, fcntl.LOCK_UN)
            except OSError:
                pass
        os.close(fd)


def _wake_intake_queue(draft_id: str = "", *, need_sync: bool = False) -> None:
    if need_sync and draft_id:
        with _PENDING_SYNC_LOCK:
            if draft_id not in _PENDING_SYNC_DRAFTS:
                _PENDING_SYNC_DRAFTS.append(draft_id)
    _QUEUE_WAKE_EVENT.set()


LOCAL_ASR_SCRIPT = Path(__file__).resolve().parent / "local_asr.py"


def _is_local_media_only_draft(draft_id: str) -> bool:
    draft_path = DRAFTS_DIR / f"{draft_id}.json"
    if not draft_path.is_file():
        return False
    try:
        draft = json.loads(draft_path.read_text(encoding="utf-8"))
    except Exception:
        return False
    if draft.get("urls") or draft.get("canonical_urls"):
        return False
    atts = draft.get("attachments") or []
    return any(a.get("kind") in ("video", "audio") and a.get("staging_path") for a in atts)


def _clean_asr_env() -> dict[str, str]:
    return {
        k: v for k, v in os.environ.items()
        if k.lower() not in ("http_proxy", "https_proxy", "all_proxy")
    }


def _trigger_local_asr_async(draft_id: str) -> bool:
    if not LOCAL_ASR_SCRIPT.is_file():
        return False
    try:
        subprocess.Popen(
            [sys.executable, str(LOCAL_ASR_SCRIPT), draft_id],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=(os.name != "nt"),
            env=_clean_asr_env(),
        )
        _SEARCH_INDEX_CACHE["ts"] = 0.0
        return True
    except Exception:
        return False


def _drain_intake_queue_once() -> int:
    if not WORKER_SCRIPT.is_file():
        return 0
    lock_path = JOBS_DIR.parent / ".queue-runner.lock"
    with _try_queue_runner_lock(lock_path) as acquired:
        if not acquired:
            return 0
        provider = (
            os.environ.get("MISO_ASR_PROVIDER")
            or os.environ.get("COW_MEDIA_ASR_PROVIDER")
            or "local_sherpa"
        ).strip() or "local_sherpa"
        processed = 0
        with _PENDING_SYNC_LOCK:
            sync_ids = list(_PENDING_SYNC_DRAFTS)
            _PENDING_SYNC_DRAFTS.clear()
        for did in sync_ids:
            try:
                if _is_local_media_only_draft(did) and LOCAL_ASR_SCRIPT.is_file():
                    subprocess.run([sys.executable, str(LOCAL_ASR_SCRIPT), did], capture_output=True, text=True, timeout=600, check=False, env=_clean_asr_env())
                    _SEARCH_INDEX_CACHE["ts"] = 0.0
                    processed += 1
                    continue
                subprocess.run([sys.executable, str(WORKER_SCRIPT), "sync-draft", did], capture_output=True, text=True, timeout=60, check=False)
                subprocess.run([sys.executable, str(WORKER_SCRIPT), "process", "--provider", provider, did], capture_output=True, text=True, timeout=600, check=False)
                _SEARCH_INDEX_CACHE["ts"] = 0.0
                processed += 1
            except Exception:
                pass
        if JOBS_DIR.is_dir():
            queued_ids: list[tuple[str, str]] = []
            for jp in JOBS_DIR.glob("*.json"):
                if jp.name.startswith("."):
                    continue
                try:
                    jdata = json.loads(jp.read_text(encoding="utf-8"))
                except Exception:
                    continue
                if jdata.get("state") == "queued":
                    sid = str(jdata.get("source_id") or jp.stem).strip()
                    if sid and ID_RE.match(sid):
                        queued_ids.append((str(jdata.get("created_at") or jp.name), sid))
            queued_ids.sort()
            for _, sid in queued_ids:
                try:
                    if _is_local_media_only_draft(sid) and LOCAL_ASR_SCRIPT.is_file():
                        subprocess.run([sys.executable, str(LOCAL_ASR_SCRIPT), sid], capture_output=True, text=True, timeout=600, check=False, env=_clean_asr_env())
                        _SEARCH_INDEX_CACHE["ts"] = 0.0
                        processed += 1
                        continue
                    subprocess.run([sys.executable, str(WORKER_SCRIPT), "process", "--provider", provider, sid], capture_output=True, text=True, timeout=600, check=False)
                    _SEARCH_INDEX_CACHE["ts"] = 0.0
                    processed += 1
                except Exception:
                    pass
        return processed


def _dir_signature(path: Path) -> tuple[int, int]:
    try:
        st = path.stat()
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return (0, 0)


def _start_intake_queue_watcher() -> threading.Thread | None:
    global _QUEUE_WATCHER_STARTED
    if os.environ.get("MISO_DISABLE_QUEUE_WATCHER", "").strip() in ("1", "true", "yes"):
        return None
    if _QUEUE_WATCHER_STARTED:
        return None
    _QUEUE_WATCHER_STARTED = True
    try:
        interval_ms = max(200, int(os.environ.get("MISO_QUEUE_WATCH_INTERVAL_MS", "800")))
    except ValueError:
        interval_ms = 800
    interval_sec = interval_ms / 1000.0

    def _loop() -> None:
        last_sig = (-1, -1, -1, -1)
        ticks_since_sweep = 0
        while True:
            woken = _QUEUE_WAKE_EVENT.wait(timeout=interval_sec)
            if woken:
                _QUEUE_WAKE_EVENT.clear()
            cur_sig = (*_dir_signature(JOBS_DIR), *_dir_signature(DRAFTS_DIR))
            ticks_since_sweep += 1
            if woken or cur_sig != last_sig or ticks_since_sweep >= 15:
                last_sig = cur_sig
                ticks_since_sweep = 0
                try:
                    while _drain_intake_queue_once() > 0:
                        last_sig = (*_dir_signature(JOBS_DIR), *_dir_signature(DRAFTS_DIR))
                except Exception:
                    pass

    t = threading.Thread(target=_loop, daemon=True, name="miso-intake-queue-watcher")
    t.start()
    return t


def _trigger_media_worker_async(draft_id: str) -> None:
    if _is_local_media_only_draft(draft_id) and _trigger_local_asr_async(draft_id):
        return
    _wake_intake_queue(draft_id, need_sync=True)


def _postprocess_web_draft(draft_id: str, has_custom_title: bool) -> str | None:
    draft_path = DRAFTS_DIR / f"{draft_id}.json"
    if not draft_path.is_file():
        return None
    draft = json.loads(draft_path.read_text(encoding="utf-8"))
    atts = draft.get("attachments") or []
    if not atts:
        if (draft.get("worker") or {}).get("queued") or (JOBS_DIR / f"{draft_id}.json").is_file():
            _wake_intake_queue(draft_id, need_sync=False)
        return draft.get("title")
    kinds = set()
    extracted_parts = []
    need_asr = False
    for att in atts:
        name = str(att.get("name") or "")
        k = _detect_upload_kind(name)
        att["kind"] = k
        kinds.add(k)
        if k in ("video", "audio"):
            need_asr = True
        elif k == "file":
            sp = Path(str(att.get("staging_path") or ""))
            txt = _extract_document_text(sp)
            if txt:
                att["extracted_text"] = txt
                extracted_parts.append(txt)
    for si in draft.get("source_items") or []:
        si_atts = si.get("attachments") or []
        if si_atts:
            si_kinds = set()
            for a in si_atts:
                ak = _detect_upload_kind(str(a.get("name") or ""))
                a["kind"] = ak
                si_kinds.add(ak)
            if len(si_kinds) == 1:
                si["kind"] = next(iter(si_kinds))
    if len(kinds) == 1:
        draft["kind"] = next(iter(kinds))
    elif kinds:
        draft["kind"] = "mixed"
    if extracted_parts:
        draft["extracted_text"] = "\n\n".join(extracted_parts)[:40000]
        if not draft.get("display_preview"):
            draft["display_preview"] = extracted_parts[0][:240]
    if not has_custom_title and not draft.get("title"):
        first_name = str(atts[0].get("name") or "").strip()
        stem = Path(first_name).stem.strip()
        if stem:
            draft["title"] = stem[:160]
    draft_path.write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")
    _SEARCH_INDEX_CACHE["ts"] = 0.0
    if need_asr:
        _trigger_media_worker_async(draft_id)
    return draft.get("title")



_LAST_OCR_ERROR: dict | None = None


def build_system_health() -> dict:
    """Aggregate 5-stage pipeline health for Miso observability modal."""
    checks = []
    from datetime import timezone
    now_ts = time.time()

    # 1. Douyin Collector & Browser (master switch + cross-platform CDP & status check)
    bridge_status = "ok"
    bridge_detail = "运行中"
    bridge_code = None
    bridge_disabled = False
    if not ENABLE_DOUYIN:
        bridge_disabled = True
        bridge_detail = "未启用（独立多模态收纳模式；需要时在 .env 设置 MISO_ENABLE_DOUYIN=1 开启）"
    else:
        dy_mode = (os.environ.get("MISO_DOUYIN_MODE") or "interval").strip().lower()
        mode_label = "间歇唤醒 (Route B)" if dy_mode == "interval" else "实时常驻 (Route A)"
        if douyin_login_cdp:
            try:
                dy_st = douyin_login_cdp.get_status()
                last_chk = dy_st.get("last_receive_check_at") or ""
                if dy_mode == "interval" and not dy_st.get("cdp_reachable"):
                    # In Route B interval mode, Chromium is intentionally closed between scans (0 MB idle).
                    if dy_st.get("receiver_state") == "active":
                        bridge_detail = f"{mode_label} · 空闲休眠（0 MB 占用）" + (f" · 上次检查 {last_chk}" if last_chk else "")
                    elif dy_st.get("receiver_state") in ("needs_login", "needs_qr", "needs_verify"):
                        bridge_status = "error"
                        bridge_code = "E-DY-LOGIN"
                        bridge_detail = f"{mode_label} · 抖音接收号未登录或需验证，请运行登录或打开接收台"
                    else:
                        bridge_status = "warn"
                        bridge_code = "E-DY-IDLE"
                        bridge_detail = f"{mode_label} · 尚未完成首次同步（请运行 python -m douyin login / run）"
                elif (
                    not dy_st.get("cdp_reachable")
                    or dy_st.get("state") == "cdp_unreachable"
                    or not dy_st.get("ok", True)
                ):
                    bridge_status = "error"
                    bridge_code = "E-DY-BROWSER"
                    err_msg = str(dy_st.get("error") or "").strip()
                    bridge_detail = (
                        f"{mode_label} · 后台浏览器未响应（{err_msg[:80]}）"
                        if err_msg
                        else f"{mode_label} · 后台浏览器未响应（CDP 不可达），请启动 python -m douyin run"
                    )
                elif not dy_st.get("logged_in"):
                    bridge_status = "error"
                    bridge_code = "E-DY-LOGIN"
                    bridge_detail = f"{mode_label} · 抖音接收号未登录或已退出，点击右侧进入接收台扫码登录"
                else:
                    bridge_detail = f"{mode_label} · 已登录运行中" + (f" · 上次检查 {last_chk}" if last_chk else "")
            except Exception as exc:
                bridge_status = "warn"
                bridge_code = "E-DY-CHECK"
                bridge_detail = f"状态探测异常：{str(exc)[:80]}"
        else:
            bridge_status = "warn"
            bridge_code = "E-DY-MODULE"
            bridge_detail = "douyin_login_cdp 模块未加载"
    checks.append({
        "id": "bridge",
        "name": "抖音采集与接收链路",
        "status": bridge_status,
        "code": bridge_code,
        "disabled": bridge_disabled,
        "summary": bridge_detail,
    })

    # 2. Pluggable ASR Transcription & Jobs Queue
    asr_provider = (os.environ.get("MISO_ASR_PROVIDER") or "local_sherpa").strip().lower()
    asr_ready = True
    asr_ready_msg = ""
    try:
        from providers.asr import check_asr_provider
        prov = check_asr_provider(asr_provider)
        asr_ready = bool(prov.get("ok"))
        asr_ready_msg = str(prov.get("summary") or "")
    except Exception:
        if asr_provider == "dashscope":
            asr_ready = bool(os.environ.get("DASHSCOPE_API_KEY", "").strip())
            asr_ready_msg = "DashScope fun-asr-flash" if asr_ready else "未配置 DASHSCOPE_API_KEY"
        elif asr_provider == "openai_compatible":
            asr_ready = bool(os.environ.get("MISO_ASR_BASE_URL", "").strip())
            asr_ready_msg = f"OpenAI 兼容接口 ({os.environ.get('MISO_ASR_MODEL', 'whisper-1')})" if asr_ready else "未配置 MISO_ASR_BASE_URL"
        elif asr_provider == "none":
            asr_ready = True
            asr_ready_msg = "已关闭自动转写（MISO_ASR_PROVIDER=none）"
        else:
            asr_ready_msg = f"本地 0-Key ({asr_provider})"

    failed_jobs = []
    processing_count = 0
    stuck_jobs = []
    if JOBS_DIR.is_dir():
        for jf in sorted(JOBS_DIR.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True)[:120]:
            try:
                jd = json.loads(jf.read_text(encoding="utf-8"))
            except Exception:
                continue
            st = jd.get("state")
            if st == "processing":
                processing_count += 1
                if now_ts - jf.stat().st_mtime > 900:
                    stuck_jobs.append({"id": jd.get("draft_id") or jf.stem, "code": "E-ASR-STUCK", "message": "转写超过 15 分钟无响应"})
            elif st == "failed":
                err = jd.get("error") or {}
                msg = err.get("user_message") or err.get("message") or "转写失败"
                failed_jobs.append({"id": jd.get("draft_id") or jf.stem, "code": "E-ASR-FAILED", "message": str(msg)[:120]})

    if not asr_ready:
        asr_status, asr_code, asr_sum = "warn", "E-ASR-CONFIG", asr_ready_msg or f"ASR 提供方 {asr_provider} 未就绪"
    elif failed_jobs or stuck_jobs:
        asr_status = "warn"
        asr_code = "E-ASR-FAILED" if failed_jobs else "E-ASR-STUCK"
        asr_sum = f"{asr_ready_msg} · {len(failed_jobs)} 条转写失败" + (f" · {len(stuck_jobs)} 条疑似卡住" if stuck_jobs else "")
    else:
        asr_status, asr_code = "ok", None
        suffix = f"（当前 {processing_count} 条转写中）" if processing_count else " · 无失败任务"
        asr_sum = f"{asr_ready_msg}{suffix}"
    checks.append({
        "id": "asr",
        "name": "语音转写（ASR）",
        "status": asr_status,
        "code": asr_code,
        "summary": asr_sum,
        "failed_items": (failed_jobs + stuck_jobs)[:10],
    })

    # 3. Pluggable OCR Capability
    ocr_provider = (os.environ.get("MISO_OCR_PROVIDER") or "local_rapidocr").strip().lower()
    ocr_ready_msg = ocr_provider
    ocr_ready = True
    try:
        from providers.ocr import check_ocr_provider
        oprov = check_ocr_provider(ocr_provider)
        ocr_ready = bool(oprov.get("ok"))
        ocr_ready_msg = str(oprov.get("summary") or ocr_provider)
    except Exception:
        ocr_ready_msg = f"OCR 提供方：{ocr_provider}"
    if _LAST_OCR_ERROR:
        ocr_status, ocr_code, ocr_sum = "warn", "E-OCR-FAILED", f"{ocr_ready_msg} · 最近失败：{_LAST_OCR_ERROR.get('message', '')[:100]}"
    elif not ocr_ready:
        ocr_status, ocr_code, ocr_sum = "warn", "E-OCR-CONFIG", ocr_ready_msg
    else:
        ocr_status, ocr_code, ocr_sum = "ok", None, f"{ocr_ready_msg} · 无近期报错"
    checks.append({
        "id": "ocr",
        "name": "画面与图片 OCR",
        "status": ocr_status,
        "code": ocr_code,
        "summary": ocr_sum,
    })

    # 4. Local Disk & Read/Write Probe
    disk_status, disk_code, disk_sum = "ok", None, ""
    try:
        DATA_ROOT.mkdir(parents=True, exist_ok=True)
        DRAFTS_DIR.mkdir(parents=True, exist_ok=True)
        PRESERVE_ROOT.mkdir(parents=True, exist_ok=True)
        usage = shutil.disk_usage(DATA_ROOT)
        free_gb = round(usage.free / (1024 ** 3), 2)
        probe = DRAFTS_DIR / ".health_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        if free_gb < 1.0:
            disk_status, disk_code, disk_sum = "error", "E-DISK-FULL", f"磁盘空间严重不足（仅剩 {free_gb} GB）"
        elif free_gb < 5.0:
            disk_status, disk_code, disk_sum = "warn", "E-DISK-LOW", f"磁盘剩余空间偏低（剩余 {free_gb} GB）"
        else:
            disk_sum = f"读写正常 · 数据盘剩余 {free_gb} GB"
    except Exception as exc:
        disk_status, disk_code, disk_sum = "error", "E-DISK-IO", f"本地目录读写异常：{exc}"
    checks.append({
        "id": "storage",
        "name": "本地存储与磁盘",
        "status": disk_status,
        "code": disk_code,
        "summary": disk_sum,
    })

    # 5. Miso Core Service
    draft_count = len(list(DRAFTS_DIR.glob("*.json"))) if DRAFTS_DIR.is_dir() else 0
    auth_badge = "已开启访问口令保护" if AUTH_TOKEN else "本地免登录模式"
    checks.append({
        "id": "service",
        "name": f"Miso 核心服务 v{MISO_VERSION}",
        "status": "ok",
        "code": None,
        "summary": f"运行正常 · 已收纳 {draft_count} 条记录 · {auth_badge}",
    })

    errors = sum(1 for c in checks if c["status"] == "error")
    warns = sum(1 for c in checks if c["status"] == "warn")
    overall = "error" if errors else ("warn" if warns else "ok")
    return {
        "ok": True,
        "version": MISO_VERSION,
        "douyin_enabled": ENABLE_DOUYIN,
        "auth_required": bool(AUTH_TOKEN),
        "overall": overall,
        "issue_count": errors + warns,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
    }


def _extract_leading_md_title(text: str) -> tuple[str, str]:
    """If web intake text starts with a `# Heading` line followed by body lines, promote it to title."""
    raw = str(text or "")
    lines = raw.splitlines()
    first_idx = None
    for idx, line in enumerate(lines):
        if line.strip():
            first_idx = idx
            break
    if first_idx is None:
        return "", raw
    m = re.match(r"^\s*#\s+(.+?)\s*$", lines[first_idx])
    if not m:
        return "", raw
    heading = re.sub(r"\s+#+\s*$", "", m.group(1)).strip()
    heading = " ".join(heading.split())[:160]
    if not heading:
        return "", raw
    rest = "\n".join(lines[first_idx + 1:]).lstrip("\r\n")
    if rest.strip():
        return heading, rest
    return heading, raw


def _plain_preview(text: str, limit: int = 240) -> str:
    cleaned = re.sub(r"^\s*#{1,6}\s+", "", str(text or ""), flags=re.MULTILINE)
    cleaned = re.sub(r"\[\[([^\]|]+)\|([^\]]+)\]\]", r"\2", cleaned)
    cleaned = re.sub(r"\[\[([^\]]+)\]\]", lambda m: m.group(1).split("/")[-1], cleaned)
    cleaned = re.sub(r"[*_`~]+", "", cleaned)
    return " ".join(cleaned.split())[:limit]


def create_web_intake(text: str, title: str, note: str, uploads: list[dict]) -> dict:
    """Create one intake draft without sharing CowAgent's active chat session."""
    text = str(text or "")
    title = " ".join(str(title or "").split())[:160]
    note = str(note or "").strip()
    if not title and text.strip():
        derived_title, body_text = _extract_leading_md_title(text)
        if derived_title:
            title = derived_title
            text = body_text
    if len(text.encode("utf-8")) > 1_000_000:
        raise RuntimeError("粘贴文字过长，请拆成多条资料")
    if len(note.encode("utf-8")) > 1_000_000:
        raise RuntimeError("本人备注过长，请拆分后添加")
    if not text.strip() and not uploads:
        raise RuntimeError("请先粘贴文字、链接或选择附件")

    STAGING_ROOT.mkdir(parents=True, exist_ok=True)
    os.chmod(STAGING_ROOT, 0o700)
    work_dir = Path(tempfile.mkdtemp(prefix="web-intake-", dir=STAGING_ROOT))
    os.chmod(work_dir, 0o700)
    text_path = stage_web_text(work_dir, "source.txt", text)
    staged_uploads: list[Path] = []
    draft_id = None
    duplicate = False
    created_ok = False
    try:
        for position, upload in enumerate(uploads, 1):
            name = safe_upload_name(upload.get("name"), position)
            target = work_dir / name
            if target.exists():
                target = work_dir / f"{position:03d}-{name}"
            with target.open("xb") as handle:
                shutil.copyfileobj(upload["file"], handle, length=1024 * 1024)
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(target, 0o600)
            size = target.stat().st_size
            if size <= 0:
                raise RuntimeError(f"附件为空：{name}")
            if size > MAX_WEB_INTAKE_FILE_BYTES:
                raise RuntimeError(f"附件超过 64 MB：{name}")
            staged_uploads.append(target)

        args = ["draft", "--input-file", str(text_path), "--source", "web-review", "--destination", "inbox"]
        if staged_uploads:
            args += ["--attachment-file", str(staged_uploads[0])]
        result = run_intake(*args)
        draft_id = str(result.get("id") or "")
        duplicate = bool(result.get("duplicate"))
        if not draft_id:
            raise RuntimeError("收纳脚本没有返回草稿 ID")
        if duplicate:
            return {**result, "web_created": False}

        for attachment in staged_uploads[1:]:
            run_intake("source-add", draft_id, "--attachment-file", str(attachment))
        if title:
            title_path = stage_web_text(work_dir, "title.txt", title)
            run_intake("rename", draft_id, "--title-file", str(title_path))
        if note:
            note_path = stage_web_text(work_dir, "note.txt", note)
            run_intake("note", draft_id, "--input-file", str(note_path))
        post_title = _postprocess_web_draft(draft_id, bool(title))
        created_ok = True
        return {
            **result,
            "id": draft_id,
            "title": title or post_title or result.get("title"),
            "attachment_count": len(staged_uploads),
            "note_count": 1 if note else 0,
            "web_created": True,
        }
    except Exception:
        if draft_id and not duplicate:
            try:
                run_intake("cancel", draft_id)
            except Exception:
                pass
        raise
    finally:
        # The first attachment of a newly created draft is the authority's
        # staging file and must remain available. All other temporary files
        # are either consumed by intake.py or safe to remove here.
        keep = staged_uploads[0] if created_ok and staged_uploads else None
        for child in list(work_dir.iterdir()):
            if keep is not None and child == keep:
                continue
            child.unlink(missing_ok=True)
        try:
            work_dir.rmdir()
        except OSError:
            pass


def parse_multipart_form(content_type: str, body: bytes) -> tuple[dict[str, str], list[dict]]:
    """Parse one bounded browser FormData request using maintained stdlib APIs."""
    header = f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode("utf-8")
    message = BytesParser(policy=email_policy).parsebytes(header + body)
    if not message.is_multipart():
        raise RuntimeError("收纳请求格式错误")
    values: dict[str, str] = {}
    uploads: list[dict] = []
    for part in message.iter_parts():
        if part.get_content_disposition() != "form-data":
            continue
        name = part.get_param("name", header="content-disposition")
        if not name:
            continue
        payload = part.get_payload(decode=True) or b""
        filename = part.get_filename()
        if filename is not None:
            if len(payload) > MAX_WEB_INTAKE_FILE_BYTES:
                raise RuntimeError(f"附件超过 64 MB：{filename}")
            uploads.append({"name": filename, "file": BytesIO(payload)})
            continue
        charset = part.get_content_charset() or "utf-8"
        try:
            values[name] = payload.decode(charset)
        except (LookupError, UnicodeDecodeError):
            values[name] = payload.decode("utf-8", errors="replace")
    return values, uploads


def format_seconds(value: float) -> str:
    total = max(0, int(value))
    return f"{total // 60:02d}:{total % 60:02d}"


def run_intake(*args: str) -> dict:
    if not INTAKE_SCRIPT.is_file():
        raise RuntimeError("收纳脚本不存在")
    result = subprocess.run(
        [sys.executable, str(INTAKE_SCRIPT), *args], text=True, capture_output=True,
        timeout=180, check=False,
    )
    output = (result.stdout or result.stderr).strip()
    try:
        payload = json.loads(output)
    except json.JSONDecodeError as exc:
        raise RuntimeError("收纳脚本返回了无法识别的结果") from exc
    if result.returncode != 0 or not payload.get("ok"):
        message = payload.get("user_message") or payload.get("error") or "操作失败"
        raise RuntimeError(str(message))
    return payload


def run_worker(*args: str, timeout: int = 300) -> dict:
    if not WORKER_SCRIPT.is_file():
        raise RuntimeError("媒体处理脚本不存在")
    result = subprocess.run(
        [sys.executable, str(WORKER_SCRIPT), *args], text=True, capture_output=True,
        timeout=timeout, check=False,
    )
    output = (result.stdout or result.stderr).strip()
    try:
        payload = parse_last_json_object(output)
    except json.JSONDecodeError as exc:
        raise RuntimeError("媒体处理脚本返回了无法识别的结果") from exc
    if result.returncode != 0 or not payload.get("ok"):
        error = payload.get("error") or {}
        message = error.get("user_message") if isinstance(error, dict) else error
        raise RuntimeError(str(message or "媒体处理失败"))
    return payload


def ocr_crop_image(item_id: str, image_data_url: str, asset_id: str = "", video_time=None) -> dict:
    """Run pluggable OCR (local_rapidocr / local_paddleocr / openai_vision) on a cropped PNG data URL."""
    global _LAST_OCR_ERROR
    import base64
    if not item_id or not re.fullmatch(r"[A-Za-z0-9._-]{4,160}", item_id):
        raise RuntimeError("无效记录 ID")
    raw = str(image_data_url or "")
    if "," in raw:
        raw = raw.split(",", 1)[1]
    img_bytes = base64.b64decode(raw)
    if not img_bytes or len(img_bytes) > 12_000_000:
        raise RuntimeError("截图体积异常")
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
        tf.write(img_bytes)
        tmp_path = Path(tf.name)
    try:
        res = None
        try:
            from providers.ocr import run_ocr
            res = run_ocr(tmp_path)
        except ImportError:
            worker_dir = str(WORKER_SCRIPT.parent)
            if worker_dir not in sys.path:
                sys.path.insert(0, worker_dir)
            import worker
            res = worker.local_ocr(tmp_path)
    finally:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
    text = str((res or {}).get("text") or "").strip()
    err = (res or {}).get("error")
    if err:
        _LAST_OCR_ERROR = {"message": str(err), "at": now_iso()}
    else:
        _LAST_OCR_ERROR = None
    if text:
        job_path = JOBS_DIR / f"{item_id}.json"
        job = read_json(job_path, None)
        if not isinstance(job, dict):
            job = {"source_id": item_id, "draft_id": item_id, "state": "ready_for_confirmation", "ocr": []}
        ocr_list = list(job.get("ocr") or [])
        norm_new = " ".join(text.split())
        ocr_list = [
            e for e in ocr_list
            if not (
                (e.get("asset_id") or "") == (asset_id or "crop")
                and " ".join(str(e.get("text") or "").split()) == norm_new
            )
        ]
        ocr_list.insert(0, {
            "asset_id": asset_id or "crop",
            "source": "crop_ocr",
            "video_time": video_time,
            "text": text,
            "recognized_at": now_iso(),
            "error": None,
        })
        job["ocr"] = ocr_list
        atomic_json(job_path, job)
        _SEARCH_INDEX_CACHE["ts"] = 0.0
    return {"ok": True, "text": text, "video_time": video_time, "error": err}


def ocr_delete_entry(item_id: str, asset_id: str = "", text: str = "") -> dict:
    """Remove a specific cropped OCR snippet from jobs/<id>.json."""
    if not item_id or not re.fullmatch(r"[A-Za-z0-9_-]{4,80}", item_id):
        raise RuntimeError("无效记录 ID")
    job_path = JOBS_DIR / f"{item_id}.json"
    job = read_json(job_path, None)
    if not isinstance(job, dict):
        return {"ok": True, "removed": 0}
    norm_target = " ".join(str(text or "").split())
    old_list = list(job.get("ocr") or [])
    new_list = []
    removed = 0
    for e in old_list:
        same_asset = not asset_id or (e.get("asset_id") or "") == asset_id
        same_text = " ".join(str(e.get("text") or "").split()) == norm_target
        if not removed and e.get("source") == "crop_ocr" and same_asset and same_text:
            removed += 1
            continue
        new_list.append(e)
    if removed:
        job["ocr"] = new_list
        job_path.write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8")
        _SEARCH_INDEX_CACHE["ts"] = 0.0
    return {"ok": True, "removed": removed}


def media_path(item_id: str, media_type: str, index: int | None = None, *, _skip_load: bool = False,
               draft: dict | None = None, job: dict | None = None) -> Path | None:
    if not _skip_load and not load_item(item_id):
        return None
    draft = draft if isinstance(draft, dict) else (read_json(DRAFTS_DIR / f"{item_id}.json", {}) or {})
    job = job if isinstance(job, dict) else (read_json(JOBS_DIR / f"{item_id}.json", {}) or {})
    media = job.get("media") or {}
    candidate = None
    if media_type == "video":
        values = media.get("videos") or ([media.get("video")] if media.get("video") else [])
        position = index if index is not None else 0
        candidate = values[position].get("path") if 0 <= position < len(values) else None
    elif media_type == "audio":
        values = media.get("audios") or ([media.get("audio")] if media.get("audio") else [])
        position = index if index is not None else 0
        candidate = values[position].get("path") if 0 <= position < len(values) else None
    elif media_type == "image" and index is not None:
        values = media.get("images") or []
        candidate = values[index].get("path") if 0 <= index < len(values) else None
    elif media_type == "live-image" and index is not None:
        values = media.get("images") or []
        candidate = values[index].get("live_video_path") if 0 <= index < len(values) else None
    elif media_type == "frame" and index is not None:
        values = job.get("frames") or []
        candidate = values[index].get("path") if 0 <= index < len(values) else None
    elif media_type == "attachment" and index is not None:
        values = draft.get("attachments") or []
        candidate = values[index].get("staging_path") if 0 <= index < len(values) else None
    if not candidate:
        return None
    try:
        resolved = _remap_legacy_path(candidate).resolve(strict=True)
        allowed = [
            root.resolve(strict=True)
            for root in (WORKER_CACHE_ROOT, STAGING_ROOT, SESSIONS_ROOT, PRESERVE_ROOT)
            if root.exists()
        ]
        if not any(resolved.is_relative_to(root) for root in allowed):
            return None
        return resolved if resolved.is_file() else None
    except (OSError, RuntimeError):
        return None


class Handler(BaseHTTPRequestHandler):
    server_version = f"Miso/{MISO_VERSION}"

    def log_message(self, fmt, *args):
        print(f"{self.address_string()} - {fmt % args}")

    def send_json(self, value, status=HTTPStatus.OK, extra_headers: dict[str, str] | None = None):
        body = json.dumps(value, ensure_ascii=False).encode("utf-8")
        use_gzip = len(body) > 1024 and "gzip" in (self.headers.get("Accept-Encoding") or "").lower()
        if use_gzip:
            body = gzip.compress(body, compresslevel=5)
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        if use_gzip:
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Vary", "Accept-Encoding")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra_headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def send_error_json(self, message: str, status=HTTPStatus.BAD_REQUEST):
        self.send_json({"ok": False, "error": message}, status)

    def _enforce_auth(self, path: str, *, is_api: bool) -> bool:
        if not AUTH_TOKEN:
            return True
        if _is_request_authorized(self.headers):
            return True
        if is_api:
            self.send_error_json("未授权访问，请先登录或携带 Authorization: Bearer <MISO_AUTH_TOKEN>", HTTPStatus.UNAUTHORIZED)
        else:
            self.send_response(HTTPStatus.FOUND)
            self.send_header("Location", "/login")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
        return False

    def do_GET(self):
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        if path == "/api/health":
            return self.send_json({
                "ok": True,
                "service": "miso",
                "version": MISO_VERSION,
                "douyin_enabled": ENABLE_DOUYIN,
                "auth_required": bool(AUTH_TOKEN),
                "time": now_iso(),
            })
        if path == "/api/auth/status":
            return self.send_json({
                "ok": True,
                "auth_required": bool(AUTH_TOKEN),
                "authenticated": _is_request_authorized(self.headers),
            })
        if path == "/login":
            if not AUTH_TOKEN or _is_request_authorized(self.headers):
                self.send_response(HTTPStatus.FOUND)
                self.send_header("Location", "/")
                self.end_headers()
                return
            body = _render_login_html()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        if not self._enforce_auth(path, is_api=path.startswith("/api/")):
            return
        if path == "/api/system-health":
            return self.send_json(build_system_health())
        if path.startswith("/api/douyin-login/"):
            if DISABLE_DOUYIN_CONSOLE:
                return self.send_error_json("抖音接收台未启用（请在 .env 设置 MISO_ENABLE_DOUYIN=1）", HTTPStatus.FORBIDDEN)
        if path == "/api/douyin-login/status":
            if not douyin_login_cdp:
                return self.send_error_json("抖音登录模块未加载", HTTPStatus.SERVICE_UNAVAILABLE)
            return self.send_json(douyin_login_cdp.get_status())
        if path == "/api/douyin-login/qr":
            if not douyin_login_cdp:
                return self.send_error_json("抖音登录模块未加载", HTTPStatus.SERVICE_UNAVAILABLE)
            query = parse_qs(parsed.query, keep_blank_values=True)
            full = (query.get("full") or ["0"])[0] in ("1", "true", "yes")
            try:
                raw, mime, meta = douyin_login_cdp.capture_qr(full=full)
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", mime)
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Douyin-QR-Cropped", "1" if meta.get("cropped") else "0")
                self.end_headers()
                self.wfile.write(raw)
                return
            except Exception as exc:
                return self.send_error_json(f"截屏失败：{exc}", HTTPStatus.BAD_GATEWAY)
        if path == "/api/douyin-login/stream":
            if not douyin_login_cdp:
                return self.send_error_json("抖音登录模块未加载", HTTPStatus.SERVICE_UNAVAILABLE)
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache, no-store")
            self.send_header("Connection", "keep-alive")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()
            stop_ev = threading.Event()

            def _emit(payload):
                try:
                    chunk = f"data: {json.dumps(payload, ensure_ascii=False)}\n\n".encode("utf-8")
                    self.wfile.write(chunk)
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, OSError):
                    stop_ev.set()

            try:
                douyin_login_cdp.stream_screencast(_emit, stop_ev)
            except Exception as exc:
                _emit({"type": "error", "message": str(exc)[:180]})
            return
        if path == "/api/archived":
            archived = [x for x in load_all_items() if x.get("terminal") and x.get("draft_status") != "cancelled"]
            archived.sort(key=lambda x: (x.get("created_at") or "", x.get("id") or ""), reverse=True)
            return self.send_json({"ok": True, "items": archived})
        if path == "/api/items":
            items = load_all_items()
            counts = {}
            for item in items:
                counts[item["status"]] = counts.get(item["status"], 0) + 1
            return self.send_json({"ok": True, "items": items, "counts": counts, "total": len(items)})
        if path == "/api/search":
            query = parse_qs(parsed.query, keep_blank_values=True)
            q = (query.get("q") or [""])[0]
            try:
                limit = max(1, min(80, int((query.get("limit") or ["40"])[0])))
            except ValueError:
                limit = 40
            items = search_items(q, limit=limit)
            return self.send_json({"ok": True, "query": q, "items": items, "total": len(items)})
        if path == "/api/calendar":
            query = parse_qs(parsed.query, keep_blank_values=True)
            try:
                payload = calendar_events(
                    month=(query.get("month") or [None])[0],
                    day=(query.get("date") or [None])[0],
                    query=(query.get("q") or [""])[0],
                )
                return self.send_json({"ok": True, **payload})
            except RuntimeError as exc:
                return self.send_error_json(str(exc))
        match = re.fullmatch(r"/api/items/([^/]+)", path)
        if match:
            item = load_item(match.group(1))
            return self.send_json({"ok": True, "item": item}) if item else self.send_error_json("记录不存在", HTTPStatus.NOT_FOUND)
        match = re.fullmatch(r"/api/media/([^/]+)/(video|audio|image|live-image|frame|attachment)(?:/(\d+))?", path)
        if match:
            index = int(match.group(3)) if match.group(3) is not None else None
            file_path = media_path(match.group(1), match.group(2), index)
            return self.send_file(file_path) if file_path else self.send_error_json("媒体不存在", HTTPStatus.NOT_FOUND)
        match = re.fullmatch(r"/api/download/([^/]+)/([^/]+)", path)
        if match:
            item_id, asset_id = match.groups()
            item = load_item(item_id)
            file_path = asset_path(item_id, asset_id) if item else None
            asset = next((x for x in (item or {}).get("assets", []) if x.get("asset_id") == asset_id), None)
            return self.send_file(file_path, download_name=(asset or {}).get("name")) if file_path else self.send_error_json("原件不存在", HTTPStatus.NOT_FOUND)
        match = re.fullmatch(r"/api/items/([^/]+)/export.zip", path)
        if match:
            item = load_item(match.group(1))
            if not item:
                return self.send_error_json("记录不存在", HTTPStatus.NOT_FOUND)
            query = parse_qs(parsed.query, keep_blank_values=True)
            requested = [value for chunk in query.get("assets", []) for value in chunk.split(",") if value]
            try:
                assets = selected_assets(item, requested if "assets" in query else None)
                archive = create_export_zip(item, assets)
                mark_dispatched(item["id"], (query.get("destination") or ["待指定项目"])[0][:120], "zip")
                return self.send_file(archive, download_name=f"{item['id']}-交接包.zip", delete_after=True)
            except RuntimeError as exc:
                return self.send_error_json(str(exc), HTTPStatus.CONFLICT)
        return self.send_static(path)

    def do_DELETE(self):
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        if not self._enforce_auth(path, is_api=True):
            return
        match = re.fullmatch(r"/api/items/([^/]+)/ai-analysis(?:/([^/]+))?", path)
        if not match:
            return self.send_error_json("接口不存在", HTTPStatus.NOT_FOUND)
        item_id, aid_in_path = match.groups()
        if not load_item(item_id):
            return self.send_error_json("记录不存在", HTTPStatus.NOT_FOUND)
        query = parse_qs(parsed.query, keep_blank_values=True)
        analysis_id = aid_in_path or (query.get("id") or query.get("analysis_id") or [""])[0]
        if not analysis_id:
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if 0 < length <= 65536:
                    body = json.loads(self.rfile.read(length) or b"{}")
                    analysis_id = str(body.get("id") or body.get("analysis_id") or "")
            except Exception:
                pass
        try:
            return self.send_json(delete_ai_analysis(item_id, analysis_id))
        except RuntimeError as exc:
            return self.send_error_json(str(exc), HTTPStatus.BAD_REQUEST)

    def do_POST(self):
        path = unquote(urlparse(self.path).path)
        if path == "/api/auth/login":
            if not AUTH_TOKEN:
                return self.send_json({"ok": True, "authenticated": True})
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 8192:
                    return self.send_error_json("请求长度无效")
                body = json.loads(self.rfile.read(length) or b"{}")
            except (ValueError, json.JSONDecodeError):
                return self.send_error_json("请求格式错误")
            supplied = str(body.get("token") or "").strip()
            if not supplied or not hmac.compare_digest(supplied, AUTH_TOKEN):
                return self.send_error_json("访问口令不正确", HTTPStatus.UNAUTHORIZED)
            secure_attr = "; Secure" if PUBLIC_REVIEW_URL.startswith("https://") else ""
            cookie = f"miso_session={_auth_cookie_token()}; HttpOnly; SameSite=Lax; Path=/; Max-Age=2592000{secure_attr}"
            return self.send_json({"ok": True, "authenticated": True}, extra_headers={"Set-Cookie": cookie})
        if path == "/api/auth/logout":
            cookie = "miso_session=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0"
            return self.send_json({"ok": True, "authenticated": False}, extra_headers={"Set-Cookie": cookie})
        if not self._enforce_auth(path, is_api=True):
            return
        if path == "/api/intake":
            content_type = self.headers.get("Content-Type", "")
            has_client_hdr = (
                self.headers.get("X-Cow-Review") == "web-intake"
                or bool(self.headers.get("X-Miso-Client"))
                or bool(self.headers.get("Authorization"))
            )
            if not has_client_hdr:
                return self.send_error_json("缺少网页收纳校验", HTTPStatus.FORBIDDEN)
            if content_type.lower().startswith("application/json"):
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length <= 0 or length > 2_000_000:
                        return self.send_error_json("请求长度无效")
                    body = json.loads(self.rfile.read(length) or b"{}")
                    result = create_web_intake(
                        str(body.get("text") or ""),
                        str(body.get("title") or ""),
                        str(body.get("note") or ""),
                        [],
                    )
                    return self.send_json({"ok": True, "intake": result})
                except (ValueError, json.JSONDecodeError):
                    return self.send_error_json("JSON 格式错误")
                except (RuntimeError, subprocess.TimeoutExpired) as exc:
                    return self.send_error_json(str(exc), HTTPStatus.CONFLICT)
            if not content_type.lower().startswith("multipart/form-data"):
                return self.send_error_json("收纳请求格式错误")
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                return self.send_error_json("请求长度无效")
            if length <= 0 or length > MAX_WEB_INTAKE_BYTES:
                return self.send_error_json("一次收纳最多上传 96 MB", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            try:
                fields, uploads = parse_multipart_form(content_type, self.rfile.read(length))
                if len(uploads) > MAX_WEB_INTAKE_FILES:
                    return self.send_error_json("一次最多选择 20 个附件")
                result = create_web_intake(
                    fields.get("text", ""), fields.get("title", ""), fields.get("note", ""), uploads,
                )
                return self.send_json({"ok": True, "intake": result})
            except (RuntimeError, subprocess.TimeoutExpired) as exc:
                return self.send_error_json(str(exc), HTTPStatus.CONFLICT)
        if path == "/api/calendar/sync":
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length > 65536:
                    return self.send_error_json("请求过大", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
                body = json.loads(self.rfile.read(length) or b"{}")
                result = sync_daily_note(str(body.get("date") or ""))
                return self.send_json({"ok": True, "sync": result})
            except (ValueError, json.JSONDecodeError):
                return self.send_error_json("请求格式错误")
            except RuntimeError as exc:
                return self.send_error_json(str(exc), HTTPStatus.CONFLICT)
        if path.startswith("/api/douyin-login/"):
            if DISABLE_DOUYIN_CONSOLE:
                return self.send_error_json("当前沙盒实例已禁用抖音接收台", HTTPStatus.FORBIDDEN)
        if path == "/api/douyin-login/refresh-qr":
            if not douyin_login_cdp:
                return self.send_error_json("抖音登录模块未加载", HTTPStatus.SERVICE_UNAVAILABLE)
            try:
                return self.send_json(douyin_login_cdp.refresh_qr())
            except Exception as exc:
                return self.send_error_json(f"刷新失败：{exc}", HTTPStatus.BAD_GATEWAY)
        if path == "/api/douyin-login/logout":
            if not douyin_login_cdp:
                return self.send_error_json("抖音登录模块未加载", HTTPStatus.SERVICE_UNAVAILABLE)
            try:
                return self.send_json(douyin_login_cdp.logout())
            except Exception as exc:
                return self.send_error_json(f"退出登录失败：{exc}", HTTPStatus.BAD_GATEWAY)
        if path == "/api/douyin-login/input":
            if not douyin_login_cdp:
                return self.send_error_json("抖音登录模块未加载", HTTPStatus.SERVICE_UNAVAILABLE)
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 65536:
                    return self.send_error_json("请求长度无效")
                body = json.loads(self.rfile.read(length) or b"{}")
                events = body.get("events") if isinstance(body, dict) else None
                return self.send_json(douyin_login_cdp.dispatch_input(events or []))
            except (ValueError, json.JSONDecodeError):
                return self.send_error_json("请求格式错误")
            except Exception as exc:
                return self.send_error_json(f"输入转发失败：{exc}", HTTPStatus.BAD_GATEWAY)
        match = re.fullmatch(r"/api/items/([^/]+)/(copy|dispatch|outcome|rename|text|note|tags|frame|ocr|handoff|preserve|retry-asr|ocr-crop|ocr-delete|unarchive|ai-analysis|ai-analysis-delete)", path)
        if not match:
            return self.send_error_json("接口不存在", HTTPStatus.NOT_FOUND)
        item_id, action = match.groups()
        item = load_item(item_id)
        if not item:
            return self.send_error_json("记录不存在", HTTPStatus.NOT_FOUND)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            max_len = 12_000_000 if action == "ocr-crop" else (600_000 if action in ("text", "ai-analysis") else 65536)
            if length > max_len:
                return self.send_error_json("请求过大", HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            body = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, json.JSONDecodeError):
            return self.send_error_json("请求格式错误")
        try:
            if action == "ai-analysis":
                result = save_ai_analysis(
                    item_id,
                    str(body.get("content") or ""),
                    title=str(body.get("title") or ""),
                    source_agent=str(body.get("source_agent") or body.get("agent") or "AI Agent"),
                    model=str(body.get("model") or ""),
                    tags=body.get("tags") if isinstance(body.get("tags"), list) else None,
                    analysis_id=str(body.get("id") or body.get("analysis_id") or ""),
                )
                return self.send_json(result)
            if action == "ai-analysis-delete":
                result = delete_ai_analysis(item_id, str(body.get("id") or body.get("analysis_id") or ""))
                return self.send_json(result)
            if action == "ocr-delete":
                result = ocr_delete_entry(item_id, str(body.get("asset_id") or ""), str(body.get("text") or ""))
                return self.send_json(result)
            if action == "ocr-crop":
                result = ocr_crop_image(
                    item_id,
                    body.get("image_data_url") or "",
                    str(body.get("asset_id") or ""),
                    body.get("video_time"),
                )
                return self.send_json(result)
            if action == "retry-asr":
                _trigger_media_worker_async(item_id)
                return self.send_json({"ok": True, "queued": True, "item_id": item_id})
            if action == "unarchive":
                review = save_review(item_id, {"outcome": None, "outcome_at": None, "destination": ""}, event={
                    "type": "unarchived", "detail": "从已归档恢复至活动列表", "significant": True,
                })
                _SEARCH_INDEX_CACHE["ts"] = 0.0
                return self.send_json({"ok": True, "review": review})
            if action == "copy":
                return self.send_json({"ok": True, "copy_text": clipboard_payload(item)})
            if action == "dispatch":
                destination = " ".join(str(body.get("destination") or "待指定项目").split())[:120]
                review = mark_dispatched(item_id, destination, "clipboard")
                return self.send_json({"ok": True, "review": review, "copy_text": clipboard_payload(load_item(item_id))})
            if action == "rename":
                title = " ".join(str(body.get("title") or "").split())[:160]
                if not title:
                    return self.send_error_json("标题不能为空")
                intake_result = rename_pending_draft(item_id, title)
                persisted_title = (intake_result or {}).get("title") or title
                review = save_review(item_id, {"title": persisted_title}, event={
                    "type": "title_added", "detail": persisted_title, "significant": True,
                })
                return self.send_json({
                    "ok": True,
                    "review": review,
                    "intake": intake_result,
                })
            if action == "text":
                new_text = str(body.get("text") if body.get("text") is not None else "")
                source_id = str(body.get("source_id") or "").strip()
                if len(new_text.encode("utf-8")) > 500_000:
                    return self.send_error_json("正文过长，请拆分后保存")
                draft_path = (DRAFTS_DIR / f"{item_id}.json")
                if not draft_path.is_file():
                    return self.send_error_json("记录不存在", HTTPStatus.NOT_FOUND)
                draft = json.loads(draft_path.read_text(encoding="utf-8"))
                raw_items = draft.get("source_items")
                target_sid = source_id or "S001"
                if isinstance(raw_items, list) and raw_items:
                    matched = None
                    if source_id:
                        for entry in raw_items:
                            if isinstance(entry, dict) and entry.get("item_id") == source_id and entry.get("role") != "user_note":
                                matched = entry
                                break
                    if matched is None:
                        for entry in raw_items:
                            if isinstance(entry, dict) and entry.get("role") != "user_note" and entry.get("content_role") != "user_note":
                                matched = entry
                                break
                    if matched is not None:
                        matched["text"] = new_text
                        target_sid = str(matched.get("item_id") or target_sid)
                    else:
                        raw_items.insert(0, {"item_id": target_sid, "sequence": 1, "role": "source", "kind": draft.get("kind") or "text", "text": new_text})
                    draft["source_items"] = raw_items
                    joined = "\n\n".join(
                        str(x.get("text") or "").strip()
                        for x in raw_items
                        if isinstance(x, dict) and x.get("role") != "user_note" and x.get("content_role") != "user_note" and str(x.get("text") or "").strip()
                    )
                    draft["raw_text"] = joined
                else:
                    draft["raw_text"] = new_text
                    draft["source_items"] = [{"item_id": target_sid, "sequence": 1, "role": "source", "kind": draft.get("kind") or "text", "text": new_text}]
                prev = _plain_preview(draft.get("raw_text") or new_text, 240)
                draft["preview"] = prev
                draft["display_preview"] = prev
                draft["content_preview"] = prev
                draft_path.write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")
                _SEARCH_INDEX_CACHE["ts"] = 0.0
                save_review(item_id, {}, event={
                    "type": "text_updated", "detail": f"更新正文 {len(new_text)} 字", "significant": True,
                })
                return self.send_json({"ok": True, "text": new_text, "source_id": target_sid})
            if action == "note":
                note = str(body.get("note") or "").strip()
                replace = bool(body.get("replace"))
                if len(note) > 10000:
                    return self.send_error_json("备注过长，请拆分后添加")
                if replace:
                    draft_path = (DRAFTS_DIR / f"{item_id}.json")
                    draft = json.loads(draft_path.read_text(encoding="utf-8"))
                    draft["user_notes"] = ([{"sequence": 1, "text": note}] if note else [])
                    raw_items = draft.get("source_items")
                    if isinstance(raw_items, list):
                        kept = [x for x in raw_items if not (isinstance(x, dict) and (x.get("role") == "user_note" or x.get("content_role") == "user_note"))]
                        if note:
                            kept.append({"item_id": "N001", "role": "user_note", "kind": "note", "text": note})
                        draft["source_items"] = kept
                    draft_path.write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")
                    _SEARCH_INDEX_CACHE["ts"] = 0.0
                    save_review(item_id, {}, event={
                        "type": "note_updated", "detail": f"更新本人备注 {len(note)} 字" if note else "清空本人备注", "significant": True,
                    })
                    return self.send_json({"ok": True, "replaced": True})
                extracted_tags, clean_note = _extract_hash_tags(note)
                if extracted_tags:
                    draft_path = (DRAFTS_DIR / f"{item_id}.json")
                    draft = json.loads(draft_path.read_text(encoding="utf-8"))
                    cur_tags = list(draft.get("tags") or [])
                    for t in extracted_tags:
                        if t not in cur_tags:
                            cur_tags.append(t)
                    draft["tags"] = cur_tags
                    draft_path.write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")
                    _SEARCH_INDEX_CACHE["ts"] = 0.0
                if not clean_note and extracted_tags:
                    return self.send_json({"ok": True, "tags": extracted_tags})
                if not clean_note:
                    return self.send_error_json("备注不能为空")
                intake_result = append_pending_note(item_id, clean_note)
                save_review(item_id, {}, event={
                    "type": "note_added", "detail": f"新增本人备注 {len(clean_note)} 字", "significant": True,
                })
                return self.send_json({"ok": True, "intake": intake_result, "tags": extracted_tags})
            if action == "tags":
                raw_tags = body.get("tags")
                if not isinstance(raw_tags, list):
                    return self.send_error_json("tags 必须是数组")
                clean_tags = []
                seen = set()
                for t in raw_tags:
                    val = str(t or "").strip().lstrip("#")[:24]
                    if val and val not in seen:
                        seen.add(val)
                        clean_tags.append(val)
                save_review(item_id, {"tags": clean_tags})
                _SEARCH_INDEX_CACHE["ts"] = 0.0
                return self.send_json({"ok": True, "tags": clean_tags})
            if action == "frame":
                timecode = str(body.get("timecode") or "").strip()[:32]
                args = ["frame", item_id, timecode]
                if bool(body.get("ocr")):
                    args.append("--ocr")
                if bool(body.get("context")):
                    args.append("--context")
                frame_result = run_worker(*args)
                save_review(item_id, {}, event={
                    "type": "frame_saved", "detail": timecode,
                    "significant": True,
                })
                return self.send_json({"ok": True, "frame": frame_result})
            if action == "ocr":
                assets = selected_assets(item, body.get("assets"))
                image_assets = [asset for asset in assets if asset.get("kind") in {"image", "frame"}]
                if not image_assets:
                    return self.send_error_json("请先选择至少一张图片或人工选帧")
                if len(image_assets) > 20:
                    return self.send_error_json("一次最多识别 20 张图片")
                result = run_worker("ocr-assets", item_id, *[asset["asset_id"] for asset in image_assets], timeout=900)
                failures = len([value for value in result.get("results", []) if value.get("error")])
                save_review(item_id, {}, event={
                    "type": "ocr_completed",
                    "detail": f"识别 {len(image_assets)} 张，失败 {failures} 张",
                    "significant": False,
                })
                return self.send_json({"ok": True, "ocr": result})
            if action == "handoff":
                destination = " ".join(str(body.get("destination") or "待指定项目").split())[:120]
                assets = selected_assets(item, body.get("assets"))
                note_path, copied = create_handoff_directory(item, assets)
                review = mark_dispatched(item_id, destination, "server_path")
                return self.send_json({"ok": True, "path": str(note_path), "assets": copied, "review": review})
            if action == "preserve":
                assets = selected_assets(item, body.get("assets"))
                if not assets:
                    return self.send_error_json("请先选择至少一个原件")
                records = preserve_assets(item, assets)
                review = save_review(item_id, {"preserved_assets": records, "preserved_at": now_iso()}, event={
                    "type": "assets_preserved", "detail": f"{len(records)} 个原件", "significant": True,
                })
                return self.send_json({"ok": True, "saved": records, "review": review})
            outcome = str(body.get("outcome") or "")
            allowed = {"completed_vault", "project_absorbed", "source_saved", "discarded"}
            if outcome not in allowed:
                return self.send_error_json("未知最终结果")
            destination = " ".join(str(body.get("destination") or "").split())[:120]
            intake_result = None
            if outcome in {"completed_vault", "source_saved"}:
                intent = "处理完成并入库" if outcome == "completed_vault" else "仅保存来源证据"
                if destination:
                    intent += f"：{destination}"
                intake_result = run_intake("confirm", item_id, "--intent", intent)
            elif outcome == "discarded" and item.get("draft_status") == "pending":
                intake_result = run_intake("cancel", item_id)
            review = save_review(item_id, {
                "status": outcome, "outcome": outcome, "completed_at": now_iso(),
                "final_destination": destination or None,
                "vault_path": (intake_result or {}).get("vault_path"),
            }, event={
                "type": outcome, "detail": destination or "",
                "destination": destination or None, "significant": True,
            })
            return self.send_json({"ok": True, "review": review, "intake": intake_result})
        except (RuntimeError, subprocess.TimeoutExpired) as exc:
            return self.send_error_json(str(exc), HTTPStatus.CONFLICT)

    def send_static(self, path: str):
        name = "index.html" if path in {"", "/"} else path.lstrip("/")
        try:
            target = (STATIC_DIR / name).resolve(strict=True)
            if not target.is_relative_to(STATIC_DIR.resolve(strict=True)) or not target.is_file():
                raise FileNotFoundError
        except (OSError, RuntimeError):
            target = STATIC_DIR / "index.html"
            if not target.is_file():
                return self.send_error_json("页面资源不存在", HTTPStatus.NOT_FOUND)
        body = target.read_bytes()
        mime = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{mime}; charset=utf-8" if mime.startswith("text/") or mime.endswith("javascript") else mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, path: Path, download_name: str | None = None, delete_after: bool = False):
        size = path.stat().st_size
        start, end = 0, size - 1
        status = HTTPStatus.OK
        # Export archives are one-shot temporary files. Serving them as a
        # partial response and deleting them afterwards would break a browser
        # that requests a second range, so temporary exports are always sent
        # as one complete response.
        range_header = None if delete_after else self.headers.get("Range")
        if range_header:
            match = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header.strip())
            if not match:
                self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            left, right = match.groups()
            if left:
                start = int(left)
                end = min(int(right), size - 1) if right else size - 1
            elif right:
                length = min(int(right), size)
                start = size - length
            if start > end or start >= size:
                self.send_response(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            status = HTTPStatus.PARTIAL_CONTENT
        length = end - start + 1
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(length))
        self.send_header("Accept-Ranges", "none" if delete_after else "bytes")
        self.send_header("Cache-Control", "private, max-age=3600")
        if download_name:
            from urllib.parse import quote
            encoded = safe_download_name(download_name, "download")
            self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(encoded)}")
        if status == HTTPStatus.PARTIAL_CONTENT:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        try:
            with path.open("rb") as handle:
                handle.seek(start)
                remaining = length
                while remaining:
                    chunk = handle.read(min(1024 * 1024, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            # Browsers intentionally cancel old Range requests when the user
            # seeks or switches records. That is not a service failure.
            pass
        finally:
            if delete_after:
                path.unlink(missing_ok=True)


def main() -> None:
    default_host = os.environ.get("MISO_HOST") or os.environ.get("COW_REVIEW_HOST") or "127.0.0.1"
    default_port = int(os.environ.get("MISO_PORT") or os.environ.get("COW_REVIEW_PORT") or "8788")
    parser = argparse.ArgumentParser(description="Miso multimodal personal inbox server")
    parser.add_argument("--host", default=default_host)
    parser.add_argument("--port", type=int, default=default_port)
    args = parser.parse_args()
    for directory in (DRAFTS_DIR, JOBS_DIR, REVIEW_DIR, HANDOFF_ROOT, PRESERVE_ROOT, EXPORT_TMP_ROOT, WORKER_CACHE_ROOT):
        directory.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        try:
            os.chmod(REVIEW_DIR, 0o700)
        except OSError:
            pass
    _start_intake_queue_watcher()
    if args.host not in ("127.0.0.1", "localhost", "::1") and not AUTH_TOKEN:
        print(
            "[Miso WARNING] Binding to a non-loopback address without MISO_AUTH_TOKEN! "
            "Set MISO_AUTH_TOKEN in .env before exposing Miso to LAN or the public internet.",
            flush=True,
        )
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"Miso v{MISO_VERSION} listening on http://{args.host}:{args.port} (data={DATA_ROOT}, media={PRESERVE_ROOT})", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
