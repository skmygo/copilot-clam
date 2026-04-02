# 範例

## 結構化記憶示範

展示記憶系統的精簡提示詞設計 — copilot-clam 的核心創新。

### 功能說明

1. **示範 1（建立記憶）：** 執行一段 3 輪對話，然後使用輕量模型在獨立工作階段中產生結構化摘要，並儲存至 `demo_memory.json`

2. **示範 2（驗證延續）：** 啟動新的工作階段，載入已儲存的記憶，並要求 AI 回憶先前對話的細節

### 執行方式

```bash
# 在專案根目錄執行
python examples/structured_memory_demo.py
```

### 先決條件

- GitHub Copilot CLI 已安裝並完成認證
- Python 3.12+
- `github-copilot-sdk` 已安裝

### 展示的關鍵概念

| 概念 | 說明 |
|------|------|
| 精簡提示詞 | 結構化摘要範本（4 個區段） |
| `<analysis>` + `<summary>` | 兩階段輸出：先思考，再回答 |
| `format_compact_summary()` | 後處理：移除草稿、提取重點 |
| 獨立工作階段 | 摘要使用獨立的輕量模型工作階段 |
| 非阻塞式發送 | 使用 `send()` + 事件監聽器取代 `send_and_wait()` |
