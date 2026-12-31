#!/usr/bin/env python3
"""Two-level in-place Douyin browser login & live CDP relay for Miso.

Zero external dependencies (pure Python 3 stdlib).
Connects strictly to loopback Chromium CDP (default http://127.0.0.1:9223):
- Level 1 (95% normal login): status inspection, crisp QR crop screenshot, QR refresh.
- Level 2 (5% slider/captcha/SMS): live Page.startScreencast SSE relay + Input.dispatchMouseEvent /
  Input.insertText / Input.dispatchKeyEvent forwarding, auto-stopping on disconnect or login.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import socket
import struct
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

DEFAULT_CDP_URL = "http://127.0.0.1:9223"
_APP_ROOT = Path(__file__).resolve().parent
_DATA_ROOT = Path(os.environ.get("MISO_DATA_ROOT", _APP_ROOT / "data"))
DEFAULT_STATUS_FILE = str(_DATA_ROOT / "douyin" / "bridge-status.json")
ALLOWED_CDP_HOSTS = {"127.0.0.1", "localhost", "::1"}
MAX_STREAM_SECONDS = 300.0
WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

KEY_MAP: dict[str, dict[str, Any]] = {
    "Enter": {"key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13, "nativeVirtualKeyCode": 13, "text": "\r"},
    "Backspace": {"key": "Backspace", "code": "Backspace", "windowsVirtualKeyCode": 8, "nativeVirtualKeyCode": 8},
    "Escape": {"key": "Escape", "code": "Escape", "windowsVirtualKeyCode": 27, "nativeVirtualKeyCode": 27},
    "Tab": {"key": "Tab", "code": "Tab", "windowsVirtualKeyCode": 9, "nativeVirtualKeyCode": 9},
    "ArrowLeft": {"key": "ArrowLeft", "code": "ArrowLeft", "windowsVirtualKeyCode": 37, "nativeVirtualKeyCode": 37},
    "ArrowRight": {"key": "ArrowRight", "code": "ArrowRight", "windowsVirtualKeyCode": 39, "nativeVirtualKeyCode": 39},
    "Delete": {"key": "Delete", "code": "Delete", "windowsVirtualKeyCode": 46, "nativeVirtualKeyCode": 46},
}


class CDPError(RuntimeError):
    pass


def _cdp_base_url() -> str:
    raw = (os.environ.get("MISO_DOUYIN_CDP_URL") or DEFAULT_CDP_URL).strip().rstrip("/")
    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https") or (parsed.hostname or "").lower() not in ALLOWED_CDP_HOSTS:
        raise CDPError("CDP 仅允许连接本机回环地址 (127.0.0.1 / localhost)")
    return raw


def _status_file_path() -> Path:
    raw = (os.environ.get("MISO_DOUYIN_STATUS_FILE") or DEFAULT_STATUS_FILE).strip()
    return Path(raw)


def _read_bridge_status() -> dict[str, Any]:
    p = _status_file_path()
    try:
        if p.is_file():
            data = json.loads(p.read_text(encoding="utf-8", errors="ignore"))
            if isinstance(data, dict):
                return data
    except Exception:
        pass
    return {}


def _list_targets(timeout: float = 3.0) -> list[dict[str, Any]]:
    base = _cdp_base_url()
    req = urllib.request.Request(f"{base}/json/list", headers={"Accept": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="replace"))
        return data if isinstance(data, list) else []


def _pick_douyin_target() -> tuple[dict[str, Any] | None, bool]:
    targets = _list_targets()
    has_verify_iframe = any(
        t.get("type") == "iframe"
        and any(k in (t.get("url") or "").lower() for k in ("verifycenter", "captcha", "secsdk"))
        for t in targets
    )
    pages = [t for t in targets if t.get("type") == "page" and t.get("webSocketDebuggerUrl")]
    for t in pages:
        if "douyin.com" in (t.get("url") or "").lower():
            return t, has_verify_iframe
    return (pages[0] if pages else None), has_verify_iframe


class _CDPClient:
    """Minimal pure-stdlib RFC 6455 WebSocket client for loopback Chromium CDP."""

    def __init__(self, ws_url: str, timeout: float = 6.0):
        parsed = urlparse(ws_url)
        host = parsed.hostname or "127.0.0.1"
        if host.lower() not in ALLOWED_CDP_HOSTS:
            raise CDPError("Refusing non-loopback CDP WebSocket")
        port = parsed.port or (443 if parsed.scheme == "wss" else 80)
        path = parsed.path or "/"
        if parsed.query:
            path += "?" + parsed.query

        self._sock = socket.create_connection((host, port), timeout=timeout)
        self._sock.settimeout(timeout)
        self._buf = bytearray()
        self._next_id = 1
        self._pending_events: list[dict[str, Any]] = []
        self._closed = False
        self._handshake(host, port, path)

    def _handshake(self, host: str, port: int, path: str) -> None:
        key = base64.b64encode(secrets.token_bytes(16)).decode("ascii")
        req = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n\r\n"
        ).encode("ascii")
        self._sock.sendall(req)
        while b"\r\n\r\n" not in self._buf:
            chunk = self._sock.recv(4096)
            if not chunk:
                raise CDPError("CDP WebSocket handshake closed")
            self._buf.extend(chunk)
        sep = self._buf.index(b"\r\n\r\n")
        header_block = bytes(self._buf[:sep]).decode("latin1", errors="replace")
        del self._buf[: sep + 4]
        status_line = header_block.splitlines()[0] if header_block else ""
        if "101" not in status_line:
            raise CDPError(f"CDP handshake failed: {status_line[:80]}")
        expected_accept = base64.b64encode(hashlib.sha1((key + WS_GUID).encode("ascii")).digest()).decode("ascii")
        if expected_accept not in header_block:
            raise CDPError("CDP handshake accept mismatch")

    def _recv_exact(self, n: int) -> bytes:
        while len(self._buf) < n:
            chunk = self._sock.recv(max(4096, n - len(self._buf)))
            if not chunk:
                raise EOFError("CDP socket closed")
            self._buf.extend(chunk)
        out = bytes(self._buf[:n])
        del self._buf[:n]
        return out

    def _send_frame(self, opcode: int, payload: bytes) -> None:
        header = bytearray([0x80 | (opcode & 0x0F)])
        length = len(payload)
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", length))
        mask = secrets.token_bytes(4)
        header.extend(mask)
        masked = bytes(b ^ mask[i & 3] for i, b in enumerate(payload))
        self._sock.sendall(bytes(header) + masked)

    def _recv_text_frame(self, timeout: float | None = None) -> str | None:
        if timeout is not None:
            self._sock.settimeout(timeout)
        fragments: list[bytes] = []
        while True:
            try:
                head = self._recv_exact(2)
            except socket.timeout:
                if not fragments:
                    return None
                raise
            fin = bool(head[0] & 0x80)
            opcode = head[0] & 0x0F
            masked = bool(head[1] & 0x80)
            length = head[1] & 0x7F
            if length == 126:
                length = struct.unpack("!H", self._recv_exact(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", self._recv_exact(8))[0]
            mask = self._recv_exact(4) if masked else None
            data = self._recv_exact(length) if length else b""
            if mask:
                data = bytes(b ^ mask[i & 3] for i, b in enumerate(data))
            if opcode == 0x8:  # CLOSE
                self.close()
                raise EOFError("CDP closed by browser")
            if opcode == 0x9:  # PING
                self._send_frame(0xA, data)
                continue
            if opcode == 0xA:  # PONG
                continue
            if opcode in (0x1, 0x2, 0x0):
                fragments.append(data)
                if fin:
                    return b"".join(fragments).decode("utf-8", errors="replace")

    def send_nowait(self, method: str, params: dict[str, Any] | None = None) -> int:
        msg_id = self._next_id
        self._next_id += 1
        body: dict[str, Any] = {"id": msg_id, "method": method}
        if params:
            body["params"] = params
        self._send_frame(0x1, json.dumps(body, ensure_ascii=False).encode("utf-8"))
        return msg_id

    def call(self, method: str, params: dict[str, Any] | None = None, timeout: float = 8.0) -> dict[str, Any]:
        msg_id = self.send_nowait(method, params)
        deadline = time.monotonic() + timeout
        while True:
            rem = deadline - time.monotonic()
            if rem <= 0:
                raise CDPError(f"CDP call timeout: {method}")
            txt = self._recv_text_frame(timeout=min(rem, 2.0))
            if txt is None:
                continue
            msg = json.loads(txt)
            if msg.get("id") == msg_id:
                if "error" in msg:
                    raise CDPError(f"CDP {method} error: {msg['error']}")
                return msg.get("result") or {}
            if "method" in msg:
                self._pending_events.append(msg)

    def next_event(self, timeout: float = 1.0) -> dict[str, Any] | None:
        if self._pending_events:
            return self._pending_events.pop(0)
        txt = self._recv_text_frame(timeout=timeout)
        if txt is None:
            return None
        msg = json.loads(txt)
        return msg if "method" in msg else None

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self._sock.close()
        except Exception:
            pass


_DOM_PROBE_JS = r"""(() => {
  const vw = window.innerWidth || 1360;
  const vh = window.innerHeight || 900;
  const bodyText = (document.body && document.body.innerText ? document.body.innerText : '').slice(0, 6000);
  const vis = (el) => {
    if (!el) return null;
    const st = getComputedStyle(el);
    if (st.display === 'none' || st.visibility === 'hidden' || parseFloat(st.opacity || '1') < 0.05) return null;
    const r = el.getBoundingClientRect();
    if (r.width < 20 || r.height < 20) return null;
    if (r.right < 0 || r.bottom < 0 || r.left > vw || r.top > vh) return null;
    return r;
  };
  let qrRect = null;
  let bestScore = -1;
  const candidates = Array.from(document.querySelectorAll('img, canvas'));
  for (const el of candidates) {
    const r = vis(el);
    if (!r) continue;
    const w = r.width, h = r.height;
    const ratio = w / h;
    if (w < 105 || w > 360 || h < 105 || h > 360 || ratio < 0.85 || ratio > 1.18) continue;
    const cls = ((el.className || '') + ' ' + (el.parentElement?.className || '') + ' ' + (el.closest('[class*="login"],[class*="qr"],[class*="QR"],[class*="scan"],[id*="login"],[role="dialog"]')?.className || '')).toLowerCase();
    const src = (el.getAttribute && (el.getAttribute('src') || '')) || '';
    const alt = (el.getAttribute && (el.getAttribute('alt') || '')) || '';
    let score = 0;
    if (/qr|scan|code|login/.test(cls) || /二维|扫码|qr/i.test(alt)) score += 6;
    if (src.startsWith('data:image/')) score += 4;
    if (/qrcode|qr_code|passport/i.test(src)) score += 5;
    if (el.closest('[class*="login"],[id*="login"],[role="dialog"],[class*="modal"],[class*="Modal"]')) score += 5;
    if (score >= 6 && score > bestScore) {
      bestScore = score;
      qrRect = { x: Math.round(r.left), y: Math.round(r.top), width: Math.round(w), height: Math.round(h) };
    }
  }
  const hasQrText = /扫码登录|打开抖音.*扫一扫|二维码已失效|手机扫码/.test(bodyText);
  let hasCaptcha = false;
  for (const sel of ['iframe[src*="verify"]', 'iframe[src*="captcha"]', 'iframe[src*="secsdk"]', '[class*="captcha_verify"]', '[id*="captcha"]', '[class*="secsdk-captcha"]']) {
    for (const el of document.querySelectorAll(sel)) {
      const r = vis(el);
      if (r && r.width >= 120 && r.height >= 120) { hasCaptcha = true; break; }
    }
    if (hasCaptcha) break;
  }
  let hasSms = false;
  for (const el of document.querySelectorAll('input')) {
    const r = vis(el);
    if (!r) continue;
    const ph = ((el.placeholder || '') + ' ' + (el.getAttribute('aria-label') || '') + ' ' + (el.name || '')).toLowerCase();
    if (/验证码|短信|code|sms/.test(ph)) { hasSms = true; break; }
  }
  const hasLoginModal = Boolean(qrRect) || hasQrText || Boolean(document.querySelector('[class*="login-guide"], [id*="login-full-panel"], [class*="web-login"]'));
  return {
    viewport: { width: vw, height: vh },
    dpr: window.devicePixelRatio || 1,
    url: location.href,
    title: document.title,
    qr: qrRect,
    has_qr: Boolean(qrRect),
    has_login_modal: hasLoginModal,
    has_captcha: hasCaptcha,
    has_sms: hasSms && !hasLoginModal,
    qr_expired: /二维码已失效|二维码过期|点击刷新/.test(bodyText),
  };
})()"""

_AUTH_COOKIE_NAMES = frozenset({
    "sessionid",
    "sessionid_ss",
    "sid_tt",
    "uid_tt",
    "uid_tt_ss",
})

_REFRESH_QR_JS = r"""(() => {
  const clickText = (re) => {
    const els = Array.from(document.querySelectorAll('button, a, div, span'));
    for (const el of els) {
      const t = (el.innerText || '').trim();
      if (!t || t.length > 24 || !re.test(t)) continue;
      const r = el.getBoundingClientRect();
      if (r.width >= 20 && r.height >= 16 && r.width <= 320 && r.height <= 120) {
        el.click();
        return t;
      }
    }
    return null;
  };
  let clicked = clickText(/点击刷新|刷新二维码|重新获取/);
  if (!clicked) {
    for (const sel of ['[data-e2e="login-button"]', 'button[class*="login"]', '#login-button']) {
      const btn = document.querySelector(sel);
      if (btn) {
        const r = btn.getBoundingClientRect();
        if (r.width >= 20 && r.height >= 16) {
          btn.click();
          clicked = (btn.innerText || sel).trim().slice(0, 24);
          break;
        }
      }
    }
  }
  if (!clicked) clicked = clickText(/^登录$|^立即登录$|^扫码登录$/);
  return { clicked };
})()"""


def _eval_js(cdp: _CDPClient, expr: str, timeout: float = 5.0) -> Any:
    res = cdp.call("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": False}, timeout=timeout)
    return (res.get("result") or {}).get("value")


def get_status() -> dict[str, Any]:
    bridge = _read_bridge_status()
    receiver_state = str(bridge.get("receiver_state") or "unknown")
    base_info: dict[str, Any] = {
        "ok": True,
        "cdp_reachable": False,
        "logged_in": receiver_state == "active",
        "state": "unknown",
        "receiver_state": receiver_state,
        "last_receive_check_at": bridge.get("last_receive_check_at"),
        "last_draft_id": bridge.get("last_draft_id"),
        "has_qr": False,
        "has_captcha": False,
        "has_sms": False,
        "has_login_modal": False,
        "qr_expired": False,
        "viewport": {"width": 1360, "height": 900},
        "url": "",
        "title": "",
        "checked_at": time.time(),
    }
    try:
        target, _has_verify_iframe = _pick_douyin_target()
        if not target:
            base_info["state"] = "no_browser_tab"
            return base_info
        base_info["cdp_reachable"] = True
        base_info["url"] = target.get("url") or ""
        base_info["title"] = target.get("title") or ""
        cdp = _CDPClient(target["webSocketDebuggerUrl"], timeout=5.0)
        has_session_cookie: bool | None = None
        try:
            probe = _eval_js(cdp, _DOM_PROBE_JS, timeout=5.0) or {}
            try:
                ck_res = cdp.call(
                    "Network.getCookies",
                    {"urls": ["https://www.douyin.com", "https://sso.douyin.com"]},
                    timeout=4.0,
                )
                cookies = ck_res.get("cookies") or []
                has_session_cookie = any(
                    (c.get("name") in _AUTH_COOKIE_NAMES) and bool(str(c.get("value") or "").strip())
                    for c in cookies
                )
            except Exception:
                has_session_cookie = None
        finally:
            cdp.close()
        if isinstance(probe, dict):
            base_info["viewport"] = probe.get("viewport") or base_info["viewport"]
            base_info["url"] = probe.get("url") or base_info["url"]
            base_info["title"] = probe.get("title") or base_info["title"]
            base_info["has_qr"] = bool(probe.get("has_qr"))
            base_info["has_login_modal"] = bool(probe.get("has_login_modal"))
            base_info["has_captcha"] = bool(probe.get("has_captcha"))
            base_info["has_sms"] = bool(probe.get("has_sms"))
            base_info["qr_expired"] = bool(probe.get("qr_expired"))
        base_info["has_session_cookie"] = has_session_cookie

        # Determine high-level state clearly (cookie ground truth overrides stale bridge-status.json)
        if base_info["has_captcha"] or base_info["has_sms"]:
            base_info["logged_in"] = False
            base_info["state"] = "needs_verify"
        elif has_session_cookie is False:
            base_info["logged_in"] = False
            base_info["state"] = "needs_qr" if (base_info["has_qr"] or base_info["has_login_modal"]) else "needs_login"
        elif base_info["has_qr"] or (base_info["has_login_modal"] and receiver_state != "active" and not has_session_cookie):
            base_info["logged_in"] = False
            base_info["state"] = "needs_qr"
        elif has_session_cookie is True or receiver_state == "active" or (not base_info["has_login_modal"] and "douyin.com" in base_info["url"]):
            base_info["logged_in"] = True
            base_info["state"] = "logged_in"
        else:
            base_info["logged_in"] = False
            base_info["state"] = "needs_login"
        return base_info
    except Exception as exc:
        base_info["ok"] = False
        base_info["state"] = "cdp_unreachable"
        base_info["error"] = f"{type(exc).__name__}: {str(exc)[:180]}"
        return base_info


def capture_qr(full: bool = False) -> tuple[bytes, str, dict[str, Any]]:
    target, _ = _pick_douyin_target()
    if not target:
        raise CDPError("未找到运行中的抖音浏览器标签页")
    cdp = _CDPClient(target["webSocketDebuggerUrl"], timeout=6.0)
    try:
        probe = _eval_js(cdp, _DOM_PROBE_JS, timeout=5.0) or {}
        vp = probe.get("viewport") or {"width": 1360, "height": 900}
        qr = probe.get("qr") if isinstance(probe, dict) else None
        if not full and isinstance(qr, dict) and qr.get("width", 0) >= 100:
            pad = 16
            x = max(0, int(qr["x"]) - pad)
            y = max(0, int(qr["y"]) - pad)
            w = min(int(vp["width"]) - x, int(qr["width"]) + pad * 2)
            h = min(int(vp["height"]) - y, int(qr["height"]) + pad * 2)
            res = cdp.call(
                "Page.captureScreenshot",
                {"format": "png", "clip": {"x": x, "y": y, "width": w, "height": h, "scale": 1}},
                timeout=8.0,
            )
            return base64.b64decode(res["data"]), "image/png", {"cropped": True, "qr": qr, "viewport": vp}
        res = cdp.call("Page.captureScreenshot", {"format": "jpeg", "quality": 82}, timeout=8.0)
        return base64.b64decode(res["data"]), "image/jpeg", {"cropped": False, "qr": None, "viewport": vp}
    finally:
        cdp.close()


def refresh_qr() -> dict[str, Any]:
    target, _ = _pick_douyin_target()
    if not target:
        raise CDPError("未找到运行中的抖音浏览器标签页")
    cdp = _CDPClient(target["webSocketDebuggerUrl"], timeout=6.0)
    try:
        res = _eval_js(cdp, _REFRESH_QR_JS, timeout=5.0) or {}
        return {"ok": True, "clicked": res.get("clicked")}
    finally:
        cdp.close()


def logout() -> dict[str, Any]:
    """Clear Douyin login cookies & web storage in-place via CDP and prompt fresh QR login."""
    with _INPUT_LOCK:
        _reset_input_cdp()
    target, _ = _pick_douyin_target()
    if not target:
        raise CDPError("未找到运行中的抖音浏览器标签页")
    cdp = _CDPClient(target["webSocketDebuggerUrl"], timeout=8.0)
    clicked_login = None
    try:
        cdp.call("Network.clearBrowserCookies", {}, timeout=5.0)
        for origin in ("https://www.douyin.com", "https://sso.douyin.com"):
            try:
                cdp.call(
                    "Storage.clearDataForOrigin",
                    {"origin": origin, "storageTypes": "cookies,local_storage,indexeddb,cache_storage"},
                    timeout=4.0,
                )
            except Exception:
                pass
        try:
            _eval_js(cdp, "(() => { try { localStorage.clear(); sessionStorage.clear(); } catch(e) {} return true; })()", timeout=4.0)
        except Exception:
            pass
        cdp.call("Page.reload", {"ignoreCache": True}, timeout=8.0)
        # Wait briefly for reload and auto-pop login QR modal if not already visible
        time.sleep(1.5)
        for _ in range(3):
            try:
                probe = _eval_js(cdp, _DOM_PROBE_JS, timeout=4.0) or {}
            except Exception:
                probe = {}
            if isinstance(probe, dict) and (probe.get("has_qr") or probe.get("has_login_modal")):
                break
            try:
                click_res = _eval_js(cdp, _REFRESH_QR_JS, timeout=4.0) or {}
                if isinstance(click_res, dict) and click_res.get("clicked"):
                    clicked_login = click_res.get("clicked")
                    time.sleep(1.0)
                    break
            except Exception:
                pass
            time.sleep(0.6)
    finally:
        cdp.close()
    return {"ok": True, "logged_out": True, "clicked_login": clicked_login, "status": get_status()}


# ---- Single-active screencast stream coordination ----
_STREAM_LOCK = threading.Lock()
_ACTIVE_STREAM_STOP: threading.Event | None = None


def stream_screencast(emit: Callable[[dict[str, Any]], None], stop_event: threading.Event) -> None:
    """Stream live CDP Page.startScreencast JPEG frames via callback `emit(payload)`."""
    global _ACTIVE_STREAM_STOP
    with _STREAM_LOCK:
        if _ACTIVE_STREAM_STOP is not None:
            _ACTIVE_STREAM_STOP.set()
        _ACTIVE_STREAM_STOP = stop_event

    target, _ = _pick_douyin_target()
    if not target:
        emit({"type": "error", "message": "未找到运行中的抖音浏览器标签页"})
        return

    cdp = _CDPClient(target["webSocketDebuggerUrl"], timeout=6.0)
    started_at = time.monotonic()
    last_ping = started_at
    try:
        try:
            cdp.call("Page.bringToFront", {}, timeout=3.0)
        except Exception:
            pass
        probe = _eval_js(cdp, _DOM_PROBE_JS, timeout=4.0) or {}
        vp = probe.get("viewport") or {"width": 1360, "height": 900}
        dpr = float(probe.get("dpr") or 1.0)
        if dpr <= 0.25 or dpr > 6.0:
            dpr = 1.0
        vw, vh = int(vp.get("width") or 1360), int(vp.get("height") or 900)

        # Immediately send 1 crisp initial frame so canvas paints at t=0ms even on static pages
        init_shot = cdp.call("Page.captureScreenshot", {"format": "jpeg", "quality": 58}, timeout=8.0)
        emit({"type": "frame", "jpeg": init_shot["data"], "vw": vw, "vh": vh})

        cdp.call(
            "Page.startScreencast",
            {"format": "jpeg", "quality": 52, "maxWidth": 960, "maxHeight": 660, "everyNthFrame": 1},
            timeout=6.0,
        )
        while not stop_event.is_set():
            now = time.monotonic()
            if now - started_at > MAX_STREAM_SECONDS:
                emit({"type": "timeout", "message": "实时画面已达 5 分钟安全时长，自动停止推流"})
                break
            try:
                evt = cdp.next_event(timeout=1.0)
            except (EOFError, OSError):
                emit({"type": "error", "message": "浏览器连接已断开"})
                break
            if evt and evt.get("method") == "Page.screencastFrame":
                params = evt.get("params") or {}
                sid = params.get("sessionId")
                if sid is not None:
                    try:
                        cdp.send_nowait("Page.screencastFrameAck", {"sessionId": sid})
                    except Exception:
                        break
                # Always emit CSS viewport dimensions (matching Input.dispatchMouseEvent coordinate space)
                emit({"type": "frame", "jpeg": params.get("data", ""), "vw": vw, "vh": vh})
                last_ping = now
            elif now - last_ping >= 8.0:
                emit({"type": "ping"})
                last_ping = now
    finally:
        try:
            cdp.call("Page.stopScreencast", {}, timeout=2.0)
        except Exception:
            pass
        cdp.close()
        with _STREAM_LOCK:
            if _ACTIVE_STREAM_STOP is stop_event:
                _ACTIVE_STREAM_STOP = None


# ---- Low-latency persistent input relay ----
_INPUT_LOCK = threading.Lock()
_INPUT_CDP: _CDPClient | None = None
_INPUT_TARGET_ID: str | None = None
_INPUT_LAST_USED: float = 0.0


def _get_input_cdp() -> _CDPClient:
    global _INPUT_CDP, _INPUT_TARGET_ID, _INPUT_LAST_USED
    now = time.monotonic()
    if _INPUT_CDP is not None and (now - _INPUT_LAST_USED > 55.0):
        _INPUT_CDP.close()
        _INPUT_CDP = None
    if _INPUT_CDP is None:
        target, _ = _pick_douyin_target()
        if not target:
            raise CDPError("未找到运行中的抖音浏览器标签页")
        _INPUT_CDP = _CDPClient(target["webSocketDebuggerUrl"], timeout=5.0)
        _INPUT_TARGET_ID = target.get("id")
        try:
            _INPUT_CDP.call("Page.bringToFront", {}, timeout=3.0)
        except Exception:
            pass
    _INPUT_LAST_USED = now
    return _INPUT_CDP


def _reset_input_cdp() -> None:
    global _INPUT_CDP, _INPUT_TARGET_ID
    if _INPUT_CDP is not None:
        _INPUT_CDP.close()
    _INPUT_CDP = None
    _INPUT_TARGET_ID = None


def dispatch_input(events: list[dict[str, Any]]) -> dict[str, Any]:
    if not isinstance(events, list) or not events:
        raise CDPError("缺少输入事件")
    events = events[:80]
    with _INPUT_LOCK:
        for attempt in range(2):
            try:
                cdp = _get_input_cdp()
                valid = [ev for ev in events if isinstance(ev, dict)]
                last_idx = len(valid) - 1
                handled = 0
                for idx, ev in enumerate(valid):
                    etype = str(ev.get("type") or "")
                    if etype in ("mousePressed", "mouseMoved", "mouseReleased"):
                        x = max(0.0, min(4000.0, float(ev.get("x", 0))))
                        y = max(0.0, min(4000.0, float(ev.get("y", 0))))
                        params: dict[str, Any] = {"type": etype, "x": x, "y": y}
                        if etype in ("mousePressed", "mouseReleased"):
                            params["button"] = str(ev.get("button") or "left")
                            params["clickCount"] = max(1, min(3, int(ev.get("clickCount") or 1)))
                            params["buttons"] = 1 if etype == "mousePressed" else 0
                        else:
                            params["buttons"] = 1 if ev.get("buttons") else 0
                            if ev.get("buttons"):
                                params["button"] = "left"
                        # Pipeline intermediate mouseMoved events without blocking;
                        # sync on the final event (or press/release) to drain replies in 1 RTT.
                        if etype == "mouseMoved" and idx < last_idx:
                            cdp.send_nowait("Input.dispatchMouseEvent", params)
                        else:
                            cdp.call("Input.dispatchMouseEvent", params, timeout=4.0)
                        handled += 1
                    elif etype == "mouseWheel":
                        x = max(0.0, min(4000.0, float(ev.get("x", 0))))
                        y = max(0.0, min(4000.0, float(ev.get("y", 0))))
                        dx = max(-2000.0, min(2000.0, float(ev.get("deltaX", 0))))
                        dy = max(-2000.0, min(2000.0, float(ev.get("deltaY", 0))))
                        cdp.call("Input.dispatchMouseEvent", {"type": "mouseWheel", "x": x, "y": y, "deltaX": dx, "deltaY": dy}, timeout=4.0)
                        handled += 1
                    elif etype == "insertText":
                        text = str(ev.get("text") or "")[:120]
                        if text:
                            cdp.call("Input.insertText", {"text": text}, timeout=4.0)
                            handled += 1
                    elif etype == "keyPress":
                        k = str(ev.get("key") or "")
                        spec = KEY_MAP.get(k)
                        if spec:
                            cdp.call("Input.dispatchKeyEvent", {"type": "keyDown", **spec}, timeout=4.0)
                            cdp.call("Input.dispatchKeyEvent", {"type": "keyUp", **{kk: vv for kk, vv in spec.items() if kk != "text"}}, timeout=4.0)
                            handled += 1
                    elif etype == "reload":
                        cdp.call("Page.reload", {"ignoreCache": False}, timeout=6.0)
                        handled += 1
                return {"ok": True, "handled": handled}
            except (EOFError, OSError, CDPError):
                _reset_input_cdp()
                if attempt == 1:
                    raise
    return {"ok": True, "handled": 0}
