---
name: miso
description: Guide users through installing, configuring, logging into Douyin, backfilling missed forwards, inspecting logs, and querying Miso via MCP across Windows, macOS, Linux servers, and Meta Muse.
---

# Miso Agent Playbook (Install, Onboard, Troubleshoot & Query)

Miso is a self-hosted Douyin DM collector and multimodal personal inbox workbench (videos, image sets, Live Photos, podcasts, PDFs, screenshots, notes).

When a user hands you this repository (`https://github.com/newspidernet-star/miso`) and asks you to deploy or maintain it, **do not just run silent commands and stop** — actively guide the user through every manual step (Douyin QR login, sender whitelist confirmation, and first test forward) and know how to diagnose logs, dropped logins, and missed videos later.

---

## Phase 1: Quick Onboarding Interview (Ask 3 Questions First)

Before installing, ask the user these 3 brief questions in one message:

1. **Where will Miso run?** (Local Windows/macOS computer, Linux home server/VPS with public URL, or Meta Muse cloud workstation)
2. **Do you want Douyin DM auto-forwarding?** (Recommended core workflow; or `MISO_ENABLE_DOUYIN=0` for standalone podcast/file/note inbox)
3. **Which speech-to-text (ASR) & OCR setup do you prefer?** (Default 0-Key local `local_sherpa` + `local_rapidocr`, or an existing cloud/local API key — see `docs/models.md`)

---

## Phase 2: Automated Install & Environment Verification

1. **Check prerequisites**:
   - Python 3.10+ (`python --version` / `python3 --version`)
   - `ffmpeg` (`ffmpeg -version`). If missing, guide or install via `winget install Gyan.FFmpeg` (Windows), `brew install ffmpeg` (macOS), or `sudo apt install -y ffmpeg` (Debian/Ubuntu).
2. **Create an isolated `.venv` and install dependencies** (NEVER `pip install` into global system Python — avoids PEP 668 errors on modern Ubuntu/Debian/macOS and keeps uninstall/re-test clean):
   - Core Web server (`server.py`), intake store (`intake.py`), and MCP server (`mcp_server.py`) require **zero** third-party Python packages.
   - Create and use a local virtual environment inside the repository:
     ```bash
     # macOS / Linux
     python3 -m venv .venv
     .venv/bin/pip install -r requirements.txt

     # Windows (PowerShell / CMD)
     python -m venv .venv
     .venv\Scripts\pip install -r requirements.txt
     ```
   - If Douyin is enabled, install Playwright's Chromium binary via the venv:
     ```bash
     # macOS / Linux: .venv/bin/playwright install chromium
     # Windows:       .venv\Scripts\playwright install chromium
     ```
   - Use `.venv/bin/python` (macOS/Linux) or `.venv\Scripts\python.exe` (Windows) for all subsequent `worker.py`, `server.py`, `douyin`, and `mcp_server.py` commands.
3. **Create `.env` from `.env.example`**:
   - **Local loopback (`127.0.0.1`)**: leave `MISO_AUTH_TOKEN=` empty for zero-friction access.
   - **LAN or public server**: ALWAYS generate a strong random `MISO_AUTH_TOKEN` (e.g., 24+ random characters) and share it securely with the user!
   - **Douyin mode**:
     - Modest hardware / laptop / 2C4G–2C8G VPS / Meta Muse → `MISO_DOUYIN_MODE=interval` (Route B, `0 MB` idle, default `MISO_DOUYIN_POLL_MINUTES=10`).
     - RAM-rich home server / desktop wanting instant capture → `MISO_DOUYIN_MODE=realtime` (Route A, `MISO_DOUYIN_RESTART_HOURS=2`).
   - **China mirror** (if user is in Mainland China using `local_sherpa`): set `MISO_MODEL_MIRROR=https://hf-mirror.com`.
4. **Run provider self-check**:
   ```bash
   python worker.py test-providers
   ```
   Verify `ffmpeg.installed`, `asr.ok`, and `ocr.ok` before proceeding.
