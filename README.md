<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/miso-logo-dark.svg" />
    <source media="(prefers-color-scheme: light)" srcset="assets/miso-logo.svg" />
    <img src="assets/miso-logo.svg" alt="Miso Logo" width="210" />
  </picture>
</p>

<h1 align="center">Miso</h1>

<p align="center">
  <strong>给人类和 AI 智能体共用的自托管多模态个人资料箱</strong><br/>
  刷到的抖音短视频、AI 生成的播客、截图文档与随手灵感——自动沉淀成干净可读的文本层，<br/>
  随时自己全文秒搜，也能通过 MCP 让你的 AI 智能体直接读懂并陪你讨论。
</p>

<p align="center">
  <img src="https://img.shields.io/badge/version-v0.1.0-152256" alt="v0.1.0" />
  <img src="https://img.shields.io/badge/Python-3.10%2B-0880F7" alt="Python 3.10+" />
  <img src="https://img.shields.io/badge/Core%20Server-Zero%20Deps-10b981" alt="Zero Dependencies Core" />
  <img src="https://img.shields.io/badge/MCP-Ready-0880F7" alt="MCP Ready" />
  <img src="https://img.shields.io/badge/license-MIT-64748b" alt="MIT License" />
</p>

---

## 为什么做 Miso？

收藏夹吃灰，不是因为我们不想整理，而是因为**收藏的瞬间和真正想用的时候之间隔着太高的阻力**：

- 刷抖音看到干货分享、设计案例，收藏完就再也没翻过，更没法全文搜视频里说过的某句话；
- 刷到拍一半就断章、诱导你充值的 AI 短剧，气得牙痒痒却懒得自己复述前情给 AI；
- AI 帮你生成的播客音频、长文调研、资料截图散落在聊天记录和各个终端里，换台设备就找不到。

**Miso 的思路很简单**：
把所有碎片化的视频、音频、图文、文档和随手记收进一个克制、干净的自托管工作台里——**自动提取语音逐字稿、支持视频/图片任意区域「框选识字」、严格区分原文与本人备注**，再通过标准 **MCP + Skill** 交给你的任意 AI 智能体。

<p align="center">
  <img src="docs/screenshots/miso-detail.png" alt="Miso 视频详情、语音逐字稿与框选识字" width="880" />
</p>

<p align="center">
  <img src="docs/screenshots/miso-spotlight.png" alt="Miso Spotlight 全局毫秒搜索" width="432" />
  <img src="docs/screenshots/miso-podcast.png" alt="Miso 播客与多模态文件箱" width="432" />
</p>

---

## 怎么安装（强烈推荐直接交给你的 AI 智能体！）

Miso 从第一天起就按 **AI-First** 设计——你完全没必要自己一行行配环境。

### 方式一：把仓库丢给你的 AI 智能体一键帮你装（最推荐）

直接把下面这段话发给你的 **Claude Code / Codex / Hermes / Antigravity / Meta Muse / OpenClaw**：

> 请帮我部署这个仓库 `https://github.com/newspidernet-star/miso`。  
> 先阅读仓库里的 `skills/miso/SKILL.md` 和 `.env.example`，按我的机器环境帮我：  
> 1. 克隆仓库并安装依赖（默认走 0-Key 本地转写 `local_sherpa` + 本地 OCR `local_rapidocr`，或者按我提供的模型 API 配置）；  
> 2. 生成 `.env`（如果部署在公网服务器，务必帮我生成强 `MISO_AUTH_TOKEN`）；  
> 3. 运行 `python worker.py test-providers` 做环境自检；  
> 4. 启动 Miso 服务并帮我把 `mcp_server.py` 接入你的 MCP 工具列表。

### 方式二：手动 3 步快速启动

> 前置要求：Python 3.10+、`ffmpeg`（用于音轨提取与视频抽帧）。

```bash
# 1. 克隆仓库并复制配置
git clone https://github.com/newspidernet-star/miso.git
cd miso
cp .env.example .env

# 2. 安装本地 0-Key 转写与 OCR 依赖（如果只用文字/文件收纳，甚至可以跳过此步！）
pip install -r requirements.txt

# 3. 一键自检并启动
python worker.py test-providers
python server.py --host 127.0.0.1 --port 8788
```

Windows 用户也可以直接双击 `start-miso.bat`，macOS / Linux 运行 `./start-miso.sh`，打开 `http://127.0.0.1:8788` 即可使用。

---

## 三种推荐用法（按你的习惯选）

