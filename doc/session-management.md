# Session Management

## Overview

Session management handles the lifecycle of Copilot SDK sessions: creation, resumption, message delivery, error recovery, and event-driven response collection.

## Components

### ResponseWaiter

An event-driven mechanism that waits for the session to become idle and collects the last assistant message. Unlike `send_and_wait()`, it has **no timeout** — it waits as long as needed.

```python
class ResponseWaiter:
    def handle_event(self, event):
        # Captures ASSISTANT_MESSAGE, signals on SESSION_IDLE
        # Raises on SESSION_ERROR

    async def wait(self):
        # Blocks until SESSION_IDLE, returns the captured response

    def reset(self):
        # Clears state for the next send-wait cycle
```

**Why not use `send_and_wait()`?**
- `send_and_wait()` has a default 60-second timeout
- Complex tool executions (file operations, command runs) can take much longer
- The event-driven approach is more flexible and doesn't lose responses

### Session Creation

```python
async def create_new_session(client, waiter, session_id=None, tracer=None, system_message=None):
```

- Generates a UUID-based `session_id` if not provided
- Applies `SESSION_CONFIG` (model, permissions, skills, infinite sessions, sandbox hooks)
- Registers the waiter and optional tracer as event handlers

### Session Resumption

```python
async def resume_or_create_session(client, session_id, waiter, tracer=None, system_message=None):
```

- Attempts to resume an existing session by ID
- On failure, falls back to creating a new session
- Preserves conversation history when resume succeeds

### Send with Retry

```python
async def send_with_retry(client, session, session_id, prompt, waiter, tracer=None):
```

The core message delivery function with automatic recovery:

```
send(prompt)
    │
    ├── Success → return (session, session_id, response)
    │
    └── Failure
         │
         ├── Session lost? → resume_or_create_session() → retry
         │
         ├── Other error, attempts < MAX_RETRIES → sleep(RETRY_DELAY) → retry
         │
         └── MAX_RETRIES reached → return (session, session_id, None)
```

**Retry parameters:**
| Parameter | Default | Description |
|-----------|---------|-------------|
| `MAX_RETRIES` | `10` | Maximum retry attempts |
| `RETRY_DELAY` | `2` | Seconds between retries |

### Session Loss Detection

```python
def is_session_lost(error: Exception) -> bool:
```

Detects "session not found" or "session expired" errors, triggering automatic session recovery.

## Event Flow

For a single user message, the event sequence is:

```
session.send(prompt)
    │
    ▼
USER_MESSAGE              → Trace created
ASSISTANT_TURN_START      → Turn span opened
ASSISTANT_USAGE           → Token/cost buffered
TOOL_EXECUTION_START      → Tool span opened (if tools used)
TOOL_EXECUTION_COMPLETE   → Tool span closed
ASSISTANT_USAGE           → Token/cost buffered (after tool)
ASSISTANT_MESSAGE         → Response captured by ResponseWaiter
ASSISTANT_TURN_END        → Turn span closed
SESSION_IDLE              → ResponseWaiter signals completion
```

Multiple turns may occur if the model uses tools and then generates a follow-up response.

## Session Configuration

The `SESSION_CONFIG` dictionary (from `config.py`) includes:

```python
SESSION_CONFIG = {
    "model": "claude-sonnet-4.6",           # AI model
    "on_permission_request": approve_all,    # Auto-approve all tool use
    "skill_directories": ["./.claude/skills"],  # Skill discovery paths
    "infinite_sessions": {
        "enabled": True,
        "background_compaction_threshold": 0.70,  # Start compacting at 70%
        "buffer_exhaustion_threshold": 0.80,      # Hard limit at 80%
    },
    # When SANDBOX_ENABLED:
    "working_directory": SANDBOX_DIR,
    "hooks": {"on_pre_tool_use": pre_tool_hook},
}
```

### Infinite Sessions

When enabled, the Copilot SDK automatically manages context window limits:

- At **70% usage** (background compaction threshold): begins compacting older messages in the background
- At **80% usage** (buffer exhaustion threshold): forces compaction before accepting new messages

This allows arbitrarily long conversations without manual context management.

## Multiple Sessions

copilot-clam runs multiple sessions concurrently:

| Session | Purpose | Model |
|---------|---------|-------|
| Interactive | Main conversation with user | Strong model (configurable) |
| Heartbeat | Background task execution | Same as interactive |
| Memory summary | Conversation summarization | Lightweight model (configurable) |

Each session has its own `ResponseWaiter` and optional `LangfuseTracer`, operating independently.
