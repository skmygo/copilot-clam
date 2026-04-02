# 沙箱安全機制

## 概述

沙箱模組將代理的檔案系統存取限制在指定目錄（`SANDBOX_DIR`）中，為自主代理操作提供安全邊界。它使用 Copilot SDK 的 `on_pre_tool_use` 攔截鉤子來攔截並驗證每次工具呼叫。

## 安全模型

```
┌─────────────────────────────────────────────┐
│             工具呼叫                         │
│                                              │
│  ┌─────────┐  ┌────────┐  ┌──────────────┐ │
│  │  read   │  │ write  │  │    shell     │ │
│  │  view   │  │ edit   │  │    bash      │ │
│  └────┬────┘  └───┬────┘  └──────┬───────┘ │
│       │           │              │          │
│       ▼           ▼              ▼          │
│    允許         路徑檢查      模式檢查       │
│  （始終允許）   （沙箱）     （是否危險？）   │
│                   │              │          │
│              ┌────┴────┐   ┌────┴────┐     │
│              │ 在沙箱  │   │  安全   │     │
│              │ 內？    │   │ 指令？  │     │
│              └────┬────┘   └────┬────┘     │
│              是  / 否      是  / 否        │
│               │    │        │    │         │
│              ✓    ✗        ✓    ✗          │
│            允許  拒絕     允許  拒絕        │
└─────────────────────────────────────────────┘
```

## 存取策略

### 讀取權限
- **策略：** 允許所有路徑
- **理由：** 讀取沙箱外的檔案對於理解上下文（設定檔、文件等）是必要的，且不構成風險

### 寫入 / 編輯權限
- **策略：** 僅限 `SANDBOX_DIR` 內的路徑
- **例外：** `ALLOWED_FULL_ACCESS_FILES` 白名單中的檔案
- **驗證：** 使用 `os.path.abspath()` 解析符號連結並防止 `../` 路徑穿越

```python
def is_path_allowed(path, sandbox_dir):
    resolved = os.path.abspath(path)
    return resolved.startswith(sandbox_dir + os.sep) or resolved == sandbox_dir
```

### Shell 指令存取
- **策略：** 封鎖危險模式，允許其他所有指令
- **封鎖的模式：**

| 模式 | 威脅 |
|------|------|
| `rm -rf /` | 根檔案系統刪除 |
| `rm -rf ~` | 家目錄刪除 |
| `mkfs` | 檔案系統格式化 |
| `:(){` | Fork 炸彈 |
| `dd if=/dev/zero` | 磁碟覆寫 |
| `dd if=/dev/random` | 磁碟覆寫 |
| `format c:` | Windows 磁碟格式化 |
| `diskpart` | Windows 磁碟分割 |

## 白名單

特定檔案可以被授予完整存取權限，不受沙箱邊界限制：

```python
ALLOWED_FULL_ACCESS_FILES = [
    # 在此新增絕對路徑
]
```

這對於心跳系統需要從專案根目錄讀取/寫入的檔案（如 `HEARTBEAT.md`）很有用。

## 設定

| 變數 | 預設值 | 說明 |
|------|--------|------|
| `SANDBOX_ENABLED` | `false` | 啟用/停用沙箱 |
| `SANDBOX_DIR` | `./workspace` | 沙箱根目錄 |

當 `SANDBOX_ENABLED=true` 時：
1. 若 `SANDBOX_DIR` 不存在則自動建立
2. `SESSION_CONFIG["working_directory"]` 設為 `SANDBOX_DIR`
3. 註冊 `on_pre_tool_use` 攔截鉤子

## 限制

- 基於模式的 Shell 指令封鎖並非詳盡無遺；蓄意的攻擊者可能繞過
- 沙箱不限制網路存取
- 在處理不受信任的輸入的生產環境中，建議在此應用層防護之外，額外採用作業系統層級的沙箱機制（容器、seccomp 等）