| 使用方式 | 适合人群 | 体验与建议 |
|---|---|---|
| **1. 本地网页端**（开箱即用） | 想先在自己电脑上体验 | 启动即用 `http://127.0.0.1:8788`，零口令无摩擦，资料全在自己硬盘。 |
| **2. 独立服务器网页端 + 公网访问** ⭐ **强烈推荐** | 有轻量云主机 / 家庭服务器 / NAS | 配上 `MISO_AUTH_TOKEN` + 反向代理（Nginx / Caddy / Cloudflare Tunnel），**手机刷到视频随时转发、通勤路上打开网页直接听 AI 播客、换任何电脑都能秒搜资料库**——用过真的回不去。 |
| **3. 桌面端独立客户端** *(Roadmap v0.2)* | 偏好常驻桌面小窗的同学 | 将提供原生桌面壳、专属独立开屏与克制的深色外轮廓，不再挤在浏览器标签页里。 |

---

## 核心工作流：从随手转发到 AI 随时读懂

### 第一步：连接你的 AI 智能体（零依赖 MCP）

`mcp_server.py` 纯 Python 标准库实现，**无需额外安装 MCP SDK**，把下面配置加进你的客户端（Claude Desktop / Claude Code / Codex / Hermes / Cursor / Antigravity 等）即可：

```json
{
  "mcpServers": {
    "miso": {
      "command": "python",
      "args": ["/你的路径/miso/mcp_server.py"],
      "env": {
        "MISO_BASE_URL": "http://127.0.0.1:8788",
        "MISO_AUTH_TOKEN": ""
      }
    }
  }
}
```

把仓库内的 [`skills/miso/SKILL.md`](skills/miso/SKILL.md) 一并交给你的智能体，它会自动遵循 **90% 纯文本速读（`get_miso_item`）+ 10% 按需看画面（`get_miso_media`）** 的最佳分工，既快又省 Token，也支持通过 `create_miso_item` 往 Miso 推送整理好的长文或播客文稿。

### 第二步（可选）：接入抖音自动采集

如果你平时刷抖音多，在 `.env` 打开开关即可解锁自动接收：

```dotenv
MISO_ENABLE_DOUYIN=1
MISO_DOUYIN_MODE=interval
MISO_DOUYIN_POLL_MINUTES=10
```

1. **安装浏览器**：`playwright install chromium`
2. **扫码登录**：运行 `python -m douyin login`（或在服务器部署时直接打开 Miso 网页右上角「系统体检 → 抖音接收台」原地扫码/拖滑块）
3. **锁定白名单（强烈建议）**：运行 `python -m douyin list-chats` 查看私信发件人，把允许自动收纳的账号（比如你的大号或另一半）填进 `.env` 的 `MISO_DOUYIN_ALLOWED_SENDERS`——**白名单未配置时默认拒绝所有消息，陌生人和系统广告绝不会混进你的资料库**
4. **启动采集**：`python -m douyin run`

以后刷到好视频、图文或实况照片，**随手私信转发给接收号**，Miso 就会自动下载原件、提取无水印图/视频并完成语音转写。

---

## 真实高频玩法

### 🎬 玩法一：反杀断章引流的 AI 短剧

刷抖音时最烦什么？看到一部挺上头的 AI 短剧，铺垫到最解气的前一秒突然断章，让你点进小程序花钱看下集。

接入 Miso 和你的 AI 智能体之后，直接把视频转发给 Miso，几十秒后完整台词就躺在了逐字稿里，接着打开你的 AI 智能体直接让它读：

> **「帮我读一下刚刚 Miso 里那条短剧，咱俩自己写结局，想让谁后悔就让谁后悔，想让谁跪就让谁跪。」**

不用自己费劲复述剧情，智能体顺着完整逐字稿和你的口味，一口气把后续爽文演完。

### 🎙️ 玩法二：不只是抖音——你的私人云端多模态资料箱

哪怕你把 `MISO_ENABLE_DOUYIN=0` 彻底关掉，Miso 依然是一个极顺手的**私人云端多模态资料箱**（尤其是部署在自己的公网服务器上时！）：

- 让你的智能体（NotebookLM、Hermes、Claude Code 等）把每日简报、论文拆解或**双人播客音频**存进 Miso；
- 随手拖入 PDF、Word、表格、代码片段、会议录音和网页截图；
- 在视频或图片任意位置用**「框选识字」**圈出一行代码、一张报价表或 PPT 金句，0 Token 本地识别并自动复制；
- 按 `Ctrl+K` / `Cmd+K` 唤出 **Spotlight 聚光灯**，在标题、原作者、备注、逐字稿与框选 OCR 里毫秒级全文检索并自动高亮跳转。

---

## 设计取舍与工程诚实披露

做个人工具最容易越做越花哨，Miso 在架构上坚持几条克制的取舍：

