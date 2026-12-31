#!/usr/bin/env python3
"""Comprehensive cold-start & integration test suite for Miso v0.1 public release."""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def http_json(url: str, *, method: str = "GET", body: dict | None = None, headers: dict | None = None):
    hdrs = dict(headers or {})
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8")), dict(resp.headers)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            payload = json.loads(raw)
        except Exception:
            payload = {"raw": raw}
        return exc.code, payload, dict(exc.headers)


def test_douyin_whitelist() -> None:
    from douyin.collector import WhitelistPolicy, extract_share_intake

    # Fail-closed when empty
    empty_wl = WhitelistPolicy([])
    assert not empty_wl.is_configured
    msg = {
        "id": "10001",
        "conversation": "0:1:111:222",
        "sender_uid": "222",
        "sender_name": "Alice",
        "is_self": False,
        "created": 1800000000.0,
        "kind": "work",
        "work_id": "7400000000000000001",
        "title": "Demo video",
    }
    assert extract_share_intake(msg, empty_wl) is None, "Empty whitelist must fail-closed"

    # Match by nickname or UID
    wl = WhitelistPolicy(["Alice", "333"])
    assert wl.is_configured
    ok_item = extract_share_intake(msg, wl, floor_ts=1799999000.0)
    assert ok_item is not None
    assert ok_item["url"] == "https://www.douyin.com/video/7400000000000000001"

    # Stranger blocked
    stranger = {**msg, "sender_uid": "999", "sender_name": "StrangerAd"}
    assert extract_share_intake(stranger, wl) is None

    # Self message & live room blocked
    assert extract_share_intake({**msg, "is_self": True}, wl) is None
    assert extract_share_intake({**msg, "live": True}, wl) is None

    # Short link accepted & normalized
    link_msg = {
        "id": "10002",
        "conversation": "0:1:111:333",
        "sender_uid": "333",
        "sender_name": "Bob",
        "is_self": False,
        "created": 1800000010.0,
        "kind": "text",
        "text": "看看这个 https://v.douyin.com/iDemoCode123/ 很不错",
    }
    link_item = extract_share_intake(link_msg, wl)
    assert link_item is not None
    assert link_item["url"] == "https://v.douyin.com/iDemoCode123/"
    print("PASS: douyin whitelist & extraction")


def test_providers_selfcheck() -> None:
    proc = subprocess.run(
        [sys.executable, str(REPO / "worker.py"), "test-providers"],
        capture_output=True, text=True, timeout=30, check=False,
    )
    assert proc.returncode == 0, f"test-providers failed: {proc.stdout} {proc.stderr}"
    data = json.loads(proc.stdout)
    assert data["ok"] is True
    assert "asr" in data and "ocr" in data

    # Verify worker retry-failed lists retryable failed jobs and skips non-retryable ones
    with tempfile.TemporaryDirectory(prefix="miso-retry-test-") as tmp:
        root = Path(tmp)
        jobs = root / "intake" / "jobs"
        jobs.mkdir(parents=True, exist_ok=True)
        (jobs / "wx-20261231-fail01.json").write_text(json.dumps({
            "source_id": "wx-20261231-fail01",
            "state": "failed",
            "error": {"code": "WORKER_PROCESS_ERROR", "user_message": "network timeout", "retryable": True},
        }), encoding="utf-8")
        (jobs / "wx-20261231-unavail02.json").write_text(json.dumps({
            "source_id": "wx-20261231-unavail02",
            "state": "failed_source_unavailable",
            "error": {"code": "DOUYIN_SOURCE_UNAVAILABLE", "user_message": "deleted", "retryable": False},
        }), encoding="utf-8")
        env = os.environ.copy()
        env["MISO_DATA_ROOT"] = str(root)
        env["COW_REVIEW_COW_ROOT"] = str(root)
        env["COW_REVIEW_JOBS_DIR"] = str(jobs)
        rproc = subprocess.run(
            [sys.executable, str(REPO / "worker.py"), "retry-failed"],
            capture_output=True, text=True, env=env, timeout=20, check=False,
        )
        assert rproc.returncode == 0, f"retry-failed error: {rproc.stdout} {rproc.stderr}"
        rdata = json.loads(rproc.stdout)
        assert rdata["ok"] is True and rdata["count"] == 1
        assert rdata["candidates"][0]["source_id"] == "wx-20261231-fail01"

    # Verify douyin status & logs CLI run cleanly
    dproc = subprocess.run(
        [sys.executable, "-m", "douyin", "status"],
        cwd=str(REPO), capture_output=True, text=True, timeout=15, check=False,
    )
    assert dproc.returncode == 0, f"douyin status failed: {dproc.stderr}"
    ddata = json.loads(dproc.stdout)
    assert "log_file" in ddata and "whitelist_configured" in ddata
    print("PASS: worker test-providers + retry-failed + douyin status")


