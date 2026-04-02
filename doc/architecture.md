# 架構

## 概述

copilot-clam 是一個基於 [GitHub Copilot SDK](https://github.com/github/copilot-sdk) 建構的互動式 AI 代理框架。它透過 JSON-RPC 封裝 Copilot CLI，提供一個具備記憶、背景任務、安全機制與可觀測性的生產就緒代理。

## 系統架構

```
┌─────────────────────────────────────────────────────────────────┐
│                         copilot-clam                            │
│                                                                 │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │                    main.py（CLI）                        │   │
│  │  - 互動式輸入迴圈                                        │   │
│  │  - 對話日誌收集                                          │   │
│  │  - 優雅關閉                                              │   │
│  └──────────────┬──────────────────────────────┬───────────┘   │
│                 │                              │               │
│     ┌───────────▼───────────┐    ┌────────────▼────────────┐  │
│     │   session_manager.py  │    │     heartbeat.py         │  │
│     │                       │    │                          │  │
│     │  ResponseWaiter       │    │  獨立工作階段             │  │
│     │  create_new_session   │    │  讀取 HEARTBEAT.md       │  │
│     │  resume_or_create     │    │  週期性執行               │  │
│     │  send_with_retry      │    │  工具使用追蹤             │  │
│     └───────────┬───────────┘    └────────────┬────────────┘  │
│                 │                              │               │
│     ┌───────────▼──────────────────────────────▼───────────┐  │
│     │                    memory.py                          │  │
│     │                                                       │  │
│     │  精簡提示詞摘要                                        │  │
│     │  結構化 4 區段摘要                                     │  │
│     │  獨立工作階段 + 輕量模型                                │  │
│     │  FIFO 輪替（最大條目數）                                │  │
│     │  優先載入（同來源優先）                                  │  │
│     └───────────────────────┬───────────────────────────────┘  │
│                             │                                   │
│  ┌──────────┐  ┌───────────▼────────────┐  ┌────────────────┐ │
│  │sandbox.py│  │  GitHub Copilot SDK     │  │langfuse_tracer │ │
│  │          │  │  （CopilotClient）      │  │  .py           │ │
│  │ 路徑     │  │                         │  │                │ │
│  │ 檢查     │──│  create_session()       │──│ 追蹤、跨度     │ │
│  │ 指令     │  │  resume_session()       │  │ Token 追蹤     │ │
│  │ 封鎖     │  │  send() / send_and_wait │  │ 成本追蹤       │ │
│  └──────────┘  └───────────┬────────────┘  └────────────────┘ │
│                             │                                   │
└─────────────────────────────┼───────────────────────────────────┘
                              │ stdio / TCP
                              ▼
                      GitHub Copilot CLI
                         ↕ JSON-RPC
                      模型供應商
                  （GitHub / OpenAI / Anthropic / Azure / Ollama）
```

## 模組職責

### `main.py` — CLI 進入點
- 初始化 Langfuse 客戶端與 Copilot SDK 客戶端
- 建立互動式工作階段，可選擇性載入記憶
- 執行對話迴圈（輸入 → 發送 → 顯示）
- 若啟用則啟動心跳背景任務
- 結束時：將對話摘要存入記憶、刷新追蹤資料、清理資源

### `config.py` — 設定
- 透過 `python-dotenv` 從專案根目錄載入 `.env`
- 匯出所有子系統的型別化常數
- 當 `SANDBOX_ENABLED=true` 時條件式設定沙箱攔截鉤子

### `session_manager.py` — 工作階段生命週期
- `ResponseWaiter` — 事件驅動的回應收集（無逾時限制）
- `create_new_session()` — 建立含 UUID 的工作階段，註冊處理器
- `resume_or_create_session()` — 嘗試恢復工作階段，失敗則建立新的
- `send_with_retry()` — 含自動工作階段恢復的重試迴圈

### `memory.py` — 結構化記憶
- 精簡提示詞設計（靈感來自 Claude Code 的 `prompt.ts`）
- 使用輕量模型的獨立工作階段進行摘要
- 版本化 JSON 儲存，支援舊格式遷移
- 優先載入：同來源條目優先
- 透過 `asyncio.Lock` 實現執行緒安全

### `heartbeat.py` — 背景任務
- 在獨立的 asyncio 任務中以可設定的間隔執行
- 讀取 `HEARTBEAT.md` 的任務清單
- 使用獨立的 Copilot 工作階段
- 追蹤工具使用以區分實際工作與無操作
- 可選擇性將工作摘要儲存至記憶

### `langfuse_tracer.py` — 可觀測性
- 將 Copilot SDK 事件對應至 Langfuse 追蹤與跨度
- 一則使用者訊息 = 一筆追蹤
- 追蹤：模型、輸入/輸出 Token、成本、工具執行、錯誤

### `sandbox.py` — 安全機制
- `on_pre_tool_use` 攔截鉤子，強制執行路徑邊界
- 讀取權限：不受限制
- 寫入/編輯權限：僅限沙箱目錄
- Shell 存取：封鎖危險指令模式

## 資料流

### 互動式對話
```
使用者輸入
    │
    ▼
send_with_retry()
    │
    ├── session.send(prompt)
    │       │
    │       ▼
    │   Copilot CLI → 模型 → 回應事件
    │       │
    │       ├── USER_MESSAGE        → Langfuse：建立追蹤
    │       ├── ASSISTANT_TURN_START → Langfuse：輪次跨度
    │       ├── ASSISTANT_USAGE     → Langfuse：緩衝 Token/成本
    │       ├── TOOL_EXECUTION_*    → Langfuse：工具跨度 + 沙箱：檢查
    │       ├── ASSISTANT_MESSAGE   → Langfuse：生成 + ResponseWaiter：擷取
    │       └── SESSION_IDLE        → Langfuse：結束追蹤 + ResponseWaiter：發訊號
    │
    ▼
顯示回應給使用者
    │
    ▼
附加至 conversation_log（若記憶已啟用）
```

### 記憶摘要（結束時）
```
conversation_log
    │
    ▼
summarize_conversation()
    │
    ├── 建構精簡提示詞（對話記錄 + 指示）
    ├── 建立獨立工作階段（輕量模型）
    ├── 發送提示詞（非阻塞式）
    ├── 等待 ASSISTANT_MESSAGE + SESSION_IDLE
    │
    ▼
format_compact_summary()
    │
    ├── 移除 <analysis> 區塊
    ├── 提取 <summary> 內容
    ├── 清理空白字元
    │
    ▼
add_memory_entry()
    │
    ├── 載入 memory.json（加鎖）
    ├── 附加條目
    ├── 若超過上限則 FIFO 輪替
    └── 原子寫入（tmp → rename）
```

## 並行模型

copilot-clam 使用 **asyncio** 進行並行處理：

- **主對話迴圈**在主任務中執行，使用 `asyncio.to_thread(input)` 實現非阻塞式使用者輸入
- **心跳**作為獨立的 `asyncio.Task` 執行，擁有自己的工作階段
- **記憶摘要**使用獨立工作階段，不會阻塞主對話
- **記憶檔案 I/O** 受 `asyncio.Lock` 保護，防止並行讀寫損毀

## 擴展點

1. **自定義工具** — 透過 Copilot SDK 的 `SESSION_CONFIG` 中的 `tools` 參數新增工具
2. **自定義代理** — 透過工作階段設定中的 `custom_agents` 定義專門的子代理
3. **MCP 伺服器** — 透過工作階段設定中的 `mcp_servers` 整合外部 MCP 伺服器
4. **技能** — 將技能目錄新增至 `.claude/skills/`（自動發現）
5. **攔截鉤子** — 擴展 `sandbox.py` 或新增鉤子（工具後處理、提示詞增強等）
6. **BYOK** — 在 `SESSION_CONFIG` 中新增 `provider` 設定以使用任何模型供應商
