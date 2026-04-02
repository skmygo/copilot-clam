# 設定

## 概述

copilot-clam 的所有設定透過環境變數管理，使用 [python-dotenv](https://github.com/theskumar/python-dotenv) 從專案根目錄的 `.env` 檔案載入。

## 設定方式

```bash
cp .env.example .env
# 編輯 .env 填入您的值
```

## 環境變數

### 模型

| 變數 | 預設值 | 說明 |
|------|--------|------|
| `COPILOT_MODEL` | `claude-sonnet-4.6` | 主對話工作階段使用的 AI 模型。支援您的 Copilot 訂閱或 BYOK 供應商所提供的任何模型。 |

### 沙箱

| 變數 | 預設值 | 說明 |
|------|--------|------|
| `SANDBOX_ENABLED` | `false` | 設為 `true` 時，限制代理的寫入/編輯操作在 `SANDBOX_DIR` 內。讀取權限不受限制。 |
| `SANDBOX_DIR` | `./workspace` | 沙箱啟用時代理被限制的目錄。若不存在會自動建立。 |

### Langfuse（可觀測性）

| 變數 | 預設值 | 說明 |
|------|--------|------|
| `LANGFUSE_HOST` | _（空白）_ | Langfuse 伺服器 URL。託管服務請使用 `https://cloud.langfuse.com`，或填入您的自架 URL。 |
| `LANGFUSE_PUBLIC_KEY` | _（空白）_ | Langfuse 公開 API 金鑰（以 `pk-lf-` 開頭）。 |
| `LANGFUSE_SECRET_KEY` | _（空白）_ | Langfuse 密鑰 API 金鑰（以 `sk-lf-` 開頭）。 |

### 心跳

| 變數 | 預設值 | 說明 |
|------|--------|------|
| `HEARTBEAT_ENABLED` | `false` | 啟用週期性背景任務執行。 |
| `HEARTBEAT_INTERVAL` | `10` | 心跳執行間隔，單位為**分鐘**。內部會轉換為秒。 |

心跳從專案根目錄的 `HEARTBEAT.md` 讀取任務清單。

### 記憶

| 變數 | 預設值 | 說明 |
|------|--------|------|
| `MEMORY_ENABLED` | `false` | 啟用跨工作階段記憶。啟用後，對話在結束時會被摘要，並在下次啟動時載入。 |
| `MEMORY_FILE` | `./memory.json` | 記憶 JSON 檔案的路徑。啟動時會解析為絕對路徑。 |
| `MEMORY_MAX_ENTRIES` | `50` | 最大記憶條目數。超過此限制時移除最舊的條目（FIFO）。 |
| `MEMORY_FETCH_RECENT` | `5` | 每個工作階段載入至系統訊息的近期記憶條目數。 |
| `MEMORY_SUMMARY_MODEL` | `gpt-5.4-mini` | 用於對話摘要的輕量模型。在獨立工作階段中執行以降低成本。 |

## 內部常數

以下常數定義在 `config.py` 中，無法透過環境變數設定：

| 常數 | 值 | 說明 |
|------|-----|------|
| `MAX_RETRIES` | `10` | 發送失敗的最大重試次數 |
| `RETRY_DELAY` | `2` | 重試間隔秒數 |
| `HEARTBEAT_FILE` | `HEARTBEAT.md` | 心跳任務清單的路徑 |

## 工作階段設定

`SESSION_CONFIG` 字典由上述設定構建：

```python
SESSION_CONFIG = {
    "model": COPILOT_MODEL,
    "on_permission_request": PermissionHandler.approve_all,
    "skill_directories": ["./.claude/skills"],
    "infinite_sessions": {
        "enabled": True,
        "background_compaction_threshold": 0.70,
        "buffer_exhaustion_threshold": 0.80,
    },
}
```

當 `SANDBOX_ENABLED=true` 時，會新增以下設定：

```python
SESSION_CONFIG["working_directory"] = SANDBOX_DIR
SESSION_CONFIG["hooks"] = {
    "on_pre_tool_use": create_pre_tool_hook(SANDBOX_DIR),
}
```

## 擴展設定

若要新增自定義設定：

1. 在 `.env.example` 中新增變數並附上說明
2. 在 `config.py` 中使用 `os.environ.get()` 讀取
3. 匯出常數供其他模組使用

## 範例 .env

```bash
# 模型
COPILOT_MODEL=claude-sonnet-4.6

# 沙箱
SANDBOX_ENABLED=false
SANDBOX_DIR=./workspace

# Langfuse
LANGFUSE_HOST=https://cloud.langfuse.com
LANGFUSE_PUBLIC_KEY=pk-lf-xxxxxxxxxxxx
LANGFUSE_SECRET_KEY=sk-lf-xxxxxxxxxxxx

# 心跳
HEARTBEAT_ENABLED=true
HEARTBEAT_INTERVAL=5

# 記憶
MEMORY_ENABLED=true
MEMORY_FILE=./memory.json
MEMORY_MAX_ENTRIES=100
MEMORY_FETCH_RECENT=10
MEMORY_SUMMARY_MODEL=gpt-5.4-mini
```
