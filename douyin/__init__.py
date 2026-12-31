"""Optional self-contained Douyin DM collector for Miso.

Supports:
- Route B (`interval`, default): 0 MB / 0% CPU idle; wakes periodically to scan whitelisted DMs.
- Route A (`realtime`): Persistent Chromium on `/user/self` with video-CDN blocking & periodic graceful restart.
- Strict fail-closed sender whitelist (`MISO_DOUYIN_ALLOWED_SENDERS`).
"""
from __future__ import annotations

from .collector import WhitelistPolicy, extract_share_intake

__all__ = ["WhitelistPolicy", "extract_share_intake"]
