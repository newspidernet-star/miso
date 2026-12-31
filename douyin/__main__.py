#!/usr/bin/env python3
"""CLI entrypoint for Miso's optional Douyin collector (`python -m douyin ...`)."""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parent.parent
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

from douyin.collector import (  # noqa: E402
    DEFAULT_LOG_PATH,
    WhitelistPolicy,
    run_interval_loop,
    run_login_session,
    run_realtime_loop,
    scan_once,
    status_file_path,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Miso optional Douyin DM collector")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("login", help="Launch Chromium for QR login (persists cookies locally)")
    sub.add_parser("list-chats", help="List recent DM senders so you can pick whitelist entries")
    sub.add_parser("status", help="Show collector status, log path, and sender whitelist")

    p_bf = sub.add_parser("backfill", help="Scan and backfill missed whitelisted forwards from the last N hours")
    p_bf.add_argument("--hours", type=float, default=24.0, help="Lookback window in hours (default: 24)")

    p_logs = sub.add_parser("logs", help="Print the last N lines of data/logs/douyin.log")
    p_logs.add_argument("-n", "--lines", type=int, default=40)

    p_run = sub.add_parser("run", help="Run the collector (interval or realtime mode)")
    p_run.add_argument("--mode", choices=["interval", "realtime"], default="")
    p_run.add_argument("--once", action="store_true", help="Run a single scan and exit (Route B)")

    args = parser.parse_args()

    if args.command == "status":
        wl = WhitelistPolicy.from_env_and_file()
        st_path = status_file_path()
        st = json.loads(st_path.read_text(encoding="utf-8")) if st_path.is_file() else {}
        print(json.dumps({
            "enabled": os.environ.get("MISO_ENABLE_DOUYIN", "0") in ("1", "true", "yes"),
            "mode": os.environ.get("MISO_DOUYIN_MODE", "interval"),
            "whitelist_configured": wl.is_configured,
            "allowed_senders": wl.raw,
            "status_file": str(st_path),
            "log_file": str(DEFAULT_LOG_PATH),
            "status": st,
        }, ensure_ascii=False, indent=2))
        return

    if args.command == "logs":
        if not DEFAULT_LOG_PATH.is_file():
            print(f"No log file yet at {DEFAULT_LOG_PATH}")
            return
        lines = DEFAULT_LOG_PATH.read_text(encoding="utf-8", errors="replace").splitlines()
        print("\n".join(lines[-max(1, args.lines):]))
        return

    if args.command == "backfill":
        res = asyncio.run(scan_once(since_hours=args.hours))
        print(json.dumps(res, ensure_ascii=False, indent=2))
        sys.exit(0 if res.get("ok") else 1)

    if args.command == "login":
        asyncio.run(run_login_session())
        return

    if args.command == "list-chats":
        res = asyncio.run(scan_once(list_only=True))
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return

    if args.command == "run":
        mode = (args.mode or os.environ.get("MISO_DOUYIN_MODE") or "interval").strip().lower()
        if args.once:
            res = asyncio.run(scan_once())
            print(json.dumps(res, ensure_ascii=False, indent=2))
            sys.exit(0 if res.get("ok") else 1)
        if mode == "realtime":
            asyncio.run(run_realtime_loop())
        else:
            asyncio.run(run_interval_loop())


if __name__ == "__main__":
    main()
