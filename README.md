<div align="center">
  <br />
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/miso-logo-dark.svg" />
    <source media="(prefers-color-scheme: light)" srcset="assets/miso-logo.svg" />
    <img src="assets/miso-logo.svg" alt="Miso" width="200" />
  </picture>
  <p>
    <strong>面向个人与 AI 智能体的自托管多模态资料箱</strong><br />
    收纳短视频、播客、图片、文档与随手备注，沉淀为可检索的本地文本层，并通过 MCP 供任意智能体直接读取。
  </p>
  <p>
    <img src="https://img.shields.io/badge/v0.1.0-152256?style=flat-square" alt="v0.1.0" />
    <img src="https://img.shields.io/badge/Python-3.10%2B-0880F7?style=flat-square" alt="Python 3.10+" />
    <img src="https://img.shields.io/badge/Core-Zero%20Deps-475569?style=flat-square" alt="Zero Deps Core" />
    <img src="https://img.shields.io/badge/MCP-stdio-0880F7?style=flat-square" alt="MCP" />
    <img src="https://img.shields.io/badge/License-MIT-64748b?style=flat-square" alt="MIT" />
  </p>
  <p>
    <a href="#使用场景">使用场景</a> ·
    <a href="#安装与启动">安装与启动</a> ·
    <a href="#连接-ai-智能体mcp">连接 MCP</a> ·
    <a href="#可选开启抖音私信采集">抖音采集</a> ·
    <a href="#设计取舍与资源实测">设计取舍与资源实测</a> ·
    <a href="docs/models.md">模型配置</a>
  </p>
</div>

<br />

<p align="center">
  <img src="docs/screenshots/miso-detail.png" alt="Miso 视频详情、语音逐字稿与框选识字" width="100%" />
</p>

<table>
  <tr>
    <td width="50%" align="center">
      <img src="docs/screenshots/miso-podcast.png" alt="播客音频与转写" width="100%" /><br />
      <sub>播客音频、文件收纳与逐字稿展开</sub>
    </td>
    <td width="50%" align="center">
      <img src="docs/screenshots/miso-spotlight.png" alt="Spotlight 全局搜索" width="100%" /><br />
      <sub><code>Ctrl+K</code> Spotlight 全文检索（标题、备注、逐字稿、框选 OCR）</sub>
    </td>
  </tr>
</table>

## 使用场景

日常刷到的视频、截图和 AI 生成的播客往往散落在不同软件里，收藏之后很难再搜到，想让 AI 帮着看又得手动复述一遍。Miso 把这些多模态内容统一收进本地目录，自动转成结构化文本层，同时保持阅读界面克制、干净。

- **短视频转逐字稿与框选识字**：自动下载音视频并提取带时间戳的语音逐字稿；在视频暂停画面或任意图片上拖框即可局部 OCR 并自动复制，适合摘录代码、表格、书单或 PPT。
- **反杀断章引流的 AI 短剧**：刷到演到一半断章、引导去小程序充值的 AI 短剧，转发给 Miso 转出完整台词后，直接让接上 MCP 的智能体读完接着聊——「咱俩自己写结局，想让谁后悔就让谁后悔，想让谁跪就让谁跪。」
- **不只是抖音，也是私人云端多模态资料箱**：把 `MISO_ENABLE_DOUYIN=0` 关掉后，Miso 可以完全作为独立的个人资料箱使用——把 AI 生成的播客音频、长文调研、PDF、Office 文档、截图和随手备注都放进来，配合公网访问在手机和电脑之间随时回听、回看与检索。

## 使用方式

| 方式 | 适用环境 | 说明 |
|---|---|---|
| **本地网页端** | 个人电脑（Windows / macOS / Linux） | 启动后访问 `http://127.0.0.1:8788`，默认免登录，全部数据留在本地硬盘。 |
| **服务器网页端（公网访问）** | 家庭服务器 / NAS / 轻量云主机 | 配置 `MISO_AUTH_TOKEN` 与反向代理（Caddy / Nginx / Cloudflare Tunnel），即可在手机、电脑与云端智能体之间共享同一份资料箱与播客库，是日常体验最顺手的方式。 |
| **独立桌面端** *(规划中)* | 桌面常驻小窗用户 | 计划在后续版本提供独立桌面壳、克制的深色外描边与专属启动动画。 |

## 安装与启动

### 方式一：交给你的 AI 智能体协助部署（推荐）

仓库内附带标准说明 [`skills/miso/SKILL.md`](skills/miso/SKILL.md)。把下面这段提示复制给 Claude Code、Codex、Hermes、Antigravity、Meta Muse 或 OpenClaw 即可：

