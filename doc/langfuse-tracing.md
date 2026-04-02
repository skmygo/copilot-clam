# Langfuse 追蹤

## 概述

Langfuse 追蹤器透過將 Copilot SDK 工作階段事件對應至 [Langfuse](https://langfuse.com) 的追蹤、跨度與生成，提供完整的可觀測性。每則使用者訊息成為一筆追蹤，工具執行與 LLM 呼叫作為子跨度。

## 事件到追蹤的對應

```
使用者訊息                             Langfuse
────────────                          ────────
USER_MESSAGE               →    建立追蹤 + 根跨度
  │
  ├── ASSISTANT_TURN_START →      建立 turn-N 跨度（子項）
  │     │
  │     ├── ASSISTANT_USAGE →       緩衝模型/Token/成本
  │     │
  │     ├── TOOL_EXECUTION_START →  建立 tool:name 跨度
  │     ├── TOOL_EXECUTION_COMPLETE → 結束工具跨度
  │     │
  │     ├── ASSISTANT_USAGE →       緩衝模型/Token/成本
  │     ├── ASSISTANT_MESSAGE →     建立生成（含輸出）
  │     │
  │     └── ASSISTANT_TURN_END →  結束輪次跨度
  │
  ├── （若工具使用觸發後續回應，則有更多輪次）
  │
  └── SESSION_IDLE           →    結束根跨度（追蹤完成）

SESSION_ERROR                →    建立錯誤事件
```

## 追蹤結構

對於一則包含一次工具呼叫的使用者訊息：

```
Trace: "使用者詢問關於 X..."（前 80 個字元）
├── copilot-request（根跨度）
│   ├── turn-0（跨度）
│   │   └── llm-call（生成）— 模型、Token、成本
│   ├── tool:bash（跨度）— 輸入參數、成功/錯誤
│   └── turn-1（跨度）
│       └── llm-call（生成）— 模型、Token、成本
```

## 生成詳情

每次 LLM 呼叫記錄為一筆 Langfuse 生成觀測：

| 欄位 | 來源 |
|------|------|
| `name` | `"llm-call"` |
| `model` | `event.data.model` |
| `output` | `event.data.content`（來自 ASSISTANT_MESSAGE） |
| `usage.input` | `event.data.input_tokens` |
| `usage.output` | `event.data.output_tokens` |
| `metadata.duration_ms` | `event.data.duration` |
| `metadata.cache_read_tokens` | `event.data.cache_read_tokens` |
| `metadata.cost` | `event.data.cost` |

### 用量緩衝

`ASSISTANT_USAGE` 事件在對應的 `ASSISTANT_MESSAGE` **之前**到達。追蹤器會緩衝用量資料，並在以下情況刷新：

1. **訊息到達時** → 建立含輸出文字的生成
2. **另一個用量事件到達時** → 前一筆用量不含輸出刷新（僅工具的輪次）
3. **輪次結束時** → 刷新所有剩餘用量

這處理了 LLM 呼叫觸發工具的情況（用量 → 工具 → 用量 → 訊息）。

## 工具跨度詳情

| 欄位 | 來源 |
|------|------|
| `name` | `"tool:{tool_name}"` |
| `input` | `event.data.arguments` |
| `output.success` | `event.data.success` |
| `status_message` | `event.data.error`（失敗時） |
| `level` | `"ERROR"`（失敗時） |

## 工作階段追蹤

每筆追蹤包含：

| 欄位 | 說明 |
|------|------|
| `session_id` | Copilot 工作階段 ID（將同一對話的追蹤分組） |
| `user_id` | 互動式為 `"anonymous"`，背景任務為 `"heartbeat"` |
| `trace_id` | 每則使用者訊息自動產生的唯一 ID |

## 多追蹤器

copilot-clam 為每個工作階段建立獨立的追蹤器：

| 工作階段 | User ID | 用途 |
|----------|---------|------|
| 互動式 | `"anonymous"` | 主對話追蹤 |
| 心跳 | `"heartbeat"` | 背景任務追蹤 |

記憶摘要工作階段不設追蹤器（屬於輕量的內部操作）。

## 設定

| 變數 | 說明 |
|------|------|
| `LANGFUSE_HOST` | Langfuse 伺服器 URL（例如 `https://cloud.langfuse.com`） |
| `LANGFUSE_PUBLIC_KEY` | Langfuse 公開 API 金鑰 |
| `LANGFUSE_SECRET_KEY` | Langfuse 密鑰 API 金鑰 |

## 查看追蹤

執行 copilot-clam 後：

1. 開啟您的 Langfuse 儀表板
2. 前往 **Traces**
3. 依工作階段 ID 或使用者 ID 篩選
4. 點擊追蹤以查看跨度層級、Token 用量與成本明細

每筆追蹤名稱顯示使用者訊息的前 80 個字元，方便快速辨識。