def test_cold_start_server_auth_ai_and_mcp() -> None:
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    token = "test-secret-miso-token-2026"

    with tempfile.TemporaryDirectory(prefix="miso-coldstart-") as tmp:
        root = Path(tmp)
        data_root = root / "data"
        media_root = root / "custom-media"
        env = os.environ.copy()
        env.update({
            "MISO_DATA_ROOT": str(data_root),
            "MISO_MEDIA_ROOT": str(media_root),
            "MISO_HOST": "127.0.0.1",
            "MISO_PORT": str(port),
            "MISO_PUBLIC_URL": base,
            "MISO_AUTH_TOKEN": token,
            "MISO_ENABLE_DOUYIN": "0",
            "MISO_DISABLE_DAILY_SYNC": "1",
            "MISO_ASR_PROVIDER": "none",
            "MISO_OCR_PROVIDER": "none",
        })

        proc = subprocess.Popen(
            [sys.executable, str(REPO / "server.py"), "--host", "127.0.0.1", "--port", str(port)],
            cwd=str(REPO),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            # Wait for /api/health (always public)
            healthy = False
            for _ in range(50):
                try:
                    st, payload, _ = http_json(f"{base}/api/health")
                    if st == 200 and payload.get("ok"):
                        healthy = True
                        assert payload["service"] == "miso"
                        assert payload["douyin_enabled"] is False
                        assert payload["auth_required"] is True
                        break
                except Exception:
                    time.sleep(0.15)
            assert healthy, "Miso server failed to start in cold-start temp dir"

            # 1. Auth gate enforcement
            st_unauth, _, _ = http_json(f"{base}/api/items")
            assert st_unauth == 401, f"Expected 401 without token, got {st_unauth}"

            auth_hdr = {"Authorization": f"Bearer {token}"}
            st_ok, items_resp, _ = http_json(f"{base}/api/items", headers=auth_hdr)
            assert st_ok == 200 and items_resp["ok"] is True and items_resp["total"] == 0

            # Cookie login flow
            st_bad, _, _ = http_json(f"{base}/api/auth/login", method="POST", body={"token": "wrong"})
            assert st_bad == 401
            st_login, login_resp, login_hdrs = http_json(f"{base}/api/auth/login", method="POST", body={"token": token})
            assert st_login == 200 and login_resp["authenticated"] is True
            set_cookie = login_hdrs.get("Set-Cookie") or login_hdrs.get("set-cookie") or ""
            assert "miso_session=" in set_cookie
            cookie_pair = set_cookie.split(";", 1)[0]
            st_cookie, _, _ = http_json(f"{base}/api/items", headers={"Cookie": cookie_pair})
            assert st_cookie == 200

            # 2. Douyin master switch disabled cleanly
            st_sh, sh, _ = http_json(f"{base}/api/system-health", headers=auth_hdr)
            assert st_sh == 200 and sh["douyin_enabled"] is False
            bridge_chk = next(c for c in sh["checks"] if c["id"] == "bridge")
            assert bridge_chk["disabled"] is True and bridge_chk["status"] == "ok"
            st_dy, _, _ = http_json(f"{base}/api/douyin-login/status", headers=auth_hdr)
            assert st_dy == 403

            # 3. Intake + User Note + Tag Provenance + Search indexing
            st_in, in_resp, _ = http_json(
                f"{base}/api/intake",
                method="POST",
                headers={**auth_hdr, "X-Miso-Client": "test-suite"},
                body={
                    "title": "断章 AI 短剧测试样本",
                    "text": "男主刚拿出合同，画面突然切到充值弹窗。#AI短剧 #反转",
                    "note": "本人备注：麒麟反杀，一定要保留原话",
                },
            )
            assert st_in == 200 and in_resp["ok"] is True
            item_id = in_resp["intake"]["id"]

            # Verify strict separation between author copy/tags and user notes
            st_det, det_resp, _ = http_json(f"{base}/api/items/{item_id}", headers=auth_hdr)
            assert st_det == 200
            item = det_resp["item"]
            assert len(item["user_notes"]) == 1
            assert "麒麟反杀" in item["user_notes"][0]["text"]
            assert "AI短剧" in item["author_tags"]

            # Spotlight search finds user notes & captions
            st_q, q_resp, _ = http_json(f"{base}/api/search?q=%E9%BA%92%E9%BA%9F%E5%8F%8D%E6%9D%80", headers=auth_hdr)
            assert st_q == 200 and q_resp["total"] == 1
            assert q_resp["items"][0]["id"] == item_id
            assert q_resp["items"][0]["match_field"] == "备注"

            # 4. MCP stdio server end-to-end JSON-RPC 2.0 (read + push tools)
            mcp_env = env.copy()
            mcp_env["MISO_BASE_URL"] = base
            rpc_lines = [
                json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}}),
                json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
                json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}),
                json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "list_miso_recent", "arguments": {"limit": 5}}}),
                json.dumps({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "get_miso_item", "arguments": {"item_id": item_id}}}),
                json.dumps({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {
                    "name": "create_miso_item",
                    "arguments": {
                        "title": "智能体推送的简报",
                        "text": "这是一条由 AI 智能体推送到 Miso 资料箱的新记录。",
                    },
                }}),
            ]
            mcp_proc = subprocess.run(
                [sys.executable, str(REPO / "mcp_server.py")],
                input="\n".join(rpc_lines) + "\n",
                capture_output=True, text=True, env=mcp_env, timeout=20, check=False,
            )
            assert mcp_proc.returncode == 0, f"mcp_server stderr: {mcp_proc.stderr}"
            responses = [json.loads(line) for line in mcp_proc.stdout.splitlines() if line.strip()]
            by_id = {r["id"]: r for r in responses}
            assert by_id[1]["result"]["serverInfo"]["name"] == "miso"
            tool_names = {t["name"] for t in by_id[2]["result"]["tools"]}
            assert tool_names == {"list_miso_recent", "search_miso", "get_miso_item", "get_miso_media", "create_miso_item"}
            recent_data = json.loads(by_id[3]["result"]["content"][0]["text"])
            assert recent_data["count"] == 1 and recent_data["items"][0]["id"] == item_id
            md_text = by_id[4]["result"]["content"][0]["text"]
            assert "## 本人备注" in md_text
            push_data = json.loads(by_id[5]["result"]["content"][0]["text"])
            assert push_data["ok"] is True

            print("PASS: cold-start server + auth gate + Spotlight + MCP stdio")
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()


if __name__ == "__main__":
    test_douyin_whitelist()
    test_providers_selfcheck()
    test_cold_start_server_auth_ai_and_mcp()
    print("ALL MISO v0.1 RELEASE TESTS PASSED!")