### 1. 干净的标题、标签与原文/备注严格分层
- **标题清洗**：自动剥离抖音口令废话、杂乱 URL 和尾部被截断的半个 `#tag`，同时**完整保留原作者原本的换行与完整文案**，绝不粗暴揉成一行乱码。
- **`#tag` 来源隔离**：严格区分「原作者自带的流量标签（`author_tags`）」与「你手动整理的分类标签（`user_tags`）」，既保留检索线索，又不让创作者堆砌的 `#热门 #推荐` 污染你的个人体系。
- **原文与本人备注永不互覆**：原始文案、下载原件、ASR 逐字稿与框选 OCR 忠实留底；你自己在便签里写的想法和时间戳标记单独存放在 `user_notes`，AI 读取时清清楚楚，绝不混成一锅粥。

### 2. 无头浏览器（Headless Chromium）的真实资源消耗（绝不画饼！）

如果你打算开启可选的抖音私信采集，请务必提前看一眼这份**真实硬件实测账单**。

我们曾按经验乐观以为「切到空白页 + 拦截视频流后，Chromium 常驻大概 300–400 MB」——但在 **2 核 8 GB Linux 服务器** 上用 `/proc/smaps` 跑完 18 分钟真机实测后，结论很诚实：**抖音网页版是重型 React SPA，即便停留在无视频流的 `/user/self` 并拦截全部视频 CDN，冷启动也要约 `860 MB`、跑十几分钟会爬升到 `~1.5 GB` 内存 + `~35%` CPU。**

因此 Miso 把选择权完全交给你，提供两条透明路线：

| 路线 | `.env` 配置 | 真实资源占用（2C8G 实测） | 同步延迟 | 适用设备 |
|---|---|---|---|---|
| **Route B：间歇唤醒** *(公开版默认推荐)* | `MISO_DOUYIN_MODE=interval` | **空闲 `0 MB` 内存 / `0%` CPU**；每次唤醒约 10 秒后彻底退出 | 按设定间隔（默认 10 分钟），也可随时 `--once` 立即扫一次 | 轻薄本、2 核轻量云、Meta Muse 云电脑 |
| **Route A：实时常驻** | `MISO_DOUYIN_MODE=realtime` | 常驻约 **`0.9 – 1.6 GB` 内存 + `~35%` CPU**，依赖每 2 小时自动优雅重启回收内存 | 秒级入库 | 内存宽裕的家庭服务器 / 台式机 / NAS |

> **给 Linux `systemd` 用户的血泪提示**：如果给 Route A 的浏览器服务配资源限制，**千万不要设 `MemoryHigh` 软限**（Chromium 一旦顶到软限会被内核反复节流冻死成僵尸进程，CDP 全部超时却不重启）；请改用 `MemoryMax=1800M` + `MemorySwapMax=128M` + `Restart=on-failure`，配合 `MISO_DOUYIN_RESTART_HOURS=2` 周期重启，6 秒满血复活且不丢登录态。

### 3. 在 Meta Muse 或轻量 Linux 云沙盒部署的 4 条提示
1. **使用独立的 Playwright Chromium**：运行 `playwright install chromium`，不要和桌面常用浏览器共用同一个 Profile。
2. **默认选 Route B（`interval`）**：空闲 0 占用，不跟你的日常任务抢内存。
3. **装齐中文字体与时区**：安装 `fonts-noto-cjk` 并设 `TZ=Asia/Shanghai`，避免扫码页和验证码乱码。
4. **海外服务器 IP 提示**：若云主机位于海外，抖音首次登录可能会弹出一次滑块验证——直接在 Miso 的「抖音接收台」原地拖滑块即可，也可在 `.env` 配置 `MISO_DOUYIN_PROXY`。

---

## 模型配置（本地 & 云端自由切换）

Miso 默认零配置开箱即用本地 CPU 模型（`sherpa-onnx` SenseVoice + `RapidOCR`），同时也完整支持 **OpenAI 兼容接口（Groq / SiliconFlow / OpenAI / 本机 `faster-whisper-server` / `whisper.cpp` / Ollama Vision）** 与 **阿里云百炼（`dashscope`）**。

👉 详细协议说明与本地 / 云端配置示例请看 **[`docs/models.md`](docs/models.md)**。

---

## Roadmap（v0.2+ 规划）

以下方向将在实际体验验证后再逐步加入：

- [ ] **独立桌面端壳（Tauri / Electron）**：带克制深色外轮廓与专属窗口开屏动画的原生小窗体验
- [ ] **60 秒三步开箱引导页**：网页内可视化配置模型、切换 Route A/B 与检测环境
- [ ] **三阶段存储配额与 Spotlight 清理管理**：按体积/日期清理已转写的冷视频缓存，只留轻量化文本层
- [ ] **图形化抖音发件人白名单勾选器**：直接在 Miso 网页内勾选允许收纳的私信好友

---

## License

[MIT](LICENSE)
