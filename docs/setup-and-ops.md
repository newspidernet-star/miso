# 新手安装、抖音登录与日常运维手册

本手册面向两类读者：
- **自己部署的用户**：按步骤完成安装、登录抖音接收号、设置白名单与后台常驻；
- **出问题时快速排障**：登录掉了怎么重登、掉线期间漏发的视频怎么补扫、转写失败怎么重试、日志在哪查。

> 如果你把仓库交给自己的 AI 智能体协助部署，智能体会读取 [`skills/miso/SKILL.md`](../skills/miso/SKILL.md)，按同样步骤一步步带你操作。

---

## 一、首次安装检查清单

1. **准备环境**：Python 3.10+、`ffmpeg`。
   - Windows：`winget install Gyan.FFmpeg`
   - macOS：`brew install ffmpeg`
   - Ubuntu / Debian：`sudo apt update && sudo apt install -y ffmpeg`
2. **克隆并在独立 `.venv` 中安装依赖**（不污染系统全局 Python，也避免 Ubuntu/Debian/macOS 出现 `PEP 668` 报错）：
   ```bash
   git clone https://github.com/newspidernet-star/miso.git
   cd miso
   cp .env.example .env

   # macOS / Linux
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt

   # Windows (PowerShell)
   # python -m venv .venv
   # .\.venv\Scripts\Activate.ps1
   # pip install -r requirements.txt
   ```
3. **编辑 `.env` 的 4 个关键项**：
   - `MISO_AUTH_TOKEN`：仅本机 `127.0.0.1` 使用可留空；**准备公网访问时务必填入高强度随机口令**。
   - `MISO_ASR_PROVIDER` / `MISO_OCR_PROVIDER`：默认 `local_sherpa` + `local_rapidocr`（0-Key 本地），国内网络可加 `MISO_MODEL_MIRROR=https://hf-mirror.com`；也可切云端 API（见 [`docs/models.md`](models.md)）。
   - `MISO_ENABLE_DOUYIN`：使用抖音私信转发请设为 `1`。
   - `MISO_DOUYIN_MODE`：轻主机/笔记本保持默认 `interval`（间歇唤醒，空闲 0 MB）；内存宽裕的服务器可改为 `realtime`。
4. **一键环境自检**：
   ```bash
   python worker.py test-providers
   ```
5. **启动核心服务并验证**：
   ```bash
   python server.py --host 127.0.0.1 --port 8788
   ```
   浏览器打开 `http://127.0.0.1:8788`，看到空白工作台即成功。

---

## 二、首次登录抖音与锁定白名单

建议准备一个不常用的抖音小号作为**接收号**，和你的主力号互关。

### 第 1 步：安装 Playwright 浏览器
```bash
playwright install chromium
```

### 第 2 步：扫码登录接收号（区分桌面电脑与无桌面服务器）

- **情况 A：Windows / macOS 桌面电脑**
  1. 在 `.env` 中设 `MISO_DOUYIN_HEADLESS=0`（或首次登录时临时开启）；
  2. 运行 `python -m douyin login`，会弹出独立的 Chromium 窗口；
  3. 用抖音「接收号」扫码登录，看到终端输出 `登录成功！Cookie 已持久化保存。` 即可关闭。

- **情况 B：无桌面的 Linux 服务器 / 云主机**
  1. 确认 `server.py` 已启动；
  2. 运行 `MISO_DOUYIN_HEADLESS=1 python -m douyin login`（会在本机回环 `127.0.0.1:9223` 暴露 CDP 调试口）；
  3. 打开你的 Miso 网页 → 点右上角齿轮图标 → **「系统体检」→「抖音接收台」** → 直接在网页里扫码（如遇滑块验证，也可直接在画布里拖动完成）。

### 第 3 步：锁定发送人白名单（必做）

为了防止陌生人私信和系统通知污染你的资料库，Miso 采集器采用**默认全部拒收（fail-closed）**策略：

1. 用你的**主力抖音号**给「接收号」私信转发任意 1 条测试视频；
2. 运行：
   ```bash
   python -m douyin list-chats
   ```
3. 从输出中找到你主力号的 `sender_uid` 或 `sender_name`，写入 `.env`：
   ```dotenv
   MISO_DOUYIN_ALLOWED_SENDERS=你的主力号昵称或UID
   ```
   *(支持逗号分隔多个允许的发件人，例如 `大号UID,另一半昵称`。)*
4. 运行一次单轮扫描验收：
   ```bash
   python -m douyin run --once
   ```
   刷新 Miso 网页，看到刚转发的视频自动入库并开始转写，就彻底跑通了。

---

## 三、后台常驻运行（Linux `systemd --user` 模板）

在 Linux 服务器上，建议用 `systemd --user` 分别托管 Miso 网页服务和抖音采集器（先执行 `loginctl enable-linger $USER` 让退出 SSH 后服务继续运行）。

