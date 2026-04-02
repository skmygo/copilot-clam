# Configuration

## Overview

All copilot-clam settings are managed via environment variables, loaded from a `.env` file in the project root using [python-dotenv](https://github.com/theskumar/python-dotenv).

## Setup

```bash
cp .env.example .env
# Edit .env with your values
```

## Environment Variables

### Model

| Variable | Default | Description |
|----------|---------|-------------|
| `COPILOT_MODEL` | `claude-sonnet-4.6` | The AI model for the main conversation session. Any model supported by your Copilot subscription or BYOK provider. |

### Sandbox

| Variable | Default | Description |
|----------|---------|-------------|
| `SANDBOX_ENABLED` | `false` | When `true`, restricts agent write/edit operations to `SANDBOX_DIR`. Read access is unrestricted. |
| `SANDBOX_DIR` | `./workspace` | The directory the agent is confined to when sandbox is enabled. Created automatically if it doesn't exist. |

### Langfuse (Observability)

| Variable | Default | Description |
|----------|---------|-------------|
| `LANGFUSE_HOST` | _(empty)_ | Langfuse server URL. Use `https://cloud.langfuse.com` for the hosted service, or your self-hosted URL. |
| `LANGFUSE_PUBLIC_KEY` | _(empty)_ | Langfuse public API key (starts with `pk-lf-`). |
| `LANGFUSE_SECRET_KEY` | _(empty)_ | Langfuse secret API key (starts with `sk-lf-`). |

### Heartbeat

| Variable | Default | Description |
|----------|---------|-------------|
| `HEARTBEAT_ENABLED` | `false` | Enable periodic background task execution. |
| `HEARTBEAT_INTERVAL` | `10` | Interval between heartbeat runs, in **minutes**. Internally converted to seconds. |

The heartbeat reads its task checklist from `HEARTBEAT.md` in the project root.

### Memory

| Variable | Default | Description |
|----------|---------|-------------|
| `MEMORY_ENABLED` | `false` | Enable cross-session memory. When enabled, conversations are summarized on exit and loaded on next start. |
| `MEMORY_FILE` | `./memory.json` | Path to the memory JSON file. Resolved to absolute path at startup. |
| `MEMORY_MAX_ENTRIES` | `50` | Maximum memory entries. Oldest are removed when this limit is exceeded (FIFO). |
| `MEMORY_FETCH_RECENT` | `5` | Number of recent memory entries to load into each session's system message. |
| `MEMORY_SUMMARY_MODEL` | `gpt-5.4-mini` | Lightweight model used for conversation summarization. Runs in a separate session to minimize cost. |

## Internal Constants

These are defined in `config.py` and not configurable via environment variables:

| Constant | Value | Description |
|----------|-------|-------------|
| `MAX_RETRIES` | `10` | Maximum retry attempts for failed sends |
| `RETRY_DELAY` | `2` | Seconds between retries |
| `HEARTBEAT_FILE` | `HEARTBEAT.md` | Path to heartbeat task checklist |

## Session Configuration

The `SESSION_CONFIG` dictionary is built from the above settings:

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

When `SANDBOX_ENABLED=true`, the following are added:

```python
SESSION_CONFIG["working_directory"] = SANDBOX_DIR
SESSION_CONFIG["hooks"] = {
    "on_pre_tool_use": create_pre_tool_hook(SANDBOX_DIR),
}
```

## Extending Configuration

To add custom settings:

1. Add the variable to `.env.example` with a description
2. Read it in `config.py` using `os.environ.get()`
3. Export the constant for use in other modules

## Example .env

```bash
# Model
COPILOT_MODEL=claude-sonnet-4.6

# Sandbox
SANDBOX_ENABLED=false
SANDBOX_DIR=./workspace

# Langfuse
LANGFUSE_HOST=https://cloud.langfuse.com
LANGFUSE_PUBLIC_KEY=pk-lf-xxxxxxxxxxxx
LANGFUSE_SECRET_KEY=sk-lf-xxxxxxxxxxxx

# Heartbeat
HEARTBEAT_ENABLED=true
HEARTBEAT_INTERVAL=5

# Memory
MEMORY_ENABLED=true
MEMORY_FILE=./memory.json
MEMORY_MAX_ENTRIES=100
MEMORY_FETCH_RECENT=10
MEMORY_SUMMARY_MODEL=gpt-5.4-mini
```
