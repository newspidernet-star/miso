#!/usr/bin/env python3
"""Self-contained, receive-only Douyin DM collector for Miso.

Zero external third-party inbox dependencies and zero hardcoded personal IDs.
Features:
- Fail-closed sender whitelist (`MISO_DOUYIN_ALLOWED_SENDERS` or `data/douyin/whitelist.json`)
- SQLite deduplication (`data/douyin/collector.db`)
- Route B (`interval`, default): 0 MB idle, periodic wake-up scan & clean exit
- Route A (`realtime`): Persistent `/user/self` page + IM SDK event hook + 1h fallback scan + periodic restart
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import sqlite3
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from .browser import DEFAULT_IDLE_URL, build_launch_kwargs, open_douyin_page

APP_ROOT = Path(__file__).resolve().parent.parent
DATA_ROOT = Path(os.environ.get("MISO_DATA_ROOT", APP_ROOT / "data"))
DOUYIN_DIR = DATA_ROOT / "douyin"
LOGS_DIR = DATA_ROOT / "logs"
DEFAULT_DB_PATH = DOUYIN_DIR / "collector.db"
DEFAULT_WHITELIST_PATH = DOUYIN_DIR / "whitelist.json"
DEFAULT_LOG_PATH = LOGS_DIR / "douyin.log"


def log_event(message: str) -> None:
    line = f"[{now_iso()}] {message}"
    print(line, flush=True)
    try:
        LOGS_DIR.mkdir(parents=True, exist_ok=True)
        with DEFAULT_LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError:
        pass

AUTH_COOKIES = frozenset({"sessionid", "sessionid_ss", "sid_tt", "uid_tt", "uid_tt_ss"})
DOUYIN_URL_RE = re.compile(r"https?://(?:v\.douyin\.com|www\.douyin\.com|www\.iesdouyin\.com)/[^\s<>\"'\]\)]+", re.I)


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def status_file_path() -> Path:
    raw = os.environ.get("MISO_DOUYIN_STATUS_FILE", "").strip()
    return Path(raw) if raw else (DOUYIN_DIR / "bridge-status.json")


def write_status(payload: dict[str, Any]) -> None:
    target = status_file_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, target)


class WhitelistPolicy:
    """Fail-closed sender whitelist matching Douyin UIDs or nicknames."""

    def __init__(self, allowed_senders: list[str] | None = None):
        items = allowed_senders or []
        self.raw = [s.strip() for s in items if str(s or "").strip()]
        self._normalized = {s.lower() for s in self.raw}

    @classmethod
    def from_env_and_file(cls, whitelist_path: Path = DEFAULT_WHITELIST_PATH) -> "WhitelistPolicy":
        items: list[str] = []
        env_raw = os.environ.get("MISO_DOUYIN_ALLOWED_SENDERS", "").strip()
        if env_raw:
            items.extend(part.strip() for part in re.split(r"[,，;\n]+", env_raw) if part.strip())
        if whitelist_path.is_file():
            try:
                data = json.loads(whitelist_path.read_text(encoding="utf-8"))
                if isinstance(data, dict) and isinstance(data.get("allowed_senders"), list):
                    items.extend(str(x).strip() for x in data["allowed_senders"] if str(x or "").strip())
            except Exception:
                pass
        return cls(items)

    @property
    def is_configured(self) -> bool:
        return bool(self._normalized)

    def allows(self, *, sender_uid: str = "", sender_name: str = "", conversation_id: str = "") -> bool:
        """Fail-closed: returns False unless whitelist is non-empty and matches."""
        if not self._normalized:
            return False
        candidates = {
            str(sender_uid or "").strip().lower(),
            str(sender_name or "").strip().lower(),
            str(conversation_id or "").strip().lower(),
        }
        candidates.discard("")
        return bool(candidates & self._normalized)


def normalize_douyin_share_url(url: str) -> str | None:
    try:
        parsed = urlsplit(str(url or "").strip())
    except Exception:
        return None
    if parsed.scheme.lower() != "https" or parsed.username or parsed.password:
        return None
    host = parsed.netloc.lower()
    if host == "v.douyin.com" and re.fullmatch(r"/[A-Za-z0-9_-]{3,100}/?", parsed.path):
        return urlunsplit(("https", host, parsed.path.rstrip("/") + "/", "", ""))
    if host in ("www.douyin.com", "www.iesdouyin.com") and re.fullmatch(r"/(?:video|note)/\d+/?", parsed.path):
        return urlunsplit(("https", host, parsed.path.rstrip("/"), "", ""))
    return None


def extract_share_intake(msg: dict[str, Any], whitelist: WhitelistPolicy, floor_ts: float = 0.0) -> dict[str, Any] | None:
    """Validate one DM snapshot against whitelist & rules, returning intake payload or None."""
    if not isinstance(msg, dict):
        return None
    if msg.get("is_self"):
        return None
    msg_id = str(msg.get("id") or "").strip()
    if not msg_id:
        return None
    created = float(msg.get("created") or 0.0)
    if floor_ts and created and created < floor_ts:
        return None
    sender_uid = str(msg.get("sender_uid") or msg.get("sender") or "").strip()
    sender_name = str(msg.get("sender_name") or "").strip()
    conv_id = str(msg.get("conversation") or "").strip()
    if not whitelist.allows(sender_uid=sender_uid, sender_name=sender_name, conversation_id=conv_id):
        return None

    kind = str(msg.get("kind") or "").lower()
    url: str | None = None
    extra_text = ""

    if kind == "work":
        if msg.get("live"):
            return None
        work_id = str(msg.get("work_id") or "").strip()
        if not work_id.isdigit():
            return None
        url = f"https://www.douyin.com/video/{work_id}"
        extra_text = str(msg.get("title") or "").strip()
    elif kind in ("link", "text"):
        raw_text = str(msg.get("text") or msg.get("url") or "").strip()
        match = DOUYIN_URL_RE.search(raw_text)
        if not match:
            return None
        url = normalize_douyin_share_url(match.group(0))
        if not url:
            return None
    else:
        return None

    source_tag = f"来源：抖音私信转发（{sender_name or sender_uid}）"
    lines = [source_tag, url]
    if extra_text:
        lines.append("")
        lines.append(extra_text)
    body_text = "\n".join(lines)
    key = hashlib.sha256(f"{conv_id}\0{msg_id}".encode("utf-8")).hexdigest()
    return {
        "key": key,
        "msg_id": msg_id,
        "conversation": conv_id,
        "sender_uid": sender_uid,
        "sender_name": sender_name,
        "created": created or time.time(),
        "url": url,
        "text": body_text,
    }


class CollectorStore:
    def __init__(self, db_path: Path = DEFAULT_DB_PATH):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(db_path))
        self.conn.row_factory = sqlite3.Row
        with self.conn:
            self.conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS delivered (
                    key TEXT PRIMARY KEY,
                    msg_id TEXT NOT NULL,
                    conversation TEXT NOT NULL,
                    sender_uid TEXT NOT NULL,
                    url TEXT NOT NULL,
                    draft_id TEXT,
                    delivered_at REAL NOT NULL
                );
                """
            )
            if self.get_meta("floor_ts") is None:
                # Start baseline slightly before first launch so historical DMs aren't flooded
                self.conn.execute("INSERT INTO meta VALUES ('floor_ts', ?)", (str(time.time() - 60.0),))

    def get_meta(self, key: str) -> str | None:
        row = self.conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row["value"] if row else None

    def floor_ts(self) -> float:
        raw = self.get_meta("floor_ts")
        try:
            return float(raw) if raw else 0.0
        except ValueError:
            return 0.0

    def is_seen(self, key: str) -> bool:
        return self.conn.execute("SELECT 1 FROM delivered WHERE key=?", (key,)).fetchone() is not None

    def mark_delivered(self, item: dict[str, Any], draft_id: str) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT OR IGNORE INTO delivered (key, msg_id, conversation, sender_uid, url, draft_id, delivered_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    item["key"],
                    item["msg_id"],
                    item["conversation"],
                    item["sender_uid"],
                    item["url"],
                    draft_id,
                    time.time(),
                ),
            )

    def close(self) -> None:
        self.conn.close()


