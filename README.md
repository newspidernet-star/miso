<div align="center">
  <br />
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/miso-logo-dark.svg" />
    <source media="(prefers-color-scheme: light)" srcset="assets/miso-logo.svg" />
    <img src="assets/miso-logo.svg" alt="Miso" width="200" />
  </picture>
  <p>
    <strong>自托管的抖音转发收纳台与个人多模态资料箱</strong><br />
    刷抖音时随手私信转发，自动下载无水印原件、转出语音逐字稿并支持画面框选识字；<br />
    接入 MCP 后，你的 AI 智能体可以直接读懂你收藏的视频、图文、播客与备注。
  </p>
  <p>
    <img src="https://img.shields.io/badge/v0.1.0-152256?style=flat-square" alt="v0.1.0" />
    <img src="https://img.shields.io/badge/Python-3.10%2B-0880F7?style=flat-square" alt="Python 3.10+" />
    <img src="https://img.shields.io/badge/Core-Zero%20Deps-475569?style=flat-square" alt="Zero Deps Core" />
    <img src="https://img.shields.io/badge/MCP-stdio-0880F7?style=flat-square" alt="MCP" />
    <img src="https://img.shields.io/badge/License-MIT-64748b?style=flat-square" alt="MIT" />
  </p>
  <p>
    <a href="#核心体验从刷抖音到交给-ai">核心体验</a> ·
    <a href="#安装与启动">安装与启动</a> ·
    <a href="#接入抖音私信转发">接入抖音</a> ·
    <a href="#连接-ai-智能体mcp">连接 MCP</a> ·
    <a href="docs/setup-and-ops.md">运维与排障</a> ·
    <a href="docs/models.md">模型配置</a>
  </p>
</div>

<br />

<p align="center">
  <img src="docs/screenshots/miso-detail.png" alt="Miso 抖音视频详情、语音逐字稿与框选识字" width="100%" />
</p>

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/miso-spotlight.png" alt="Spotlight 全局搜索" width="100%" /><br />
      <sub><code>Ctrl+K</code> Spotlight 全文检索（标题、备注、逐字稿、框选 OCR）</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/miso-podcast.png" alt="播客音频与文件收纳" width="100%" /><br />
      <sub>不止于抖音：同样支持播客音频、PDF、文档与笔记收纳</sub>
    </td>
  </tr>
</table>

## 核心体验：从刷抖音到交给 AI

刷抖音时收藏夹几乎都会吃灰——视频里讲过的观点搜不到、暂停画面里的文字抄不动，想发给 AI 讨论还得自己复述半天。Miso 做的就是把「刷到」和「用起来」之间的阻力打平：

```text
手机刷抖音 → 私信转发给接收号 → Miso 自动下载原件（视频 / 图文 / 实况）
          → 自动清洗标题与标签 + 提取语音逐字稿 + 随时框选画面识字
          → 本地全文秒搜，或通过 MCP 直接交给你的 AI 智能体阅读和讨论
```

- **随手转发即入库，零整理负担**：刷到干货、设计参考、教程切片或图文实况，在抖音里顺手点一下「转发私信」，无需复制链接、无需切 App。几秒到几分钟后，原件和带时间戳的完整逐字稿就已经躺在 Miso 里。
- **画面框选识字（0 Token）**：遇到视频里一闪而过的代码、书单、参数表或截图文字，暂停后直接拖框识别并自动复制，识别结果同时进入全文搜索索引。
- **反杀断章引流的 AI 短剧**：刷到演到一半故意断章、诱导去小程序充值的 AI 短剧，转发给 Miso 转出完整台词后，直接让接上 MCP 的智能体读完接着聊——「咱俩自己写结局，想让谁后悔就让谁后悔，想让谁跪就让谁跪。」
- **不止于抖音，也能当云端多模态资料箱**：哪怕把 `MISO_ENABLE_DOUYIN=0` 关掉，Miso 同样适合作为个人云端资料箱——把 AI 生成的播客音频、PDF、Office 文档、截图和随手备注收在一起，在手机和电脑之间随时回听、查阅和检索。

## 使用方式

| 方式 | 适用环境 | 说明 |
|---|---|---|
| **服务器网页端（公网访问）** | 家庭服务器 / NAS / 轻量云主机 | 配合手机刷抖音转发最顺手的方式。设置 `MISO_AUTH_TOKEN` 与反向代理（Caddy / Nginx / Cloudflare Tunnel）后，手机随时转发、外出打开网页直接看转写和听 AI 播客，并与云端智能体共享同一份资料库。 |
| **本地网页端** | 个人电脑（Windows / macOS / Linux） | 启动后访问 `http://127.0.0.1:8788`，默认免登录，全部数据与原件保存在本地硬盘。 |
| **独立桌面端** *(规划中)* | 桌面常驻小窗用户 | 计划在后续版本提供独立桌面壳、克制的深色外描边与专属启动动画。 |

