#!/usr/bin/env python3
"""Memory-hardened Playwright persistent browser launcher for Miso Douyin collector.

Key production lessons encoded here (measured on a 2C8G Linux server):
1. Park on `/user/self` instead of the home feed so Douyin does not autoplay 1080p streams.
2. Abort heavy video CDN streams (`douyinvod`, `zjcdn`, `bytevcloudcdn`, `.m4s`, `.flv`)
   while NEVER blocking login QR, CAPTCHA/verifycenter, or Web IM WebSockets.
3. Keep Chromium loopback-CDP-only (`127.0.0.1:9223`) so Miso's Web Console can relay QR/slider.
4. Cap V8 heap (`--js-flags=--max-old-space-size=512`) and disable GPU compositing.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

APP_ROOT = Path(__file__).resolve().parent.parent
DATA_ROOT = Path(os.environ.get("MISO_DATA_ROOT", APP_ROOT / "data"))
DEFAULT_PROFILE_DIR = DATA_ROOT / "douyin" / "profile"
DEFAULT_IDLE_URL = "https://www.douyin.com/user/self"

DESKTOP_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

# Targeted video-stream CDN abort patterns (safe: never touches login/QR/CAPTCHA/IM SDK)
VIDEO_BLOCK_RE = re.compile(
    r"(?:"
    r"v\d+-[a-z0-9-]*\.douyinvod\.com"
    r"|douyinvod\.com/.*(?:video|aweme|stream)"
    r"|bytevcloudcdn\.com/.*(?:video|stream)"
    r"|zjcdn\.com/.*\.(?:mp4|m4s|flv)"
    r"|amemv\.com/aweme/v1/play"
    r"|\.(?:m4s|flv|m3u8)(?:\?|$)"
    r")",
    re.IGNORECASE,
)

# Never block these critical hosts/paths even if a URL matches a broad pattern
ALLOW_RE = re.compile(
    r"(?:verifycenter|captcha|secsdk|passport|qrcode|qr_code|im\.snssdk|frontier|websocket)",
    re.IGNORECASE,
)


def parse_cdp_port(cdp_url: str | None = None) -> int:
    raw = (cdp_url or os.environ.get("MISO_DOUYIN_CDP_URL") or "http://127.0.0.1:9223").strip()
    parsed = urlparse(raw)
    if (parsed.hostname or "127.0.0.1").lower() not in ("127.0.0.1", "localhost", "::1"):
        raise RuntimeError("MISO_DOUYIN_CDP_URL must point to loopback (127.0.0.1 / localhost)")
    return int(parsed.port or 9223)


def profile_dir() -> Path:
    raw = os.environ.get("MISO_DOUYIN_PROFILE_DIR", "").strip()
    p = Path(raw) if raw else DEFAULT_PROFILE_DIR
    p.mkdir(parents=True, exist_ok=True)
    return p


def build_launch_kwargs(*, headless: bool | None = None, enable_cdp: bool = True) -> dict[str, Any]:
    if headless is None:
        raw = os.environ.get("MISO_DOUYIN_HEADLESS", "1").strip().lower()
        headless = raw not in ("0", "false", "no", "off")
    args = [
        "--disable-blink-features=AutomationControlled",
        "--disable-gpu",
        "--disable-dev-shm-usage",
        "--autoplay-policy=user-gesture-required",
        "--js-flags=--max-old-space-size=512",
        "--mute-audio",
        "--no-first-run",
        "--no-default-browser-check",
    ]
    if enable_cdp:
        port = parse_cdp_port()
        args.extend([
            "--remote-debugging-address=127.0.0.1",
            f"--remote-debugging-port={port}",
        ])
    proxy_raw = os.environ.get("MISO_DOUYIN_PROXY", "").strip()
    kwargs: dict[str, Any] = {
        "user_data_dir": str(profile_dir()),
        "headless": headless,
        "args": args,
        "user_agent": DESKTOP_UA,
        "locale": "zh-CN",
        "timezone_id": "Asia/Shanghai",
        "viewport": {"width": 1360, "height": 900},
    }
    if proxy_raw:
        kwargs["proxy"] = {"server": proxy_raw}
    return kwargs


async def install_video_blocker(context) -> None:
    """Abort heavy Douyin video CDN streams while preserving login/QR/CAPTCHA/IM SDK."""

    async def _route_handler(route) -> None:
        req = route.request
        url = req.url or ""
        if ALLOW_RE.search(url):
            await route.continue_()
            return
        if req.resource_type == "media" or VIDEO_BLOCK_RE.search(url):
            await route.abort()
            return
        await route.continue_()

    await context.route("**/*", _route_handler)


async def open_douyin_page(context, url: str = DEFAULT_IDLE_URL):
    await context.add_init_script(
        """
        Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
        Object.defineProperty(navigator, 'languages', {get: () => ['zh-CN', 'zh']});
        """
    )
    await install_video_blocker(context)
    page = context.pages[0] if context.pages else await context.new_page()
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=45_000)
    except Exception:
        pass
    return page