# In-browser JS inspector that reads Douyin Web IM SDK store cleanly without modifying any state
_INSPECT_IM_JS = r"""(() => {
  const findFiberRoot = () => {
    const roots = [document.getElementById('root'), document.getElementById('douyin-right-container'), document.body];
    for (const el of roots) {
      if (!el) continue;
      for (const k of Object.keys(el)) {
        if (k.startsWith('__reactContainer') || k.startsWith('__reactFiber')) return el[k];
      }
    }
    return null;
  };
  const findImManager = () => {
    if (window.__misoImMgr) return window.__misoImMgr;
    const seen = new Set();
    const queue = [];
    const root = findFiberRoot();
    if (root) queue.push(root);
    let steps = 0;
    while (queue.length && steps < 4500) {
      steps += 1;
      const cur = queue.shift();
      if (!cur || typeof cur !== 'object' || seen.has(cur)) continue;
      seen.add(cur);
      const props = cur.memoizedProps || cur.pendingProps;
      if (props && typeof props === 'object') {
        for (const key of ['imSdkService', 'imSdkManager', 'imManager', 'bytedIM']) {
          const val = props[key];
          if (val && typeof val === 'object') {
            const mgr = val.imSdkManager || val;
            if (typeof mgr.getConversationList === 'function' || mgr.conversationList) {
              window.__misoImMgr = mgr;
              return mgr;
            }
          }
        }
      }
      if (cur.child) queue.push(cur.child);
      if (cur.sibling) queue.push(cur.sibling);
    }
    return null;
  };

  const mgr = findImManager();
  if (!mgr) return { ok: false, reason: 'im_manager_not_ready', chats: [], messages: [] };

  let convs = [];
  try {
    if (typeof mgr.getConversationList === 'function') {
      const res = mgr.getConversationList();
      if (Array.isArray(res)) convs = res;
    } else if (Array.isArray(mgr.conversationList)) {
      convs = mgr.conversationList;
    }
  } catch (e) {}

  const chats = [];
  const messages = [];
  for (const c of convs.slice(0, 60)) {
    if (!c || typeof c !== 'object') continue;
    const cid = String(c.id || c.conversationId || '');
    const peerUid = String(c.toParticipantUserId || c.peerUid || '');
    const peerName = String((c.coreInfo && c.coreInfo.name) || c.name || c.nickname || '');
    chats.push({ conversation: cid, sender_uid: peerUid, sender_name: peerName });

    let msgList = [];
    try {
      if (typeof mgr.getMessageList === 'function') {
        const res = mgr.getMessageList(cid);
        if (Array.isArray(res)) msgList = res;
      } else if (Array.isArray(c.messages)) {
        msgList = c.messages;
      }
    } catch (e) {}

    for (const m of msgList.slice(-30)) {
      if (!m || typeof m !== 'object') continue;
      let parsed = {};
      try {
        parsed = typeof m.content === 'string' ? JSON.parse(m.content) : (m.content || {});
      } catch (e) {
        parsed = { text: String(m.content || '') };
      }
      const awemeId = String(parsed.itemId || parsed.aweme_id || (parsed.aweme && parsed.aweme.aweme_id) || '');
      const textVal = String(parsed.text || parsed.content || parsed.title || '');
      const kind = awemeId ? 'work' : (textVal.includes('douyin.com') ? 'link' : 'text');
      const createdRaw = Number(m.createdAt || m.createTime || 0);
      const createdSec = createdRaw > 1e12 ? createdRaw / 1000 : createdRaw;
      messages.push({
        id: String(m.serverId || m.id || m.clientId || ''),
        conversation: cid,
        sender_uid: String(m.sender || peerUid),
        sender_name: peerName,
        is_self: Boolean(m.isFromMe),
        created: createdSec,
        kind,
        work_id: awemeId,
        title: String(parsed.content_title || parsed.title || ''),
        live: Boolean(parsed.room_id || parsed.is_live),
        text: textVal,
      });
    }
  }
  return { ok: true, chats, messages };
})()"""


