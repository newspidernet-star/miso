# 模型接入指南（本地 0-Key 与云端 API）

Miso 的核心工作台本身**完全不绑定大模型推理**；只有两个地方会调用模型能力：

1. **语音转写（ASR）**：把短视频、播客、录音转成带时间戳的逐字稿。
2. **文字识别（OCR）**：识别图片和视频「框选识字」区域内的文字。

> Miso 不可能也不需要为市面上的每一种模型写死适配代码——只要符合标准接口协议，无论你在本地跑还是调云端 API，改几行 `.env` 就能直接接上。

---

## 一、标准接口协议约定

### 1. ASR 环境变量约定

| 变量 | 说明 | 可选值 / 示例 |
|---|---|---|
| `MISO_ASR_PROVIDER` | ASR 引擎选择 | `local_sherpa`（默认 0-Key）/ `openai_compatible` / `dashscope` / `none` |
| `MISO_ASR_BASE_URL` | OpenAI 兼容接口地址（仅 `openai_compatible`） | `http://127.0.0.1:8000/v1` 或 `https://api.groq.com/openai/v1` |
| `MISO_ASR_API_KEY` | 接口密钥（本地服务可留空） | `sk-...` |
| `MISO_ASR_MODEL` | 模型名 | `whisper-1` / `whisper-large-v3-turbo` / `FunAudioLLM/SenseVoiceSmall` |
| `DASHSCOPE_API_KEY` | 阿里百炼 API Key（仅 `dashscope`） | `sk-...` |
| `MISO_MODEL_MIRROR` | 国内镜像前缀（可选，加速 `local_sherpa` 首次下载） | `https://hf-mirror.com` |

**HTTP 协议约定（`openai_compatible`）**：
Miso 会自动用 `ffmpeg` 将音轨切分为单声道 16 kHz 片段，通过标准 `POST {MISO_ASR_BASE_URL}/audio/transcriptions`（`multipart/form-data`，包含 `file`、`model`、`response_format=verbose_json`）发送请求。如果服务端不支持 `verbose_json`，会自动降级为 `json`。

### 2. OCR 环境变量约定

| 变量 | 说明 | 可选值 / 示例 |
|---|---|---|
| `MISO_OCR_PROVIDER` | OCR 引擎选择 | `local_rapidocr`（默认 0-Key）/ `local_paddleocr` / `openai_vision` / `none` |
| `MISO_OCR_BASE_URL` | Vision API 地址（仅 `openai_vision`） | `http://127.0.0.1:11434/v1` 或 `https://api.openai.com/v1` |
| `MISO_OCR_API_KEY` | 密钥（本地 Ollama 可填 `ollama` 或留空） | `sk-...` |
| `MISO_OCR_MODEL` | 视觉模型名 | `qwen2.5vl:7b` / `gpt-4o-mini` |

**HTTP 协议约定（`openai_vision`）**：
标准 `POST {MISO_OCR_BASE_URL}/chat/completions`，以 `data:image/png;base64,...` 传递图片。

### 3. 一键自检命令

改完 `.env` 后，执行下面这一行命令验证 `ffmpeg`、ASR、OCR 是否就绪：

```bash
python worker.py test-providers
```

---

## 二、本地部署示例（零云端 Key、完全隐私）

> **诚实选型建议**：
> - **语音转写（ASR）和图片 OCR 非常推荐本地跑**：`sherpa-onnx` + `RapidOCR` 都是纯 CPU 也能流畅运行的轻量 ONNX 引擎，几乎零成本、不用申请 Key、也不用把私人语音传到云端。
> - **但日常跟资料深度对话/总结/写短剧结局的「大脑」**：如果你只有普通轻薄本或 2 核服务器，更推荐让你的主 AI 智能体（Claude / Gemini / GPT / DeepSeek 等）通过 MCP 读取 Miso 文本层，效果远好于小参数本地 LLM。

### 本地示例 1：开箱即用零配置（内置默认，推荐）

不需要额外启动任何模型服务，装好依赖即可：

```bash
pip install sherpa-onnx rapidocr-onnxruntime
```

`.env`：

```dotenv
MISO_ASR_PROVIDER=local_sherpa
MISO_MODEL_MIRROR=https://hf-mirror.com
MISO_OCR_PROVIDER=local_rapidocr
```

首次转写视频/音频时，Miso 会自动下载约 228 MB 的 `SenseVoice-Small` INT8 中文+英文+粤语多语种模型到 `data/models/asr/`。

### 本地示例 2：对接本机 `faster-whisper-server` / `whisper.cpp`

如果你已经在独立 GPU 主机或局域网 NAS 上跑了 OpenAI 兼容的 Whisper 服务（如 `speaches` / `faster-whisper-server` / `whisper-server`）：

```dotenv
MISO_ASR_PROVIDER=openai_compatible
MISO_ASR_BASE_URL=http://127.0.0.1:8000/v1
MISO_ASR_API_KEY=local
MISO_ASR_MODEL=Systran/faster-whisper-large-v3
```

### 本地示例 3：用本机 Ollama 视觉模型做框选 OCR

适合识别公式、手写字、复杂表格等传统 OCR 容易漏字的画面：

```bash
ollama pull qwen2.5vl:7b
```

```dotenv
MISO_OCR_PROVIDER=openai_vision
MISO_OCR_BASE_URL=http://127.0.0.1:11434/v1
MISO_OCR_API_KEY=ollama
MISO_OCR_MODEL=qwen2.5vl:7b
```

---

## 三、云端 API 示例（超轻主机 / 追求极致速度）

如果你的服务器只有 1–2 核 CPU、不想在本地占磁盘下模型，直接切到任意一家云端 ASR 即可：

### 云端示例 1：阿里云百炼（中文口播准确率极高）

```dotenv
MISO_ASR_PROVIDER=dashscope
DASHSCOPE_API_KEY=sk-你的百炼密钥
# 可选，默认 qwen3-asr-flash
MISO_DASHSCOPE_ASR_MODEL=qwen3-asr-flash
```

*(内置纯 BGM / 静音片段空响应容错，不会因为视频没有说话而报错卡死。)*

### 云端示例 2：硅基流动 SiliconFlow（国内直连 · SenseVoiceSmall）

```dotenv
MISO_ASR_PROVIDER=openai_compatible
MISO_ASR_BASE_URL=https://api.siliconflow.cn/v1
MISO_ASR_API_KEY=sk-你的密钥
MISO_ASR_MODEL=FunAudioLLM/SenseVoiceSmall
```

### 云端示例 3：Groq / OpenAI Whisper

```dotenv
MISO_ASR_PROVIDER=openai_compatible
MISO_ASR_BASE_URL=https://api.groq.com/openai/v1
MISO_ASR_API_KEY=gsk_你的密钥
MISO_ASR_MODEL=whisper-large-v3-turbo
```

---

## 四、不需要语音转写？

如果你只想把 Miso 当作个人多模态笔记、文件/播客云箱使用，直接关闭自动转写即可：

```dotenv
MISO_ASR_PROVIDER=none
MISO_OCR_PROVIDER=none
```