## 安装与启动

### 方式一：交给你的 AI 智能体协助部署（推荐）

仓库内附带完整的引导式安装与运维说明 [`skills/miso/SKILL.md`](skills/miso/SKILL.md)。把下面这段提示复制给 Claude Code、Codex、Hermes、Antigravity、Meta Muse 或 OpenClaw，它会按你的系统环境安装、带你扫码登录抖音、锁定白名单，并学会后续怎么查日志、处理掉线和补扫漏收的视频：

```text
请帮我部署仓库 https://github.com/newspidernet-star/miso 。
先完整阅读仓库中的 skills/miso/SKILL.md 和 .env.example，然后按流程一步步带我完成：
1. 先问我运行环境、是否开启抖音私信转发、语音转写走默认 0-Key 本地还是已有 API；
2. 帮我安装依赖、生成 .env（公网部署时生成强随机 MISO_AUTH_TOKEN）并跑通 python worker.py test-providers；
3. 指导我完成抖音接收号扫码登录、转发测试视频锁定白名单，并跑通第一条入库；
4. 帮我把 mcp_server.py 接入你的 MCP 配置，并记住掉线重登、补扫漏发（backfill）与查日志的方法。
```

### 方式二：手动安装

前置条件：Python 3.10+、`ffmpeg`（用于音轨提取与视频抽帧）。核心服务与 MCP 服务端仅依赖 Python 标准库。

```bash
git clone https://github.com/newspidernet-star/miso.git
cd miso
cp .env.example .env

# 建议使用独立 .venv 虚拟环境，不污染全局 Python
python -m venv .venv
# Windows: .venv\Scripts\activate   |   macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt

# 检查环境并启动
python worker.py test-providers
python server.py --host 127.0.0.1 --port 8788
```

Windows 可直接运行 `start-miso.bat`，macOS / Linux 可运行 `./start-miso.sh`（两者均会自动优先使用 `.venv` 中的 Python）。

## 接入抖音私信转发

连接抖音是 Miso 最核心的日常用法。建议准备一个不常用的抖音小号作为「接收号」，平时用主力账号刷到好内容直接私信转发给它：

1. **安装浏览器内核**：`playwright install chromium`
2. **在 `.env` 开启抖音采集**（默认推荐 `interval` 间歇模式，空闲零占用；内存宽裕的服务器可选 `realtime` 实时秒收）：

```dotenv
MISO_ENABLE_DOUYIN=1
MISO_DOUYIN_MODE=interval
MISO_DOUYIN_POLL_MINUTES=10
```

3. **登录接收号**：运行 `python -m douyin login` 扫码登录；如果部署在无桌面的 Linux 服务器上，可以直接在 Miso 网页右上角「系统体检 → 抖音接收台」里原地扫码或拖动滑块完成验证。
4. **锁定发送人白名单**：运行 `python -m douyin list-chats` 查看私信会话，把允许自动收纳的账号（例如你自己的主力号）填进 `.env` 的 `MISO_DOUYIN_ALLOWED_SENDERS`。**白名单为空时默认拒收所有消息**，避免陌生人私信和系统通知混进资料库。
5. **启动采集**：`python -m douyin run`

### 掉线重登、补扫漏发与日常排障

| 常见需求 | 命令 / 入口 |
|---|---|
| 抖音登录过期或弹滑块 | 网页右上角「系统体检 → 抖音接收台」原地扫码/拖滑块（桌面端亦可运行 `python -m douyin login`） |
| 掉线期间漏收的视频补扫（自动去重） | `python -m douyin backfill --hours 24`（或直接重新转发） |
| 查看抖音采集状态与最近日志 | `python -m douyin status` / `python -m douyin logs -n 50` |
| 查看并重试失败的下载或语音转写 | `python worker.py retry-failed` / `python worker.py retry-failed --run` |

完整的安装细节、`systemd` 后台常驻模板与错误码速查见 **[`docs/setup-and-ops.md`](docs/setup-and-ops.md)**。

*(如果不使用抖音转发，保持 `MISO_ENABLE_DOUYIN=0` 即可，Miso 会自动隐藏抖音接收台入口，作为纯多模态资料箱运行。)*

## 连接 AI 智能体（MCP）

`mcp_server.py` 基于纯 Python 标准库实现标准 MCP stdio 协议，无需额外安装 SDK。在客户端 MCP 配置中加入：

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

提供的 5 个工具遵循「90% 纯文本优先、10% 按需拉媒体」的分工原则：