def _post_to_miso(item: dict[str, Any]) -> str:
    base = (os.environ.get("MISO_PUBLIC_URL") or "http://127.0.0.1:8788").strip().rstrip("/")
    # Prefer local loopback if MISO_API_URL is set or host is local
    api_base = (os.environ.get("MISO_API_URL") or f"http://127.0.0.1:{os.environ.get('MISO_PORT', '8788')}").strip().rstrip("/")
    endpoint = f"{api_base}/api/intake"
    headers = {
        "Content-Type": "application/json; charset=utf-8",
        "X-Miso-Client": "douyin-collector",
    }
    token = os.environ.get("MISO_AUTH_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    payload = json.dumps({"text": item["text"]}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(endpoint, data=payload, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
    if not data.get("ok"):
        raise RuntimeError(data.get("error") or "Miso intake rejected request")
    return str((data.get("intake") or {}).get("id") or "")


async def _is_logged_in(context) -> bool:
    try:
        cookies = await context.cookies(["https://www.douyin.com", "https://sso.douyin.com"])
        return any(c.get("name") in AUTH_COOKIES and str(c.get("value") or "").strip() for c in cookies)
    except Exception:
        return False


async def scan_once(
    *,
    headless: bool | None = None,
    list_only: bool = False,
    since_hours: float | None = None,
) -> dict[str, Any]:
    """Wake Chromium, scan whitelisted DMs once, deliver new works, and exit cleanly (Route B).

    When `since_hours` is provided (e.g. `python -m douyin backfill --hours 24`),
    temporarily sets the scan floor to `now - since_hours * 3600` so missed shares
    during a login outage are backfilled cleanly while SQLite `delivered` prevents duplicates.
    """
    try:
        from playwright.async_api import async_playwright
    except ImportError as exc:
        raise RuntimeError("请先安装 Playwright：`pip install playwright && playwright install chromium`") from exc

    whitelist = WhitelistPolicy.from_env_and_file()
    store = CollectorStore()
    mode = (os.environ.get("MISO_DOUYIN_MODE") or "interval").strip().lower()
    delivered_ids: list[str] = []
    skipped_seen = 0
    chats_found: list[dict[str, Any]] = []

    try:
        async with async_playwright() as pw:
            kwargs = build_launch_kwargs(headless=headless, enable_cdp=(not list_only))
            ctx = await pw.chromium.launch_persistent_context(**kwargs)
            try:
                page = await open_douyin_page(ctx, DEFAULT_IDLE_URL)
                await asyncio.sleep(5.0)
                logged_in = await _is_logged_in(ctx)
                if not logged_in:
                    log_event("WARN: Douyin session not logged in (needs_login)")
                    write_status({
                        "receiver_state": "needs_login",
                        "mode": mode,
                        "last_receive_check_at": now_iso(),
                        "whitelist_count": len(whitelist.raw),
                    })
                    return {"ok": False, "logged_in": False, "error": "抖音账号尚未登录，请先运行 `python -m douyin login` 或在 Miso 网页「抖音接收台」扫码"}

                snapshot = await page.evaluate(_INSPECT_IM_JS)
                if not snapshot.get("ok"):
                    await asyncio.sleep(4.0)
                    snapshot = await page.evaluate(_INSPECT_IM_JS)

                chats_found = list(snapshot.get("chats") or [])
                if list_only:
                    return {"ok": True, "logged_in": True, "chats": chats_found}

                if not whitelist.is_configured:
                    log_event(
                        "WARN: MISO_DOUYIN_ALLOWED_SENDERS 为空，按安全白名单策略跳过所有私信。"
                        "请先运行 `python -m douyin list-chats` 查看发件人并配置白名单。"
                    )
                else:
                    floor = (time.time() - max(0.1, float(since_hours)) * 3600.0) if since_hours is not None else store.floor_ts()
                    for raw_msg in snapshot.get("messages") or []:
                        intake = extract_share_intake(raw_msg, whitelist, floor_ts=floor)
                        if not intake:
                            continue
                        if store.is_seen(intake["key"]):
                            skipped_seen += 1
                            continue
                        draft_id = _post_to_miso(intake)
                        store.mark_delivered(intake, draft_id)
                        delivered_ids.append(draft_id)
                        log_event(f"DELIVERED: msg={intake['msg_id']} sender={intake['sender_name'] or intake['sender_uid']} -> {draft_id}")

                write_status({
                    "receiver_state": "active",
                    "mode": mode,
                    "last_receive_check_at": now_iso(),
                    "last_draft_id": delivered_ids[-1] if delivered_ids else None,
                    "whitelist_count": len(whitelist.raw),
                })
                return {
                    "ok": True,
                    "logged_in": True,
                    "backfill_hours": since_hours,
                    "delivered": delivered_ids,
                    "skipped_duplicates": skipped_seen,
                    "chat_count": len(chats_found),
                }
            finally:
                await ctx.close()
    finally:
        store.close()


async def run_interval_loop() -> None:
    """Route B: 0 MB idle loop waking every MISO_DOUYIN_POLL_MINUTES."""
    poll_min = max(1, int(os.environ.get("MISO_DOUYIN_POLL_MINUTES", "10") or "10"))
    log_event(f"START: Route B (interval) every {poll_min} min (0 MB idle)")
    while True:
        try:
            res = await scan_once()
            log_event(f"SCAN: {json.dumps(res, ensure_ascii=False)}")
        except Exception as exc:
            log_event(f"ERROR: scan failed: {exc}")
        await asyncio.sleep(poll_min * 60)


async def run_realtime_loop() -> None:
    """Route A: Persistent `/user/self` browser with periodic graceful restart."""
    try:
        from playwright.async_api import async_playwright
    except ImportError as exc:
        raise RuntimeError("请先安装 Playwright：`pip install playwright && playwright install chromium`") from exc

    restart_hours = max(0.5, float(os.environ.get("MISO_DOUYIN_RESTART_HOURS", "2") or "2"))
    whitelist = WhitelistPolicy.from_env_and_file()
    store = CollectorStore()
    log_event(f"START: Route A (realtime) CDP enabled, graceful restart every {restart_hours}h")
    try:
        while True:
            cycle_start = time.monotonic()
            async with async_playwright() as pw:
                kwargs = build_launch_kwargs(enable_cdp=True)
                ctx = await pw.chromium.launch_persistent_context(**kwargs)
                try:
                    page = await open_douyin_page(ctx, DEFAULT_IDLE_URL)
                    while (time.monotonic() - cycle_start) < restart_hours * 3600:
                        logged_in = await _is_logged_in(ctx)
                        last_draft = None
                        if logged_in and whitelist.is_configured:
                            try:
                                snapshot = await page.evaluate(_INSPECT_IM_JS)
                                floor = store.floor_ts()
                                for raw_msg in snapshot.get("messages") or []:
                                    intake = extract_share_intake(raw_msg, whitelist, floor_ts=floor)
                                    if not intake or store.is_seen(intake["key"]):
                                        continue
                                    draft_id = _post_to_miso(intake)
                                    store.mark_delivered(intake, draft_id)
                                    last_draft = draft_id
                                    log_event(f"CAPTURED: msg={intake['msg_id']} -> {draft_id}")
                            except Exception as exc:
                                log_event(f"WARN: poll warning: {exc}")
                        write_status({
                            "receiver_state": "active" if logged_in else "needs_login",
                            "mode": "realtime",
                            "last_receive_check_at": now_iso(),
                            "last_draft_id": last_draft,
                            "whitelist_count": len(whitelist.raw),
                        })
                        await asyncio.sleep(15.0)
                finally:
                    await ctx.close()
            log_event("RESTART: scheduled graceful Chromium restart to reclaim SPA memory")
            await asyncio.sleep(2.0)
    finally:
        store.close()


async def run_login_session() -> None:
    """Open Chromium on loopback CDP so user can scan QR locally or via Miso Web Console."""
    try:
        from playwright.async_api import async_playwright
    except ImportError as exc:
        raise RuntimeError("请先安装 Playwright：`pip install playwright && playwright install chromium`") from exc

    # On desktop, prefer visible window unless user explicitly set MISO_DOUYIN_HEADLESS=1
    headless_env = os.environ.get("MISO_DOUYIN_HEADLESS", "").strip()
    headless = (headless_env == "1") if headless_env else (os.name != "nt" and not os.environ.get("DISPLAY"))
    print(
        f"[Miso Douyin] Starting login browser (headless={headless}). "
        "Scan QR in the window or open Miso Web UI -> 系统体检 -> 抖音接收台.",
        flush=True,
    )
    async with async_playwright() as pw:
        kwargs = build_launch_kwargs(headless=headless, enable_cdp=True)
        ctx = await pw.chromium.launch_persistent_context(**kwargs)
        try:
            await open_douyin_page(ctx, DEFAULT_IDLE_URL)
            for _ in range(300):
                if await _is_logged_in(ctx):
                    write_status({
                        "receiver_state": "active",
                        "mode": os.environ.get("MISO_DOUYIN_MODE", "interval"),
                        "last_receive_check_at": now_iso(),
                    })
                    print("[Miso Douyin] 登录成功！Cookie 已持久化保存。", flush=True)
                    await asyncio.sleep(2.0)
                    return
                await asyncio.sleep(1.0)
            print("[Miso Douyin] 等待登录超时（5 分钟）。", flush=True)
        finally:
            await ctx.close()
