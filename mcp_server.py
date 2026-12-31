#!/usr/bin/env python3
"""Zero-dependency standard MCP (Model Context Protocol) stdio server for Miso.

Speaks JSON-RPC 2.0 over stdin/stdout (MCP protocol 2024-11-05) using only Python stdlib,
so Claude Desktop, Claude Code, Codex, Antigravity, Hermes, Cursor, and OpenClaw can
connect to Miso immediately with zero extra pip installs.

Environment variables:
  MISO_BASE_URL    (default: http://127.0.0.1:8788)
  MISO_AUTH_TOKEN  (optional Bearer token when Miso auth gate is enabled)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

APP_ROOT = Path(__file__).resolve().parent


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

SERVER_INFO = {"name": "miso", "version": "0.1.0"}
PROTOCOL_VERSION = "2024-11-05"


def _miso_base_url() -> str:
    return (
        os.environ.get("MISO_BASE_URL")
        or os.environ.get("MISO_PUBLIC_URL")
        or f"http://127.0.0.1:{os.environ.get('MISO_PORT', '8788')}"
    ).strip().rstrip("/")


def _api_request(method: str, path: str, body: dict[str, Any] | None = None, timeout: int = 30) -> dict[str, Any]:
    url = f"{_miso_base_url()}{path}"
    headers = {
        "Accept": "application/json",
        "X-Miso-Client": "miso-mcp",
    }
    token = os.environ.get("MISO_AUTH_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return json.loads(raw)
    except urllib.error.HTTPError as exc:
        err_raw = exc.read().decode("utf-8", errors="replace")
        try:
            err_json = json.loads(err_raw)
            msg = err_json.get("error") or err_raw
        except Exception:
            msg = err_raw
        raise RuntimeError(f"Miso API HTTP {exc.code}: {msg[:300]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"无法连接 Miso 服务 ({_miso_base_url()})：{exc.reason}") from exc


def _fmt_sec(sec: Any) -> str:
    try:
        total = max(0, int(float(sec)))
        return f"{total // 60:02d}:{total % 60:02d}"
    except (TypeError, ValueError):
        return "--:--"


def _format_item_markdown(item: dict[str, Any]) -> str:
    """Format one Miso record into cleanly layered Markdown (Author vs AI vs User)."""
    lines = [f"# {item.get('title') or '未命名记录'}", ""]
    lines.append(f"- **记录 ID**：`{item.get('id')}`")
    if item.get("kind"):
        lines.append(f"- **类型**：{item['kind']}")
    if item.get("author"):
        lines.append(f"- **原作者**：{item['author']}")
    if item.get("created_at"):
        lines.append(f"- **收纳时间**：{item['created_at']}")
    if item.get("source_url"):
        lines.append(f"- **原始链接**：{item['source_url']}")
    user_tags = item.get("user_tags") or []
    author_tags = item.get("author_tags") or []
    if user_tags:
        lines.append("- **本人标签**：" + " ".join(f"#{t}" for t in user_tags))
    if author_tags:
        lines.append("- **原作者标签**：" + " ".join(f"#{t}" for t in author_tags))

    raw_text = str(item.get("raw_text") or "").strip()
    if raw_text:
        lines.extend(["", "## 原文文案 / 正文", "", raw_text])

    timeline = item.get("timeline") or []
    if timeline:
        lines.extend(["", "## 语音逐字稿与画面 OCR", ""])
        for block in timeline:
            txt = str(block.get("text") or "").strip()
            if not txt:
                continue
            ts = f"[{_fmt_sec(block.get('start'))}] " if block.get("start") is not None else ""
            if block.get("source") == "crop_ocr":
                prefix = "[框选 OCR] "
            elif block.get("type") and block.get("type") != "speech":
                prefix = "[画面 OCR] "
            else:
                prefix = ""
            lines.append(f"- {ts}{prefix}{txt}")

    user_notes = item.get("user_notes") or []
    if user_notes:
        lines.extend(["", "## 本人备注（仅供理解用户意图，严禁覆盖）", ""])
        for n in user_notes:
            txt = str(n.get("text") if isinstance(n, dict) else n or "").strip()
            if txt:
                lines.append(f"- {txt}")

    ai_analyses = item.get("ai_analyses") or []
    if ai_analyses:
        lines.extend(["", "## ✦ AI 理解（已有写回）", ""])
        for entry in ai_analyses:
            hdr = entry.get("title") or "AI 理解"
            meta = " · ".join(x for x in (entry.get("source_agent"), entry.get("model"), entry.get("updated_at")) if x)
            lines.append(f"### {hdr} (`{entry.get('id')}`)")
            if meta:
                lines.append(f"_{meta}_")
            lines.append("")
            lines.append(str(entry.get("content") or "").strip())
            lines.append("")

    assets = item.get("assets") or []
    if assets:
        lines.extend(["", "## 附件与媒体（按需调用 get_miso_media 获取下载地址）", ""])
        for a in assets:
            lines.append(f"- `{a.get('asset_id')}` · {a.get('kind')} · {a.get('name')} (available={a.get('available')})")

    return "\n".join(lines).strip()


# ---- Tool implementations ----

def tool_list_miso_recent(args: dict[str, Any]) -> str:
    limit = max(1, min(60, int(args.get("limit") or 15)))
    tag_filter = str(args.get("tag") or "").strip().lstrip("#").lower()
    query = str(args.get("query") or "").strip().lower()
    include_archived = bool(args.get("include_archived", False))

    data = _api_request("GET", "/api/items")
    items = list(data.get("items") or [])
    items.sort(key=lambda x: (x.get("created_at") or "", x.get("id") or ""), reverse=True)

    filtered = []
    for it in items:
        if it.get("draft_status") == "cancelled":
            continue
        if not include_archived and it.get("terminal"):
            continue
        if tag_filter:
            it_tags = [str(t).lower() for t in (it.get("tags") or [])]
            if tag_filter not in it_tags:
                continue
        if query:
            hay = f"{it.get('title') or ''} {it.get('preview') or ''} {it.get('author') or ''} {it.get('id') or ''}".lower()
            if query not in hay:
                continue
        filtered.append({
            "id": it.get("id"),
            "title": (it.get("title") or "").splitlines()[0][:120],
            "kind": it.get("kind"),
            "author": it.get("author") or "",
            "created_at": it.get("created_at"),
            "status": it.get("status"),
            "tags": it.get("tags") or [],
            "user_note_count": it.get("user_note_count") or 0,
            "ai_analysis_count": it.get("ai_analysis_count") or 0,
            "source_url": it.get("source_url"),
        })
        if len(filtered) >= limit:
            break
    return json.dumps({"ok": True, "count": len(filtered), "items": filtered}, ensure_ascii=False, indent=2)


def tool_search_miso(args: dict[str, Any]) -> str:
    q = str(args.get("query") or "").strip()
    limit = max(1, min(60, int(args.get("limit") or 20)))
    qs = urllib.parse.urlencode({"q": q, "limit": limit})
    data = _api_request("GET", f"/api/search?{qs}")
    return json.dumps({
        "ok": True,
        "query": q,
        "total": data.get("total", 0),
        "items": data.get("items") or [],
    }, ensure_ascii=False, indent=2)


def tool_get_miso_item(args: dict[str, Any]) -> str:
    item_id = str(args.get("item_id") or "").strip()
    if not item_id:
        raise RuntimeError("缺少 item_id")
    data = _api_request("GET", f"/api/items/{urllib.parse.quote(item_id, safe='')}")
    item = data.get("item")
    if not isinstance(item, dict):
        raise RuntimeError(f"未找到记录：{item_id}")
    return _format_item_markdown(item)


def tool_get_miso_media(args: dict[str, Any]) -> str:
    item_id = str(args.get("item_id") or "").strip()
    if not item_id:
        raise RuntimeError("缺少 item_id")
    data = _api_request("GET", f"/api/items/{urllib.parse.quote(item_id, safe='')}")
    item = data.get("item")
    if not isinstance(item, dict):
        raise RuntimeError(f"未找到记录：{item_id}")
    base = _miso_base_url()
    assets_out = []
    for a in item.get("assets") or []:
        if not a.get("available"):
            continue
        assets_out.append({
            "asset_id": a.get("asset_id"),
            "kind": a.get("kind"),
            "name": a.get("name"),
            "mime": a.get("mime"),
            "size": a.get("size"),
            "download_url": f"{base}{a['url']}" if a.get("url") else None,
            "preview_url": f"{base}{a['preview_url']}" if a.get("preview_url") else None,
            "live_video_url": f"{base}{a['live_video_url']}" if a.get("live_video_url") else None,
        })
    return json.dumps({
        "ok": True,
        "item_id": item_id,
        "title": item.get("title"),
        "note": "仅在需要查看画面视觉细节时拉取视频/图片原件；纯文本问答请优先使用 get_miso_item。",
        "assets": assets_out,
    }, ensure_ascii=False, indent=2)


def tool_save_miso_ai_analysis(args: dict[str, Any]) -> str:
    item_id = str(args.get("item_id") or "").strip()
    content = str(args.get("content") or "").strip()
    if not item_id or not content:
        raise RuntimeError("item_id 和 content 不能为空")
    payload = {
        "content": content,
        "title": str(args.get("title") or "").strip(),
        "source_agent": str(args.get("source_agent") or "AI Agent").strip(),
        "model": str(args.get("model") or "").strip(),
        "tags": args.get("tags") if isinstance(args.get("tags"), list) else [],
        "analysis_id": str(args.get("analysis_id") or "").strip(),
    }
    data = _api_request("POST", f"/api/items/{urllib.parse.quote(item_id, safe='')}/ai-analysis", body=payload)
    return json.dumps({
        "ok": True,
        "item_id": item_id,
        "analysis": data.get("analysis"),
        "total_ai_analyses": len(data.get("ai_analyses") or []),
    }, ensure_ascii=False, indent=2)


def tool_create_miso_item(args: dict[str, Any]) -> str:
    text = str(args.get("text") or "").strip()
    title = str(args.get("title") or "").strip()
    note = str(args.get("note") or "").strip()
    if not text:
        raise RuntimeError("text 不能为空")
    data = _api_request("POST", "/api/intake", body={"text": text, "title": title, "note": note})
    return json.dumps(data, ensure_ascii=False, indent=2)


TOOLS: list[dict[str, Any]] = [
    {
        "name": "list_miso_recent",
        "description": "列出 Miso 最近收纳的记录摘要（含标题、作者、标签、备注数、AI 理解数与原始链接）。适合先浏览再按 ID 精读。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "description": "返回条数（1-60，默认 15）", "default": 15},
                "tag": {"type": "string", "description": "按标签过滤（可选，不需要带 #）"},
                "query": {"type": "string", "description": "按标题/作者快速过滤（可选）"},
                "include_archived": {"type": "boolean", "description": "是否包含已归档记录（默认 false）", "default": False},
            },
        },
    },
    {
        "name": "search_miso",
        "description": "全文搜索 Miso 中的标题、标签、作者、本人备注、✦ AI 理解、框选 OCR、语音逐字稿与正文。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索关键词（支持空格分词与 #标签）"},
                "limit": {"type": "integer", "description": "最多返回条数（默认 20）", "default": 20},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_miso_item",
        "description": "读取单条 Miso 记录的完整分层 Markdown（原作者文案 / 语音逐字稿 / 框选 OCR / ✦ AI 理解 / 本人备注）。90% 的总结、对比、续写任务应优先使用本工具。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "item_id": {"type": "string", "description": "Miso 记录 ID（如 wx-20261231-180000-a1b2c3）"},
            },
            "required": ["item_id"],
        },
    },
    {
        "name": "get_miso_media",
        "description": "获取单条记录的原始视频/音频/图片/选帧下载地址。仅在需要分析画面细节、UI 构图或表情动作时按需调用。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "item_id": {"type": "string", "description": "Miso 记录 ID"},
            },
            "required": ["item_id"],
        },
    },
    {
        "name": "save_miso_ai_analysis",
        "description": "将 AI 的总结、拆解、事实核查或短剧续写沉淀回写到 Miso 专属的「✦ AI 理解」分层中。严格不覆盖原作者文案和用户本人备注。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "item_id": {"type": "string", "description": "Miso 记录 ID"},
                "content": {"type": "string", "description": "Markdown 格式的 AI 理解正文"},
                "title": {"type": "string", "description": "可选小标题（如「核心拆解」或「爽文续写结局」）"},
                "source_agent": {"type": "string", "description": "写入来源智能体名称（如 Claude Code / Hermes / Codex）"},
                "model": {"type": "string", "description": "使用的模型名称（可选）"},
                "tags": {"type": "array", "items": {"type": "string"}, "description": "可选 AI 建议标签（不污染手动标签）"},
                "analysis_id": {"type": "string", "description": "传入已有 analysis_id 可原位更新（可选）"},
            },
            "required": ["item_id", "content"],
        },
    },
    {
        "name": "create_miso_item",
        "description": "向 Miso 写入一条新的文本/链接/Markdown 笔记记录（例如把智能体整理的资料或播客文稿推送到 Miso 供随时回看）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "正文内容或链接（支持 Markdown）"},
                "title": {"type": "string", "description": "可选标题"},
                "note": {"type": "string", "description": "可选本人备注"},
            },
            "required": ["text"],
        },
    },
]

TOOL_HANDLERS = {
    "list_miso_recent": tool_list_miso_recent,
    "search_miso": tool_search_miso,
    "get_miso_item": tool_get_miso_item,
    "get_miso_media": tool_get_miso_media,
    "save_miso_ai_analysis": tool_save_miso_ai_analysis,
    "create_miso_item": tool_create_miso_item,
}


def handle_rpc(msg: dict[str, Any]) -> dict[str, Any] | None:
    method = msg.get("method")
    req_id = msg.get("id")
    params = msg.get("params") or {}

    # Notifications have no id and expect no response
    if method == "notifications/initialized" or (req_id is None and str(method or "").startswith("notifications/")):
        return None

    def ok(result: Any) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "result": result}

    def err(code: int, message: str) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}

    if method == "initialize":
        client_ver = params.get("protocolVersion") or PROTOCOL_VERSION
        return ok({
            "protocolVersion": client_ver,
            "capabilities": {"tools": {}},
            "serverInfo": SERVER_INFO,
        })
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": TOOLS})
    if method == "tools/call":
        tool_name = str(params.get("name") or "")
        tool_args = params.get("arguments") or {}
        handler = TOOL_HANDLERS.get(tool_name)
        if not handler:
            return err(-32601, f"Unknown tool: {tool_name}")
        try:
            text_out = handler(tool_args)
            return ok({"content": [{"type": "text", "text": text_out}], "isError": False})
        except Exception as exc:
            return ok({"content": [{"type": "text", "text": f"Error: {exc}"}], "isError": True})

    return err(-32601, f"Method not found: {method}")


def serve_stdio() -> None:
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
            continue
        resp = handle_rpc(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


def main() -> None:
    parser = argparse.ArgumentParser(description="Miso MCP stdio server")
    parser.add_argument("--smoke", action="store_true", help="Run a quick connectivity test against Miso HTTP API")
    args = parser.parse_args()
    if args.smoke:
        health = _api_request("GET", "/api/health")
        recent = json.loads(tool_list_miso_recent({"limit": 5}))
        print(json.dumps({"ok": True, "base_url": _miso_base_url(), "health": health, "recent_count": recent["count"]}, ensure_ascii=False, indent=2))
        return
    serve_stdio()


if __name__ == "__main__":
    main()
