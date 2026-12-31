---
name: miso
description: Connect any AI agent (Claude Code, Codex, Hermes, Antigravity, Meta Muse, OpenClaw) to Miso — install & verify Miso, query multimodal captures/transcripts/OCR, and write back structured AI understandings without polluting user notes.
---

# Miso Agent Skill

Miso is a self-hosted personal multimodal inbox & review workbench for short videos (Douyin, local clips), audio/podcasts, images/screenshots, documents, and notes.

## 1. AI-First Installation & Health Verification

When a user asks you to install or deploy Miso on their machine or server:

1. **Check prerequisites**:
   - Python 3.10+ (`python --version`)
   - `ffmpeg` (`ffmpeg -version`) — needed for audio extraction & video frame capture.
2. **Install Python dependencies**:
   - Core Web server + MCP server require **zero** third-party packages!
   - For zero-key local ASR & OCR (recommended default):
     ```bash
     pip install -r requirements.txt
     ```
   - Optional Douyin video download / DM collector:
     ```bash
     pip install playwright && playwright install chromium
     ```
3. **Create `.env` from `.env.example`**:
   - For **local use (`127.0.0.1`)**: leave `MISO_AUTH_TOKEN=` empty for instant access.
   - For **server / public web**: ALWAYS generate and set a strong `MISO_AUTH_TOKEN`!
   - If the user does NOT need Douyin DM auto-capture, keep `MISO_ENABLE_DOUYIN=0`.
   - If the user wants Douyin capture, set `MISO_ENABLE_DOUYIN=1`, keep `MISO_DOUYIN_MODE=interval` (Route B, 0 MB idle) on modest hardware, and remind the user to lock `MISO_DOUYIN_ALLOWED_SENDERS` after `python -m douyin list-chats`.
4. **Run provider self-check**:
   ```bash
   python worker.py test-providers
   ```
5. **Start Miso & verify**:
   ```bash
   python server.py --host 127.0.0.1 --port 8788
   curl http://127.0.0.1:8788/api/health
   ```
6. **Connect MCP**:
   Register `mcp_server.py` as a stdio MCP server in the host agent config:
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

## 2. Everyday Agent Division of Labor (Strict Rules)

When working with the user's Miso library, follow the **90% Text-First / 10% On-Demand Media / Layered Write-Back** discipline:

1. **Browse & Search First**:
   - Use `list_miso_recent` for "the video I just forwarded / recent clips / recent podcasts".
   - Use `search_miso` for topic, keyword, author, `#tag`, or transcript phrase lookups.
2. **90% Text-First Reading (`get_miso_item`)**:
   - Always call `get_miso_item(item_id)` FIRST. It returns cleanly separated layers:
     - Original author caption & tags (`原作者文案` / `原作者标签`)
     - Speech transcript (`ASR 逐字稿`) and cropped/auto `OCR`
     - Existing `✦ AI 理解`
     - User's own notes & manual tags (`本人备注` / `本人标签`)
   - Use this directly for summaries, comparisons, study notes, fact-checks, or **continuing paywalled/cliffhanger AI short dramas**!
3. **10% On-Demand Visual Inspection (`get_miso_media`)**:
   - Only call `get_miso_media(item_id)` when visual details genuinely matter (UI layout, slide charts, facial expressions, scene staging). Do not waste tokens downloading full MP4s for pure dialogue/story clips.
4. **Crystallize Back into `✦ AI 理解` (`save_miso_ai_analysis`)**:
   - Whenever you produce a structured breakdown, study summary, or rewritten short-drama ending worth keeping, call `save_miso_ai_analysis(item_id, content, title=..., source_agent=..., model=...)`.
   - **Never** treat original author claims as verified facts, and **never** overwrite the user's `user_notes` or original copy.
5. **Push Deliverables to Miso (`create_miso_item`)**:
   - When you generate reading digests, research memos, or NotebookLM podcast scripts the user wants to browse nicely on phone/web later, push them into Miso via `create_miso_item` (or multipart upload to `POST /api/intake`).

## 3. Meta Muse & Cloud Linux Sandbox Notes (4 Key Presets)

If deploying Miso inside a cloud AI workstation (such as Meta Muse or a 2C4G/2C8G Linux container):

1. **Dedicated Playwright Chromium**: Always run `playwright install chromium` so Miso uses its own isolated Chromium profile instead of colliding with the workstation's desktop browser.
2. **Use Route B (`MISO_DOUYIN_MODE=interval`)**: Idle memory is `0 MB` and `0%` CPU — avoids eating half of a small container's RAM.
3. **Chinese Fonts & Timezone**: Install `fonts-noto-cjk` (or equivalent CJK font) and export `TZ=Asia/Shanghai` so Douyin QR codes, CAPTCHA prompts, and timestamps render cleanly.
4. **Overseas Server IP Notice**: If the cloud host uses a non-Mainland IP, Douyin may trigger a one-time slider CAPTCHA on first login — solve it in-place inside Miso's Web Console (or configure `MISO_DOUYIN_PROXY`).
