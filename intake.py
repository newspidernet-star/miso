#!/usr/bin/env python3
"""Standalone, dependency-free intake draft store for Miso.

Manages drafts (`data/intake/drafts/<id>.json`) and queues media jobs
(`data/intake/jobs/<id>.json`) atomically with full cross-platform support
(Windows / macOS / Linux).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import mimetypes
import os
import re
import secrets
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

APP_ROOT = Path(__file__).resolve().parent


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

DATA_ROOT = Path(os.environ.get("MISO_DATA_ROOT", APP_ROOT / "data"))
COW_ROOT = Path(os.environ.get("COW_REVIEW_COW_ROOT", DATA_ROOT))
DRAFTS_DIR = Path(os.environ.get("COW_REVIEW_DRAFTS_DIR", COW_ROOT / "intake" / "drafts"))
JOBS_DIR = Path(os.environ.get("COW_REVIEW_JOBS_DIR", COW_ROOT / "intake" / "jobs"))
STAGING_ROOT = Path(os.environ.get("COW_REVIEW_STAGING_ROOT", COW_ROOT / "intake" / "staging"))

ID_RE = re.compile(r"^[A-Za-z0-9._-]{4,160}$")
URL_RE = re.compile(r"https?://[^\s<>\"'\]\)]+", re.IGNORECASE)
TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "spm", "from", "share_token", "timestamp", "u_code", "did", "iid",
    "with_sec_did", "sec_uid", "previous_page", "enter_from",
}
DOUYIN_HOSTS = {"v.douyin.com", "www.douyin.com", "douyin.com", "www.iesdouyin.com", "iesdouyin.com", "m.douyin.com"}

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi", ".flv", ".wmv"}
AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac", ".opus", ".wma"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".heic", ".heif", ".avif", ".svg"}


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        try:
            os.chmod(path, 0o700)
        except OSError:
            pass


def atomic_json(path: Path, payload: dict[str, Any]) -> None:
    ensure_dir(path.parent)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        if os.name != "nt":
            try:
                os.chmod(tmp_name, 0o600)
            except OSError:
                pass
        os.replace(tmp_name, path)
    finally:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass


def read_json(path: Path, default=None):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def emit(payload: dict[str, Any], code: int = 0) -> None:
    print(json.dumps(payload, ensure_ascii=False))
    sys.exit(code)


def canonicalize_url(url: str) -> str:
    clean = str(url or "").strip().rstrip(".,;!?，。；！？）】》」』")
    try:
        parsed = urlsplit(clean)
        if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
            return clean
        host = parsed.netloc.lower()
        kept_q = [
            (k, v)
            for k, v in parse_qsl(parsed.query, keep_blank_values=True)
            if k.lower() not in TRACKING_PARAMS
        ]
        path = parsed.path.rstrip("/") or "/"
        if host == "v.douyin.com" and path != "/":
            path = path + "/"
        return urlunsplit((parsed.scheme.lower(), host, path, urlencode(kept_q), ""))
    except Exception:
        return clean


def extract_urls(text: str) -> tuple[list[str], list[str]]:
    raw_urls: list[str] = []
    canonical: list[str] = []
    seen_raw: set[str] = set()
    seen_can: set[str] = set()
    for match in URL_RE.finditer(str(text or "")):
        u = match.group(0).rstrip(".,;!?，。；！？）】》」』")
        if u and u not in seen_raw:
            seen_raw.add(u)
            raw_urls.append(u)
        c = canonicalize_url(u)
        if c and c not in seen_can:
            seen_can.add(c)
            canonical.append(c)
    return raw_urls, canonical


def is_douyin_url(url: str) -> bool:
    try:
        host = (urlsplit(str(url or "")).hostname or "").lower()
        return host in DOUYIN_HOSTS or host.endswith(".douyin.com")
    except Exception:
        return False


def platform_for(urls: list[str]) -> str | None:
    for u in urls:
        host = (urlsplit(u).hostname or "").lower()
        if host in DOUYIN_HOSTS or host.endswith(".douyin.com"):
            return "douyin"
        if "bilibili.com" in host or "b23.tv" in host:
            return "bilibili"
        if "xiaohongshu.com" in host or "xhslink.com" in host:
            return "xiaohongshu"
        if "youtube.com" in host or "youtu.be" in host:
            return "youtube"
        if "mp.weixin.qq.com" in host:
            return "wechat"
    return None


def attachment_kind(name: str) -> str:
    ext = Path(str(name or "")).suffix.lower()
    if ext in VIDEO_EXTS:
        return "video"
    if ext in AUDIO_EXTS:
        return "audio"
    if ext in IMAGE_EXTS:
        return "image"
    return "file"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def persist_attachment(src_path: Path, draft_id: str, index: int, source_item_id: str) -> dict[str, Any]:
    if not src_path.is_file():
        raise RuntimeError(f"附件文件不存在：{src_path}")
    dest_dir = STAGING_ROOT / draft_id
    ensure_dir(dest_dir)
    safe_name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', "_", src_path.name).strip(" .") or f"attachment-{index:03d}"
    dest = dest_dir / f"{index:03d}-{safe_name}"
    if src_path.resolve() != dest.resolve():
        shutil.copy2(src_path, dest)
    size = dest.stat().st_size
    mime = mimetypes.guess_type(dest.name)[0] or "application/octet-stream"
    kind = attachment_kind(dest.name)
    return {
        "name": src_path.name,
        "kind": kind,
        "mime": mime,
        "size": size,
        "sha256": sha256_file(dest),
        "staging_path": str(dest),
        "source_item_id": source_item_id,
    }


def make_preview(text: str, limit: int = 240) -> str:
    clean = re.sub(r"\s+", " ", str(text or "")).strip()
    return clean[:limit]


def next_item_id(items: list[dict[str, Any]], role: str) -> str:
    prefix = "N" if role == "user_note" else "S"
    highest = 0
    for entry in items:
        cid = str(entry.get("item_id") or "")
        if cid.startswith(prefix) and cid[1:].isdigit():
            highest = max(highest, int(cid[1:]))
    return f"{prefix}{highest + 1:03d}"


def load_draft(draft_id: str) -> tuple[Path, dict[str, Any]]:
    if not ID_RE.fullmatch(str(draft_id or "")):
        raise RuntimeError("无效草稿 ID")
    path = DRAFTS_DIR / f"{draft_id}.json"
    data = read_json(path)
    if not isinstance(data, dict):
        raise RuntimeError(f"草稿不存在：{draft_id}")
    return path, data


def enqueue_media_job(draft: dict[str, Any]) -> dict[str, Any] | None:
    urls = draft.get("urls") or []
    atts = draft.get("attachments") or []
    has_dy = any(is_douyin_url(u) for u in urls)
    has_media_att = any(a.get("kind") in ("video", "audio") for a in atts)
    if not has_dy and not has_media_att:
        return None
    ensure_dir(JOBS_DIR)
    draft_id = str(draft["id"])
    job_path = JOBS_DIR / f"{draft_id}.json"
    existing = read_json(job_path)
    if isinstance(existing, dict) and existing.get("state") in ("queued", "processing", "ready_for_confirmation"):
        return {"ok": True, "queued": existing.get("state") == "queued", "state": existing.get("state")}
    job = {
        "source_id": draft_id,
        "draft_id": draft_id,
        "state": "queued",
        "platform": draft.get("platform") or ("douyin" if has_dy else "local"),
        "content_type": "video" if has_dy else (atts[0].get("kind") if has_media_att else "text"),
        "original_urls": urls,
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
    atomic_json(job_path, job)
    return {"ok": True, "queued": True, "state": "queued"}


def find_duplicate_pending(fingerprint: str) -> dict[str, Any] | None:
    if not fingerprint or not DRAFTS_DIR.is_dir():
        return None
    for p in sorted(DRAFTS_DIR.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True)[:120]:
        d = read_json(p)
        if not isinstance(d, dict):
            continue
        if d.get("status") != "pending":
            continue
        if d.get("fingerprint") == fingerprint:
            return d
    return None


def cmd_draft(args: argparse.Namespace) -> None:
    ensure_dir(DRAFTS_DIR)
    ensure_dir(STAGING_ROOT)
    text = ""
    if args.input_file:
        text = Path(args.input_file).read_text(encoding="utf-8", errors="replace")
    elif args.text:
        text = args.text
    raw_urls, canonical_urls = extract_urls(text)
    att_file = Path(args.attachment_file) if args.attachment_file else None

    # Deduplicate identical URL/text submissions among active pending drafts (skip dedup if attachment present)
    fp_seed = "\n".join(canonical_urls) if canonical_urls else re.sub(r"\s+", " ", text).strip()
    fp = hashlib.sha256(fp_seed.encode("utf-8")).hexdigest() if (fp_seed and not att_file) else ""
    if fp and not args.allow_duplicate:
        dup = find_duplicate_pending(fp)
        if dup:
            emit({
                "ok": True,
                "id": dup["id"],
                "title": dup.get("title") or "",
                "duplicate": True,
                "status": dup.get("status"),
            })

    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    draft_id = f"wx-{ts}-{secrets.token_hex(3)}"
    created_at = now_iso()

    attachments: list[dict[str, Any]] = []
    if att_file:
        attachments.append(persist_attachment(att_file, draft_id, 1, "S001"))

    if attachments:
        kind = attachments[0]["kind"]
    elif raw_urls:
        kind = "link"
    else:
        kind = "text"

    preview = make_preview(text)
    source_items = [
        {
            "item_id": "S001",
            "sequence": 1,
            "role": "source",
            "kind": kind,
            "received_at": created_at,
            "text": text,
            "urls": raw_urls,
            "attachments": attachments,
        }
    ]
    draft: dict[str, Any] = {
        "schema_version": 3,
        "id": draft_id,
        "status": "pending",
        "source": args.source or "web-review",
        "destination": args.destination or "inbox",
        "kind": kind,
        "platform": platform_for(raw_urls),
        "title": "",
        "raw_text": text,
        "preview": preview,
        "display_preview": preview,
        "content_preview": preview,
        "urls": raw_urls,
        "canonical_urls": canonical_urls,
        "attachments": attachments,
        "user_notes": [],
        "tags": [],
        "source_items": source_items,
        "source_order_known": True,
        "fingerprint": fp,
        "created_at": created_at,
        "updated_at": created_at,
    }
    worker_info = enqueue_media_job(draft)
    if worker_info:
        draft["worker"] = worker_info
    atomic_json(DRAFTS_DIR / f"{draft_id}.json", draft)
    emit({
        "ok": True,
        "id": draft_id,
        "title": draft.get("title") or "",
        "duplicate": False,
        "status": "pending",
        "worker": worker_info,
    })


def cmd_source_add(args: argparse.Namespace) -> None:
    path, draft = load_draft(args.draft_id)
    items = list(draft.get("source_items") or [])
    sid = next_item_id(items, "source")
    seq = len(items) + 1
    text = Path(args.input_file).read_text(encoding="utf-8", errors="replace") if args.input_file else (args.text or "")
    raw_urls, canonical_urls = extract_urls(text)
    attachments = list(draft.get("attachments") or [])
    added_atts: list[dict[str, Any]] = []
    if args.attachment_file:
        att = persist_attachment(Path(args.attachment_file), draft["id"], len(attachments) + 1, sid)
        attachments.append(att)
        added_atts.append(att)
    kind = added_atts[0]["kind"] if added_atts else ("link" if raw_urls else "text")
    items.append({
        "item_id": sid,
        "sequence": seq,
        "role": "source",
        "kind": kind,
        "received_at": now_iso(),
        "text": text,
        "urls": raw_urls,
        "attachments": added_atts,
    })
    draft["source_items"] = items
    draft["attachments"] = attachments
    if text.strip():
        draft["raw_text"] = "\n\n".join(x for x in (draft.get("raw_text") or "", text) if x.strip())
    for u in raw_urls:
        if u not in (draft.get("urls") or []):
            draft.setdefault("urls", []).append(u)
    for c in canonical_urls:
        if c not in (draft.get("canonical_urls") or []):
            draft.setdefault("canonical_urls", []).append(c)
    if not draft.get("platform"):
        draft["platform"] = platform_for(draft.get("urls") or [])
    draft["updated_at"] = now_iso()
    worker_info = enqueue_media_job(draft)
    if worker_info:
        draft["worker"] = worker_info
    atomic_json(path, draft)
    emit({"ok": True, "id": draft["id"], "item_id": sid})


def cmd_rename(args: argparse.Namespace) -> None:
    path, draft = load_draft(args.draft_id)
    title = Path(args.title_file).read_text(encoding="utf-8", errors="replace") if args.title_file else (args.title or "")
    title = " ".join(title.split())[:160]
    if not title:
        raise RuntimeError("标题不能为空")
    draft["title"] = title
    draft["updated_at"] = now_iso()
    atomic_json(path, draft)
    emit({"ok": True, "id": draft["id"], "title": title})


def cmd_note(args: argparse.Namespace) -> None:
    path, draft = load_draft(args.draft_id)
    note_text = Path(args.input_file).read_text(encoding="utf-8", errors="replace") if args.input_file else (args.text or "")
    note_text = note_text.strip()
    if not note_text:
        raise RuntimeError("备注不能为空")
    ts = now_iso()
    notes = list(draft.get("user_notes") or [])
    notes.append({"sequence": len(notes) + 1, "received_at": ts, "text": note_text})
    draft["user_notes"] = notes
    items = list(draft.get("source_items") or [])
    nid = next_item_id(items, "user_note")
    items.append({
        "item_id": nid,
        "sequence": len(items) + 1,
        "role": "user_note",
        "kind": "note",
        "received_at": ts,
        "text": note_text,
        "urls": [],
        "attachments": [],
    })
    draft["source_items"] = items
    draft["updated_at"] = ts
    atomic_json(path, draft)
    emit({"ok": True, "id": draft["id"], "item_id": nid, "note_count": len(notes)})


def cmd_confirm(args: argparse.Namespace) -> None:
    path, draft = load_draft(args.draft_id)
    draft["status"] = "confirmed"
    draft["confirmed_at"] = now_iso()
    if args.intent:
        draft["intent"] = args.intent
    draft["updated_at"] = now_iso()
    atomic_json(path, draft)
    emit({"ok": True, "id": draft["id"], "status": "confirmed", "vault_path": draft.get("vault_path")})


def cmd_cancel(args: argparse.Namespace) -> None:
    path, draft = load_draft(args.draft_id)
    draft["status"] = "cancelled"
    draft["cancelled_at"] = now_iso()
    draft["updated_at"] = now_iso()
    atomic_json(path, draft)
    emit({"ok": True, "id": draft["id"], "status": "cancelled"})


def cmd_show(args: argparse.Namespace) -> None:
    _, draft = load_draft(args.draft_id)
    emit({"ok": True, "draft": draft})


def cmd_list(args: argparse.Namespace) -> None:
    items = []
    if DRAFTS_DIR.is_dir():
        for p in sorted(DRAFTS_DIR.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
            d = read_json(p)
            if isinstance(d, dict):
                if args.status and d.get("status") != args.status:
                    continue
                items.append({
                    "id": d.get("id") or p.stem,
                    "status": d.get("status"),
                    "kind": d.get("kind"),
                    "title": d.get("title") or d.get("preview") or "",
                    "created_at": d.get("created_at"),
                })
    emit({"ok": True, "items": items[: args.limit], "total": len(items)})


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Miso standalone intake store")
    sub = p.add_subparsers(dest="command", required=True)

    p_draft = sub.add_parser("draft")
    p_draft.add_argument("--input-file", default="")
    p_draft.add_argument("--text", default="")
    p_draft.add_argument("--attachment-file", default="")
    p_draft.add_argument("--source", default="web-review")
    p_draft.add_argument("--destination", default="inbox")
    p_draft.add_argument("--allow-duplicate", action="store_true")
    p_draft.set_defaults(func=cmd_draft)

    p_add = sub.add_parser("source-add")
    p_add.add_argument("draft_id")
    p_add.add_argument("--input-file", default="")
    p_add.add_argument("--text", default="")
    p_add.add_argument("--attachment-file", default="")
    p_add.set_defaults(func=cmd_source_add)

    p_ren = sub.add_parser("rename")
    p_ren.add_argument("draft_id")
    p_ren.add_argument("--title-file", default="")
    p_ren.add_argument("--title", default="")
    p_ren.set_defaults(func=cmd_rename)

    p_note = sub.add_parser("note")
    p_note.add_argument("draft_id")
    p_note.add_argument("--input-file", default="")
    p_note.add_argument("--text", default="")
    p_note.set_defaults(func=cmd_note)

    p_conf = sub.add_parser("confirm")
    p_conf.add_argument("draft_id")
    p_conf.add_argument("--intent", default="")
    p_conf.set_defaults(func=cmd_confirm)

    p_can = sub.add_parser("cancel")
    p_can.add_argument("draft_id")
    p_can.set_defaults(func=cmd_cancel)

    p_show = sub.add_parser("show")
    p_show.add_argument("draft_id")
    p_show.set_defaults(func=cmd_show)

    p_list = sub.add_parser("list")
    p_list.add_argument("--status", default="")
    p_list.add_argument("--limit", type=int, default=50)
    p_list.set_defaults(func=cmd_list)
    return p


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    try:
        args.func(args)
    except Exception as exc:
        emit({"ok": False, "error": str(exc)}, code=1)


if __name__ == "__main__":
    main()