| 工具 | 用途 |
|---|---|
| `list_miso_recent` | 按时间列出近期转发与收纳摘要（支持按标签、关键词过滤） |
| `search_miso` | 全文搜索标题、标签、作者、本人备注、逐字稿与框选 OCR |
| `get_miso_item` | 读取单条记录的分层 Markdown（原作者文案 / 逐字稿 / OCR / 本人备注） |
| `get_miso_media` | 按需获取视频、音频、图片与选帧原件地址（仅需要看画面细节时调用） |
| `create_miso_item` | 从智能体向 Miso 写入新笔记、链接或整理好的文稿 |

将 [`skills/miso/SKILL.md`](skills/miso/SKILL.md) 一并配置给智能体，可获得更稳定的调用习惯。

## 模型配置

语音转写（ASR）默认使用本地 0-Key 的 `sherpa-onnx`（SenseVoice INT8），图片与框选 OCR 默认使用本地 `RapidOCR`；两者均支持通过 `.env` 切换为 OpenAI 兼容接口（如 Groq、SiliconFlow、OpenAI、本机 `faster-whisper-server`、`whisper.cpp`、Ollama Vision）或阿里云百炼（`dashscope`），也可设为 `none` 关闭。

完整协议说明与本地 / 云端配置样例见 **[`docs/models.md`](docs/models.md)**。

## 设计取舍与资源实测

### 针对抖音内容的整理原则

- **标题清洗**：自动剔除抖音分享口令、冗余 URL 与尾部截断的半个 `#tag`，同时保留原作者的换行结构与完整文案。
- **标签来源隔离**：将原作者自带的流量标签（`author_tags`）与本人手动标签（`user_tags`）分开存储，不让 `#热门 #推荐` 污染个人分类。
- **原文与本人备注分层**：原始文案、逐字稿与框选 OCR 忠实留存；个人想法与时间戳便签独立存放在 `user_notes`，互不覆盖。

### 抖音无头浏览器真实资源占用（2C8G Linux 实测）

开启抖音私信采集前，建议先了解 Chromium 在真实服务器上的资源消耗。此前曾按经验估算「停留在空白页并拦截视频流后仅占 300–400 MB」，但在 **2 核 8 GB Linux 服务器**上通过 `/proc/smaps` 连续实测 18 分钟后，实测数据如下：即使停留在 `/user/self` 且拦截全部视频 CDN，抖音网页 SPA 冷启动仍需约 `860 MB`，运行十几分钟后会上升至约 `1.5 GB` 内存与约 `35%` CPU。

因此采集器提供两种模式按硬件自选：

| 模式 | `.env` 配置 | 实测资源占用（2C8G） | 同步延迟 | 适用设备 |
|---|---|---|---|---|
| **Route B：间歇唤醒** *(默认)* | `MISO_DOUYIN_MODE=interval` | 空闲 `0 MB` / `0%` CPU；唤醒扫描约 10 秒后完全退出 | 按间隔（默认 10 分钟），支持 `--once` 手动触发 | 轻薄本、2 核云主机、Meta Muse |
| **Route A：实时常驻** | `MISO_DOUYIN_MODE=realtime` | 常驻约 `0.9 – 1.6 GB` 内存 + `~35%` CPU，配合每 2 小时优雅重启回收内存 | 秒级入库 | 内存宽裕的家庭服务器 / 台式机 / NAS |

> **Linux `systemd` 部署注意**：为 Route A 浏览器服务配置 cgroup 限制时，不建议设置 `MemoryHigh` 软限（触顶后内核反复节流容易导致 Chromium 进入不可响应状态且不自动重启）。建议使用 `MemoryMax=1800M`、`MemorySwapMax=128M` 搭配 `Restart=on-failure` 与周期优雅重启。

<details>
<summary>在 Meta Muse 或轻量 Linux 云沙盒部署的 4 条注意事项</summary>

1. 使用 `playwright install chromium` 独立管理的浏览器内核，不与桌面常用浏览器共用 Profile。
2. 默认保持 `MISO_DOUYIN_MODE=interval`（Route B），空闲时零内存占用。
3. 安装中文字体（如 `fonts-noto-cjk`）并设置 `TZ=Asia/Shanghai`，避免扫码页和验证码出现乱码。
4. 若云主机出口为海外 IP，首次登录抖音可能会触发一次滑块验证，可在 Miso「抖音接收台」内完成，或通过 `MISO_DOUYIN_PROXY` 配置代理。

</details>

## 后续规划

以下内容将在实际使用验证后再逐步推进：

- [ ] 独立桌面端壳层（Tauri / Electron），含深色外描边与独立窗口启动动画
- [ ] 网页内首次启动引导页（模型自检与模式切换）
- [ ] 存储配额管理与冷媒体清理（保留文本层、按需清理大视频缓存）
- [ ] 网页端抖音发件人白名单勾选界面

## License

[MIT](LICENSE)