```text
请帮我部署仓库 https://github.com/newspidernet-star/miso 。
先阅读仓库中的 skills/miso/SKILL.md 和 .env.example，然后按我的环境完成：
1. 克隆仓库并安装依赖（默认使用本地 0-Key 方案 local_sherpa + local_rapidocr，或按我提供的 API 配置）；
2. 生成 .env（若部署在公网服务器，请同时生成强随机 MISO_AUTH_TOKEN）；
3. 运行 python worker.py test-providers 检查依赖与模型配置；
4. 启动服务并将 mcp_server.py 接入你的 MCP 配置。
```

### 方式二：手动安装

前置条件：Python 3.10+、`ffmpeg`（用于音轨提取与视频抽帧）。核心服务与 MCP 服务端仅依赖 Python 标准库。

```bash
git clone https://github.com/newspidernet-star/miso.git
cd miso
cp .env.example .env

# 安装默认本地 0-Key 语音转写与 OCR 依赖（仅收纳文字/文档时可跳过）
pip install -r requirements.txt

# 检查环境并启动
python worker.py test-providers
python server.py --host 127.0.0.1 --port 8788
```

Windows 可直接运行 `start-miso.bat`，macOS / Linux 可运行 `./start-miso.sh`。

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
| `list_miso_recent` | 按时间列出近期记录摘要（支持按标签、关键词过滤） |
| `search_miso` | 全文搜索标题、标签、作者、本人备注、逐字稿与框选 OCR |
| `get_miso_item` | 读取单条记录的分层 Markdown（原作者文案 / 逐字稿 / OCR / 本人备注） |
| `get_miso_media` | 按需获取视频、音频、图片与选帧原件地址（仅需要看画面细节时调用） |
| `create_miso_item` | 从智能体向 Miso 写入新笔记、链接或整理好的文稿 |

将 [`skills/miso/SKILL.md`](skills/miso/SKILL.md) 一并配置给智能体，可获得更稳定的调用习惯。

## 可选：开启抖音私信采集

抖音采集默认关闭（`MISO_ENABLE_DOUYIN=0`）。如需通过转发私信自动入库：

1. 安装浏览器内核：`playwright install chromium`
2. 在 `.env` 开启采集开关并选择资源模式：

```dotenv
MISO_ENABLE_DOUYIN=1
MISO_DOUYIN_MODE=interval
MISO_DOUYIN_POLL_MINUTES=10
```

3. 扫码登录：`python -m douyin login`（服务器无桌面环境可在 Miso 网页右上角「系统体检 → 抖音接收台」原地扫码或拖动滑块）
4. 配置发送人白名单：运行 `python -m douyin list-chats` 查看私信会话，将允许收纳的账号填入 `.env` 的 `MISO_DOUYIN_ALLOWED_SENDERS`。**白名单为空时默认拒收全部消息**，避免陌生人私信与系统通知污染资料库。
5. 启动采集：`python -m douyin run`

## 模型配置

语音转写（ASR）默认使用本地 0-Key 的 `sherpa-onnx`（SenseVoice INT8），图片与框选 OCR 默认使用本地 `RapidOCR`；两者均支持通过 `.env` 切换为 OpenAI 兼容接口（如 Groq、SiliconFlow、OpenAI、本机 `faster-whisper-server`、`whisper.cpp`、Ollama Vision）或阿里云百炼（`dashscope`），也可设为 `none` 关闭。

完整协议说明与本地 / 云端配置样例见 **[`docs/models.md`](docs/models.md)**。

## 设计取舍与资源实测

### 内容整理原则

- **标题清洗**：自动剔除抖音分享口令、冗余 URL 与尾部截断的半个 `#tag`，同时保留原作者的换行结构与完整文案。
- **标签来源隔离**：将原作者自带标签（`author_tags`）与本人手动标签（`user_tags`）分开存储，避免流量标签混入个人分类。
- **原文与本人备注分层**：原始文案、逐字稿与 OCR 忠实留存；个人想法与时间戳便签独立存放在 `user_notes`，互不覆盖。

### 无头浏览器真实资源占用（2C8G Linux 实测）

如果开启可选的抖音私信采集，建议先了解 Chromium 在真实服务器上的资源消耗。此前曾按经验估算「停留在空白页并拦截视频流后仅占 300–400 MB」，但在 **2 核 8 GB Linux 服务器**上通过 `/proc/smaps` 连续实测 18 分钟后，实测数据如下：即使停留在 `/user/self` 且拦截全部视频 CDN，抖音网页 SPA 冷启动仍需约 `860 MB`，运行十几分钟后会上升至约 `1.5 GB` 内存与约 `35%` CPU。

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
