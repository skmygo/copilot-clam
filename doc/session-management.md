# 工作階段管理

## 概述

工作階段管理負責處理 Copilot SDK 工作階段的生命週期：建立、恢復、訊息傳遞、錯誤恢復與事件驅動的回應收集。

## 元件

### ResponseWaiter

事件驅動的機制，等待工作階段進入閒置狀態並收集最後一則助手訊息。與 `send_and_wait()` 不同，它**沒有逾時限制** — 會等待直到完成。

```python
class ResponseWaiter:
    def handle_event(self, event):
        # 擷取 ASSISTANT_MESSAGE，在 SESSION_IDLE 時發訊號
        # 在 SESSION_ERROR 時拋出例外

    async def wait(self):
        # 阻塞直到 SESSION_IDLE，回傳擷取的回應

    def reset(self):
        # 清除狀態以進行下一次發送-等待循環
```

**為什麼不使用 `send_and_wait()`？**
- `send_and_wait()` 有預設 60 秒的逾時限制
- 複雜的工具執行（檔案操作、指令執行）可能需要更長時間
- 事件驅動的方式更靈活且不會遺失回應

### 工作階段建立

```python
async def create_new_session(client, waiter, session_id=None, tracer=None, system_message=None):
```

- 若未提供則產生基於 UUID 的 `session_id`
- 套用 `SESSION_CONFIG`（模型、權限、技能、無限工作階段、沙箱攔截鉤子）
- 註冊 waiter 和可選的 tracer 作為事件處理器

### 工作階段恢復

```python
async def resume_or_create_session(client, session_id, waiter, tracer=None, system_message=None):
```

- 嘗試透過 ID 恢復現有工作階段
- 失敗時退回建立新的工作階段
- 恢復成功時保留對話歷史

### 帶重試的發送

```python
async def send_with_retry(client, session, session_id, prompt, waiter, tracer=None):
```

具備自動恢復功能的核心訊息傳遞函式：

```
send(prompt)
    │
    ├── 成功 → 回傳 (session, session_id, response)
    │
    └── 失敗
         │
         ├── 工作階段遺失？ → resume_or_create_session() → 重試
         │
         ├── 其他錯誤，嘗試次數 < MAX_RETRIES → sleep(RETRY_DELAY) → 重試
         │
         └── 達到 MAX_RETRIES → 回傳 (session, session_id, None)
```

**重試參數：**
| 參數 | 預設值 | 說明 |
|------|--------|------|
| `MAX_RETRIES` | `10` | 最大重試次數 |
| `RETRY_DELAY` | `2` | 重試間隔秒數 |

### 工作階段遺失偵測

```python
def is_session_lost(error: Exception) -> bool:
```

偵測「工作階段未找到」或「工作階段已過期」錯誤，觸發自動工作階段恢復。

## 事件流

對於單則使用者訊息，事件序列如下：

```
session.send(prompt)
    │
    ▼
USER_MESSAGE              → 建立追蹤
ASSISTANT_TURN_START      → 開啟輪次跨度
ASSISTANT_USAGE           → 緩衝 Token/成本
TOOL_EXECUTION_START      → 開啟工具跨度（若使用工具）
TOOL_EXECUTION_COMPLETE   → 關閉工具跨度
ASSISTANT_USAGE           → 緩衝 Token/成本（工具後）
ASSISTANT_MESSAGE         → ResponseWaiter 擷取回應
ASSISTANT_TURN_END        → 關閉輪次跨度
SESSION_IDLE              → ResponseWaiter 發出完成訊號
```

若模型使用工具後又產生後續回應，可能會出現多個輪次。

## 工作階段設定

`SESSION_CONFIG` 字典（來自 `config.py`）包含：

```python
SESSION_CONFIG = {
    "model": "claude-sonnet-4.6",           # AI 模型
    "on_permission_request": approve_all,    # 自動核准所有工具使用
    "skill_directories": ["./.claude/skills"],  # 技能探索路徑
    "infinite_sessions": {
        "enabled": True,
        "background_compaction_threshold": 0.70,  # 70% 時開始壓縮
        "buffer_exhaustion_threshold": 0.80,      # 80% 時為硬性限制
    },
    # 當 SANDBOX_ENABLED 時：
    "working_directory": SANDBOX_DIR,
    "hooks": {"on_pre_tool_use": pre_tool_hook},
}
```

### 無限工作階段

啟用時，Copilot SDK 會自動管理上下文視窗限制：

- 達到 **70% 使用量**（背景壓縮閾值）時：在背景開始壓縮較舊的訊息
- 達到 **80% 使用量**（緩衝區耗盡閾值）時：在接受新訊息前強制壓縮

這允許進行任意長度的對話，無需手動管理上下文。

## 多工作階段

copilot-clam 同時執行多個工作階段：

| 工作階段 | 用途 | 模型 |
|----------|------|------|
| 互動式 | 與使用者的主對話 | 強力模型（可設定） |
| 心跳 | 背景任務執行 | 與互動式相同 |
| 記憶摘要 | 對話摘要 | 輕量模型（可設定） |

每個工作階段擁有自己的 `ResponseWaiter` 和可選的 `LangfuseTracer`，各自獨立運作。
