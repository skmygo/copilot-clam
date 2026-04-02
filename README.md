# copilot-clam

一個基於 [GitHub Copilot SDK](https://github.com/github/copilot-sdk) 建構的互動式 AI 代理框架。具備結構化記憶、背景心跳任務、沙箱安全機制與 Langfuse 可觀測性——全部包裝在一個簡潔、可擴展的 Python 套件中。

## 功能特色

- **互動式多輪對話** — 基於 CLI 的聊天介面，支援自動工作階段恢復與重試邏輯
- **結構化記憶系統** — 使用精簡提示詞摘要實現跨工作階段上下文延續（靈感來自 [Claude Code](https://github.com/hangsman/claude-code-source/blob/main/src/services/compact/prompt.ts)）
- **心跳背景任務** — 透過獨立工作階段進行週期性自動任務執行
- **沙箱安全機制** — 可選的路徑隔離與危險指令封鎖
- **Langfuse 追蹤** — 完整的可觀測性：追蹤、跨度、Token 用量與成本追蹤
- **無限工作階段** — 當上下文視窗滿載時自動壓縮上下文
- **自帶金鑰（BYOK）支援** — 可使用自己的 API 金鑰（OpenAI、Anthropic、Azure、Ollama 等）

## 架構

```
┌─────────────────────────────────────────────────────────┐
│                     copilot-clam                        │
│                                                         │
│  ┌──────────┐  ┌───────────┐  ┌──────────────────────┐ │
│  │  main.py │  │ heartbeat │  │  memory（精簡提示詞   │ │
│  │  （CLI） │  │（背景任務）│  │  ＋輕量模型摘要）    │ │
│  │          │  │           │  │                      │ │
│  └────┬─────┘  └─────┬─────┘  └──────────┬───────────┘ │
│       │              │                    │             │
│       ▼              ▼                    ▼             │
│  ┌─────────────────────────────────────────────────┐   │
│  │           session_manager                        │   │
│  │   （建立 / 恢復 / 帶重試的發送）                  │   │
│  └──────────────────────┬──────────────────────────┘   │
│                         │                               │
│  ┌──────────┐  ┌───────┴────────┐  ┌────────────────┐ │
│  │ sandbox  │  │ Copilot SDK    │  │ langfuse_tracer │ │
│  │（攔截鉤子）│  │（CopilotClient）│  │（可觀測性）    │ │
│  └──────────┘  └───────┬────────┘  └────────────────┘ │
│                         │                               │
└─────────────────────────┼───────────────────────────────┘
                          │
                          ▼
                  GitHub Copilot CLI
                     ↕
                  模型供應商
```

## 先決條件

- **Python 3.12+**
- **GitHub Copilot CLI** 已安裝並完成認證（`copilot --version`）
- **GitHub Copilot 訂閱**（Individual、Business 或 Enterprise）— 使用 BYOK 則不需要
- **Langfuse** 帳號或自架實例（用於追蹤）

## 快速開始

```bash
# 複製儲存庫
git clone https://github.com/copilot-clam/copilot-clam.git
cd copilot-clam

# 建立虛擬環境並安裝
uv venv && source .venv/bin/activate
uv pip install -e .

# 設定環境變數
cp .env.example .env
# 編輯 .env 填入您的 Langfuse 憑證

# 執行
copilot-clam
# 或
python -m copilot_clam.main
```

## 設定

所有設定透過環境變數（`.env` 檔案）管理。詳見 [.env.example](.env.example) 瞭解所有可用選項。

| 變數 | 預設值 | 說明 |
|------|--------|------|
| `COPILOT_MODEL` | `claude-sonnet-4.6` | 主對話使用的模型 |
| `SANDBOX_ENABLED` | `false` | 限制代理在 `SANDBOX_DIR` 內操作 |
| `SANDBOX_DIR` | `./workspace` | 沙箱工作目錄 |
| `LANGFUSE_HOST` | — | Langfuse 伺服器 URL |
| `LANGFUSE_PUBLIC_KEY` | — | Langfuse 公開金鑰 |
| `LANGFUSE_SECRET_KEY` | — | Langfuse 密鑰 |
| `HEARTBEAT_ENABLED` | `false` | 啟用週期性背景任務 |
| `HEARTBEAT_INTERVAL` | `10` | 心跳間隔（分鐘） |
| `MEMORY_ENABLED` | `false` | 啟用跨工作階段記憶 |
| `MEMORY_MAX_ENTRIES` | `50` | 最大記憶條目數（FIFO 輪替） |
| `MEMORY_SUMMARY_MODEL` | `gpt-5.4-mini` | 用於摘要的輕量模型 |

詳細設定請參閱 [doc/configuration.md](doc/configuration.md)。

## 文件

詳細設計文件位於 [`doc/`](doc/) 目錄：

| 文件 | 說明 |
|------|------|
| [架構](doc/architecture.md) | 系統設計、模組關係、資料流 |
| [記憶系統](doc/memory-system.md) | 精簡提示詞設計、摘要管線 |
| [工作階段管理](doc/session-management.md) | 工作階段生命週期、重試、恢復 |
| [心跳](doc/heartbeat.md) | 背景任務自動化 |
| [沙箱](doc/sandbox.md) | 安全模型、路徑限制 |
| [Langfuse 追蹤](doc/langfuse-tracing.md) | 可觀測性、事件到追蹤的對應 |
| [設定](doc/configuration.md) | 所有環境變數與選項 |

## 專案結構

```
copilot-clam/
├── copilot_clam/              # Python 套件
│   ├── __init__.py
│   ├── main.py                # CLI 進入點
│   ├── config.py              # 基於環境變數的設定
│   ├── session_manager.py     # 工作階段生命週期與重試
│   ├── memory.py              # 結構化記憶系統
│   ├── heartbeat.py           # 背景任務執行器
│   ├── langfuse_tracer.py     # Langfuse 追蹤整合
│   └── sandbox.py             # 沙箱安全模組
├── examples/                  # 範例腳本
│   ├── structured_memory_demo.py
│   └── README.md
├── doc/                       # 設計文件
├── workspace/                 # 預設沙箱目錄
├── HEARTBEAT.md               # 心跳任務清單
├── pyproject.toml             # 套件中繼資料與相依套件
├── .env.example               # 環境變數範本
├── LICENSE                    # MIT 授權條款
└── README.md
```

## 範例

請參閱 [`examples/`](examples/) 目錄中的可執行示範腳本：

- **結構化記憶示範** — 多輪對話 → 結構化摘要 → 記憶持久化 → 上下文延續

```bash
python examples/structured_memory_demo.py
```

## 貢獻

歡迎貢獻！請依照以下步驟：

1. Fork 本儲存庫
2. 建立功能分支（`git checkout -b feature/amazing-feature`）
3. 進行修改
4. 執行測試（`pytest`）
5. 提交變更（`git commit -m 'Add amazing feature'`）
6. 推送分支（`git push origin feature/amazing-feature`）
7. 建立 Pull Request

## 授權條款

本專案採用 MIT 授權條款 — 詳見 [LICENSE](LICENSE)。
