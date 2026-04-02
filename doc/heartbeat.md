# 心跳

## 概述

心跳系統使用獨立的 Copilot 工作階段執行週期性背景任務。它從 `HEARTBEAT.md` 讀取任務清單，並以可設定的間隔執行任務。

## 運作方式

```
┌───────────────────────────────────┐
│       heartbeat_loop()            │
│                                   │
│  1. 載入記憶（若啟用）             │
│  2. 建立獨立工作階段               │
│  3. 等待一個間隔                   │
│  4. 迴圈：                        │
│     ├── 讀取 HEARTBEAT.md         │
│     ├── 發送任務提示詞             │
│     ├── 追蹤工具使用               │
│     ├── 分類：有工作或無操作       │
│     ├── 儲存至記憶（若有工作）     │
│     └── Sleep(interval)           │
└───────────────────────────────────┘
```

## HEARTBEAT.md 格式

```markdown
# 心跳任務

## 每次執行

- [ ] 將一則笑話寫入 `workspace/joke.txt`
- [ ] 檢查 `workspace/report.txt` 是否需要更新
```

該檔案使用 Markdown 清單格式。全部內容作為心跳提示詞的一部分發送。

## 工作偵測

心跳區分「實際工作」（有工具使用）和「無操作」（無事可做）：

```python
tool_used = False

def _track_tools(event):
    nonlocal tool_used
    if event.type == SessionEventType.TOOL_EXECUTION_START:
        tool_used = True

# 回應後：
did_work = tool_used or response.strip() != "HEARTBEAT_OK"
```

- 若代理回覆的內容恰好是 `HEARTBEAT_OK`，表示不需要任何動作
- 若執行了任何工具，或回應為其他內容，則視為實際工作
- 只有實際工作才會儲存至記憶

## 提示詞設計

```
[Heartbeat] 以下是您的週期性任務清單。
請檢查並執行每個項目。
- 若您「沒有」執行任何動作，請回覆 'HEARTBEAT_OK'
- 若您「有」執行任何動作（寫入/讀取檔案、執行指令等），
  請詳細報告您所做的事。請勿回覆 HEARTBEAT_OK

{HEARTBEAT.md 內容}
```

## 崩潰恢復

主迴圈會監控心跳任務，並在崩潰時自動重啟：

```python
if hb_task and hb_task.done():
    exc = hb_task.exception() if not hb_task.cancelled() else None
    if exc:
        print(f"心跳崩潰：{exc}，正在重啟...")
    hb_task = asyncio.create_task(heartbeat_loop(client, langfuse))
```

## 設定

| 變數 | 預設值 | 說明 |
|------|--------|------|
| `HEARTBEAT_ENABLED` | `false` | 啟用/停用心跳 |
| `HEARTBEAT_INTERVAL` | `10` | 間隔（分鐘） |
| `HEARTBEAT_FILE` | `HEARTBEAT.md` | 任務清單的路徑 |

## 記憶整合

當心跳和記憶同時啟用時：
- 心跳在啟動時載入記憶（來源：`"heartbeat"`）
- 實際工作完成後，結果會被摘要並儲存至記憶
- 互動式工作階段可以看到心跳記憶，反之亦然

這建立了一個回饋迴圈，心跳的工作歷史會影響未來的對話。