5. **Start Miso server & verify health**:
   ```bash
   python server.py --host 127.0.0.1 --port 8788
   curl http://127.0.0.1:8788/api/health
   ```

---

## Phase 3: Step-by-Step Guided Douyin Login & Whitelist (Teach the User!)

If `MISO_ENABLE_DOUYIN=1`, walk the user through these exact steps **one by one**:

1. **Explain the receiver-account pattern**:
   - Advise using a secondary/spare Douyin account as the "receiver account" (`接收号`), mutually following their main account so forwarding takes 1 tap.
2. **Guide QR Login (pick the path matching their environment)**:
   - **Desktop (Windows / macOS with screen)**:
     Run `python -m douyin login` (with `MISO_DOUYIN_HEADLESS=0`). Tell the user to scan the QR code in the opened Chromium window with the receiver account and wait until the terminal confirms `登录成功！Cookie 已持久化保存。`
   - **Headless Linux Server / SSH / Meta Muse**:
     Ensure `server.py` is running, then run `MISO_DOUYIN_HEADLESS=1 python -m douyin login` (which opens loopback CDP on `127.0.0.1:9223`). Tell the user to open Miso in their browser → top-right corner gear → **「系统体检」→「抖音接收台」** → scan the QR code or drag the slider CAPTCHA directly inside Miso's web canvas.
   - **Strict safety rule**: NEVER attempt to automate, solve, or bypass Douyin CAPTCHAs or sliders yourself. Always ask the user to complete verification in Miso's Web Console.
3. **Lock the Sender Whitelist (Mandatory — Fail-Closed by Default)**:
   - Tell the user: *"Please forward 1 short video from your main Douyin account to the receiver account now, and let me know when sent."*
   - Once sent, run:
     ```bash
     python -m douyin list-chats
     ```
   - Show the user the returned `sender_name` and `sender_uid` list, ask them to confirm which sender(s) to allow, and write those into `.env`:
     ```dotenv
     MISO_DOUYIN_ALLOWED_SENDERS=<confirmed_uid_or_nickname>
     ```
   - Explain clearly: **when `MISO_DOUYIN_ALLOWED_SENDERS` is empty, Miso refuses ALL DMs by design** so strangers and ads never enter the library.
4. **End-to-End Smoke Test**:
   - Run one scan: `python -m douyin run --once`
   - Confirm the forwarded video appeared in `GET /api/items`, downloaded cleanly, and produced ASR transcript segments.
   - Then start continuous collection (`python -m douyin run`) or configure background persistence (see `docs/setup-and-ops.md` for `systemd --user` templates — remember: **NEVER set `MemoryHigh`** on Linux `systemd`, use `MemoryMax=1800M` + `MemorySwapMax=128M` + `Restart=on-failure`!).

---

## Phase 4: Operations, Troubleshooting, Login Drops, Backfill & Logs

Whenever the user asks *"为什么刚才转发的视频没进来？"*, *"抖音登录掉了怎么办？"*, *"漏掉的视频怎么补发？"*, or *"帮我查查 Miso 日志"*, follow this exact diagnostic tree:

### 1. Inspect Overall Health & Logs First
Run these read-only checks before changing anything:
```bash
# 1) 5-stage system health (with Bearer token if MISO_AUTH_TOKEN is set)
curl -H "Authorization: Bearer $MISO_AUTH_TOKEN" http://127.0.0.1:8788/api/system-health

# 2) Collector status, whitelist & status file
python -m douyin status

# 3) Last 50 lines of Douyin collector log (data/logs/douyin.log)
python -m douyin logs -n 50

# 4) Inspect failed or stuck download/ASR jobs (read-only list)
python worker.py retry-failed
```
*(On Linux `systemd`, also check `journalctl --user -u miso-server -u miso-douyin -n 80 --no-pager`.)*