### 1. `~/.config/systemd/user/miso-server.service`
```ini
[Unit]
Description=Miso Web Workbench
After=network-online.target

[Service]
Type=simple
WorkingDirectory=/path/to/miso
ExecStart=/path/to/miso/.venv/bin/python server.py --host 127.0.0.1 --port 8788
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
```

### 2. `~/.config/systemd/user/miso-douyin.service`
```ini
[Unit]
Description=Miso Douyin DM Collector
After=miso-server.service

[Service]
Type=simple
WorkingDirectory=/path/to/miso
ExecStart=/path/to/miso/.venv/bin/python -m douyin run
Restart=on-failure
RestartSec=5
# Route A (realtime) 防内存泄漏护栏：切勿设置 MemoryHigh 软限，仅设硬上限让超限进程快速重建
MemoryMax=1800M
MemorySwapMax=128M

[Install]
WantedBy=default.target
```

启用并启动：
```bash
systemctl --user daemon-reload
systemctl --user enable --now miso-server miso-douyin
```

---

## 四、日常排障：掉线、漏发补扫、转写失败与查日志

### 1. 四条最常用的体检与查日志命令

| 想查什么 | 命令 |
|---|---|
| 查看 5 段式全链路体检 | `curl -H "Authorization: Bearer $MISO_AUTH_TOKEN" http://127.0.0.1:8788/api/system-health` |
| 查看抖音采集状态、白名单与日志路径 | `python -m douyin status` |
| 查看抖音采集最近 50 行日志 | `python -m douyin logs -n 50`（日志文件位于 `data/logs/douyin.log`） |
| 查看失败或卡住的下载/转写任务 | `python worker.py retry-failed` |
| Linux `systemd` 实时服务日志 | `journalctl --user -u miso-server -u miso-douyin -n 80 --no-pager` |

### 2. 抖音登录掉了 / 弹出滑块验证怎么办？

**常见现象**：网页右上角齿轮出现异常提醒，体检显示 `E-DY-LOGIN`，或 `python -m douyin status` 里 `receiver_state` 为 `needs_login` / `needs_verify`。

**恢复步骤**：
1. 打开 Miso 网页 → 右上角齿轮 → **「系统体检」→「抖音接收台」**，在网页内重新扫码或拖动滑块（桌面端或 Route B 也可直接运行 `python -m douyin login`）。
2. 看到状态恢复绿灯（`已登录`）后，按下方第 3 步补扫掉线期间漏掉的视频即可。

### 3. 掉线期间漏掉的转发怎么补发 / 补扫？

登录恢复后，**无需逐条手动找回**，直接执行回溯补扫命令：

```bash
# 补扫最近 24 小时内白名单发件人的全部漏收视频（可按需改成 --hours 72）
python -m douyin backfill --hours 24
```

- 补扫完全依赖 `data/douyin/collector.db` 中的已入库记录自动去重，**已经收过的视频绝不会重复入库**。
- 如果漏掉的是更早以前的某条视频，直接**在抖音里重新转发一次给接收号**，或者把分享链接贴进 Miso 网页左上角的 `+` 号新建收纳即可。

### 4. 视频进来了，但下载或语音转写失败怎么办？

1. 先查看具体失败原因（只读，不改动数据）：
   ```bash
   python worker.py retry-failed
   ```
2. 核对是否是 `ffmpeg` 缺失、API 余额不足或网络波动：
   ```bash
   python worker.py test-providers
   ```
3. 排除原因后，一键重试全部可恢复的失败/卡住任务：
   ```bash
   python worker.py retry-failed --run
   ```
   *(也可以直接在 Miso 网页「系统体检」或视频下方的错误提示条点击 `↻ 重试`。)*

### 5. 常见错误码速查

| 错误码 | 含义 | 处理方法 |
|---|---|---|
| `E-DY-LOGIN` | 抖音接收号未登录或 Cookie 已过期 | 进入「抖音接收台」重新扫码，随后运行 `python -m douyin backfill --hours 24` |
| `E-DY-BROWSER` | 后台 Chromium 进程未响应或 CDP 9223 不可达 | 重启 `miso-douyin` 服务；检查是否误设了 `MemoryHigh` 软限 |
| `E-ASR-CONFIG` | ASR 提供方未安装依赖或缺少 API Key | 运行 `python worker.py test-providers` 按提示补装依赖或检查 `.env` |
| `E-ASR-FAILED` / `E-ASR-STUCK` | 单条音视频转写失败或超过 15 分钟无响应 | 运行 `python worker.py retry-failed --run` 或在网页点 `↻ 重试` |
| `E-DISK-LOW` / `E-DISK-FULL` | 数据盘剩余空间不足 | 清理旧视频缓存或将 `MISO_MEDIA_ROOT` 指向容量更大的数据盘 |
