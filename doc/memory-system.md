# 記憶系統

## 概述

記憶系統實現跨工作階段的上下文延續。當對話結束時，關鍵資訊會被摘要為結構化格式並儲存。下次啟動工作階段時，相關記憶會載入至系統訊息中，讓 AI 能自然地延續。

## 設計靈感

設計靈感來自 [Claude Code 的精簡提示詞](https://github.com/hangsman/claude-code-source/blob/main/src/services/compact/prompt.ts)，從 9 個區段簡化為 4 個，適用於任務導向的代理。

## 精簡提示詞設計

### 兩階段輸出

AI 以兩個階段產生輸出：

```
<analysis>                        ← 草稿區：AI 整理思緒（不會儲存）
使用者詢問了 FastAPI...
422 錯誤是因為缺少 response_model...
</analysis>

<summary>                         ← 正式摘要：結構化區段（會儲存）
1. 完成了什麼：...
2. 關鍵事實：...
3. 錯誤與修復：...
4. 下一步：...
</summary>
```

**為什麼要兩個階段？**
- `<analysis>` 是「草稿區」— 讓 AI 自由思考，提升摘要品質，但**不會儲存**
- `<summary>` 是「正式報告」— 結構化的內容，儲存至記憶中
- 類似 Claude 的延伸思考：先思考，再回答

### 4 區段結構

| # | 區段 | 用途 |
|---|------|------|
| 1 | 完成了什麼 | 使用者要求了什麼以及完成了什麼 |
| 2 | 關鍵事實 | 技術、檔案名稱、決策、重要細節 |
| 3 | 錯誤與修復 | 遇到的錯誤及其解決方式 |
| 4 | 下一步 | 有用的後續建議 |

**為什麼是 4 個區段而非 Claude Code 的 9 個？**

Claude Code 需要 9 個區段，因為它是一個完整的 IDE 助手，需要追蹤每則使用者訊息、檔案操作和除錯嘗試。任務導向的代理只需要：發生了什麼、什麼重要、什麼出錯了、以及接下來該做什麼。

### NO_TOOLS_PREAMBLE

```
僅以純文字回應。不要呼叫任何工具。
```

此前綴防止模型在摘要過程中嘗試呼叫工具。在 Claude Code 中，這點至關重要，因為精簡請求會繼承父工作階段的完整工具集。在 copilot-clam 中，摘要在獨立工作階段中執行，但作為最佳實踐仍保留此前綴。

## 摘要管線

```
主對話（強力模型）                   摘要工作階段（輕量模型）
┌──────────────────────┐
│ 第 1 輪：使用者 + AI  │
│ 第 2 輪：使用者 + AI  │  收集 conversation_log
│ 第 3 輪：使用者 + AI  │──────────────┐
└──────────────────────┘              │
                                      ▼
                              ┌──────────────────┐
                              │ gpt-5.4-mini     │
                              │ send() 非阻塞    │
                              │ 事件監聽器        │
                              └──────┬───────────┘
                                     │
                                     ▼
                              format_compact_summary()
                                     │
                                     ▼
                              add_memory_entry()
                                     │
                                     ▼
                              memory.json（原子寫入）
```

### 為什麼使用獨立工作階段？

1. **成本** — 主對話使用強力模型；摘要不需要
2. **逾時風險** — 摘要需要檢閱整段對話，可能超過逾時限制
3. **非阻塞** — 使用 `send()` + 事件監聽器取代 `send_and_wait()`

## 記憶儲存

### 格式

```json
{
  "version": 1,
  "entries": [
    {
      "id": "uuid",
      "summary": "摘要：\n1. 完成了什麼：...\n2. 關鍵事實：...",
      "source": "interactive",
      "created_at": "2025-04-01T10:00:00+00:00"
    }
  ],
  "updated_at": "2025-04-01T10:00:00+00:00"
}
```

### 欄位

| 欄位 | 說明 |
|------|------|
| `id` | 每筆條目的 UUID |
| `summary` | 格式化後的摘要文字（經 `format_compact_summary()` 處理） |
| `source` | 來源：`"interactive"`、`"heartbeat"` 或 `"legacy"` |
| `created_at` | ISO 8601 時間戳記 |

### FIFO 輪替

當條目超過 `MEMORY_MAX_ENTRIES`（預設：50）時，移除最舊的條目：

```
[entry_1, entry_2, ..., entry_49, entry_50]  ← 已達上限
                                        + new_entry
[entry_2, entry_3, ..., entry_50, new_entry] ← 最舊的被移除
```

### 原子寫入

寫入使用暫存檔再重新命名的模式以防止損毀：

```python
tmp = memory.json.tmp
write(tmp)
rename(tmp → memory.json)  # 在大多數檔案系統上為原子操作
```

## 記憶載入

### 優先順序選擇

建構系統訊息時，記憶依優先順序選擇：

1. **同來源條目優先** — 若為 `interactive` 工作階段載入，優先選擇互動式記憶
2. **填滿剩餘名額** — 使用其他來源（如心跳）來達到 `MEMORY_FETCH_RECENT` 數量
3. **依時間排序** — 最終選擇依時間順序排列

```python
# 範例：MEMORY_FETCH_RECENT = 5，為 "interactive" 載入
own = [interactive_1, interactive_2, interactive_3]  # 3 筆同來源
others = [heartbeat_1, heartbeat_2, heartbeat_3]     # 3 筆其他來源

selected = [heartbeat_2, heartbeat_3,  # 填滿 2 個剩餘名額
            interactive_1, interactive_2, interactive_3]  # 全部 3 筆同來源
# → 依 created_at 排序
```

### 系統訊息格式

```
以下是來自先前工作階段的記憶，提供上下文：

[來自 interactive 的記憶，2025-04-01T10:00:00+00:00]：
摘要：
1. 完成了什麼：...
2. 關鍵事實：...

[來自 heartbeat 的記憶，2025-04-01T11:00:00+00:00]：
摘要：
1. 完成了什麼：...

請將這些記憶作為背景上下文。自然地延續對話。
```

## 舊格式遷移

系統會自動從舊格式遷移：

```json
// 舊格式（feature_tmp 風格）
{"summaries": ["摘要文字 1", "摘要文字 2"], "updated_at": "..."}

// 自動遷移為
{"version": 1, "entries": [{"id": "...", "summary": "摘要文字 1", "source": "legacy", ...}], ...}
```

## 並行安全

所有記憶寫入受 `asyncio.Lock()` 保護：

```python
_memory_lock = asyncio.Lock()

async def add_memory_entry(summary, source):
    async with _memory_lock:
        memory = load_memory()
        # ... 修改 ...
        _save_memory_sync(memory)
```

這可防止互動式工作階段結束與心跳任務同時嘗試寫入時產生的競態條件。

## 設定

| 變數 | 預設值 | 說明 |
|------|--------|------|
| `MEMORY_ENABLED` | `false` | 啟用/停用記憶系統 |
| `MEMORY_FILE` | `./memory.json` | 記憶檔案的路徑 |
| `MEMORY_MAX_ENTRIES` | `50` | FIFO 輪替前的最大條目數 |
| `MEMORY_FETCH_RECENT` | `5` | 每個工作階段載入的條目數 |
| `MEMORY_SUMMARY_MODEL` | `gpt-5.4-mini` | 用於摘要的模型 |