### 2. Case A — Douyin Login Expired or CAPTCHA Triggered (`E-DY-LOGIN` / `needs_login` / `needs_verify`)
1. Tell the user clearly that the receiver account session expired or triggered a verification check.
2. Guide them to re-login:
   - **Web Console (server / Route A)**: Open Miso → top-right gear → **「系统体检」→「抖音接收台」** → scan QR or drag slider in place.
   - **Desktop / Route B**: Run `python -m douyin login` and scan QR.
3. Verify recovery via `GET /api/douyin-login/status` (`logged_in: true`).

### 3. Case B — Backfilling Missed Forwards After an Outage ("掉了怎么补发？")
Once Douyin login is restored, recover any whitelisted forwards sent during the outage with **zero duplicates** (SQLite `data/douyin/collector.db` automatically skips already-delivered messages):
```bash
# Backfill missed whitelisted forwards from the last 24 hours (adjust --hours as needed, e.g. 72)
python -m douyin backfill --hours 24
```
- If a specific older video still wasn't in the recent IM window, tell the user they can either **re-forward it once in Douyin DM** or **paste the Douyin share link directly into Miso's `+` button**.

### 4. Case C — Video Arrived in Miso, But Download or ASR Failed (`E-ASR-FAILED` / `E-ASR-STUCK`)
1. Run `python worker.py retry-failed` to see exact error codes & messages (e.g., missing `ffmpeg`, expired API key, temporary network timeout, or deleted video `DOUYIN_SOURCE_UNAVAILABLE`).
2. Fix the underlying issue (e.g., verify `python worker.py test-providers`).
3. Re-run all retryable failed/stuck jobs:
   ```bash
   python worker.py retry-failed --run
   ```
   *(Users can also click `↻ 重试` directly inside Miso's「系统体检」panel or on the failed video bar.)*

### 5. Case D — Browser Unresponsive (`E-DY-BROWSER`)
- Check if Chromium is stuck or stopped. On Linux `systemd`, check `systemctl --user status miso-douyin` and verify `MemoryHigh` is **not** set in the service unit (use `MemoryMax=1800M` + `Restart=on-failure` instead). Restarting the collector restores CDP in ~6 seconds without losing cookies.

---

## Phase 5: Everyday MCP Usage (90% Text-First / 10% Media On-Demand)

Connect `mcp_server.py` as a stdio MCP server:
```json
{
  "mcpServers": {
    "miso": {
      "command": "python",
      "args": ["/path/to/miso/mcp_server.py"],
      "env": {
        "MISO_BASE_URL": "http://127.0.0.1:8788",
        "MISO_AUTH_TOKEN": ""
      }
    }
  }
}
```

Follow this division of labor when reading the user's library:
1. **Discover**: Call `list_miso_recent` or `search_miso`.
2. **90% Text-First (`get_miso_item`)**: Read structured Markdown separating original author copy, ASR transcript, crop-OCR, author tags vs user tags, and `user_notes`. Use this directly for summaries, comparisons, study discussions, or continuing cliffhanger AI short dramas in chat.
3. **10% Visual On-Demand (`get_miso_media`)**: Only fetch raw video/image URLs when visual layout, charts, or facial/scene details truly matter.
4. **Push Deliverables (`create_miso_item`)**: Push generated reading digests, notes, or podcast transcripts into Miso for easy cross-device review.

---

## Phase 6: Meta Muse & Cloud Linux Sandbox Notes (4 Key Presets)

1. **Dedicated Playwright Chromium**: Always run `playwright install chromium` so Miso never collides with the workstation's interactive browser.
2. **Route B Default (`MISO_DOUYIN_MODE=interval`)**: Keeps idle RAM at `0 MB` and CPU at `0%`.
3. **Chinese Fonts & Timezone**: Install `fonts-noto-cjk` and set `TZ=Asia/Shanghai` so QR codes and CAPTCHA UI render cleanly.
4. **Overseas Server IP**: Douyin may prompt a one-time slider CAPTCHA on first login — guide the user to drag it in Miso's「抖音接收台」, or configure `MISO_DOUYIN_PROXY`.
