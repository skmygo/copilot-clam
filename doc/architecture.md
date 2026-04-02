# Architecture

## Overview

copilot-clam is an interactive AI agent framework built on the [GitHub Copilot SDK](https://github.com/github/copilot-sdk). It wraps the Copilot CLI via JSON-RPC, providing a production-ready agent with memory, background tasks, security, and observability.

## System Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                         copilot-clam                            │
│                                                                 │
│  ┌─────────────────────────────────────────────────────────┐   │
│  │                    main.py (CLI)                         │   │
│  │  - Interactive input loop                                │   │
│  │  - Conversation log collection                           │   │
│  │  - Graceful shutdown                                     │   │
│  └──────────────┬──────────────────────────────┬───────────┘   │
│                 │                              │               │
│     ┌───────────▼───────────┐    ┌────────────▼────────────┐  │
│     │   session_manager.py  │    │     heartbeat.py         │  │
│     │                       │    │                          │  │
│     │  ResponseWaiter       │    │  Independent session     │  │
│     │  create_new_session   │    │  Reads HEARTBEAT.md      │  │
│     │  resume_or_create     │    │  Periodic execution      │  │
│     │  send_with_retry      │    │  Tool usage tracking     │  │
│     └───────────┬───────────┘    └────────────┬────────────┘  │
│                 │                              │               │
│     ┌───────────▼──────────────────────────────▼───────────┐  │
│     │                    memory.py                          │  │
│     │                                                       │  │
│     │  Compact prompt summarization                         │  │
│     │  Structured 4-section summaries                       │  │
│     │  Independent session + lightweight model              │  │
│     │  FIFO rotation (max entries)                          │  │
│     │  Priority-based loading (same-source first)           │  │
│     └───────────────────────┬───────────────────────────────┘  │
│                             │                                   │
│  ┌──────────┐  ┌───────────▼────────────┐  ┌────────────────┐ │
│  │sandbox.py│  │  GitHub Copilot SDK     │  │langfuse_tracer │ │
│  │          │  │  (CopilotClient)        │  │  .py           │ │
│  │ Path     │  │                         │  │                │ │
│  │ checks   │──│  create_session()       │──│ Traces, spans  │ │
│  │ Command  │  │  resume_session()       │  │ Token tracking │ │
│  │ blocking │  │  send() / send_and_wait │  │ Cost tracking  │ │
│  └──────────┘  └───────────┬────────────┘  └────────────────┘ │
│                             │                                   │
└─────────────────────────────┼───────────────────────────────────┘
                              │ stdio / TCP
                              ▼
                      GitHub Copilot CLI
                         ↕ JSON-RPC
                      Model Provider
                  (GitHub / OpenAI / Anthropic / Azure / Ollama)
```

## Module Responsibilities

### `main.py` — CLI Entry Point
- Initializes Langfuse client and Copilot SDK client
- Creates the interactive session with optional memory loading
- Runs the conversation loop (input → send → display)
- Starts heartbeat background task if enabled
- On exit: summarizes conversation to memory, flushes traces, cleans up

### `config.py` — Configuration
- Loads `.env` from project root via `python-dotenv`
- Exports typed constants for all subsystems
- Conditionally configures sandbox hooks when `SANDBOX_ENABLED=true`

### `session_manager.py` — Session Lifecycle
- `ResponseWaiter` — event-driven response collection (no timeout)
- `create_new_session()` — creates session with UUID, registers handlers
- `resume_or_create_session()` — attempts resume, falls back to new session
- `send_with_retry()` — retry loop with automatic session recovery

### `memory.py` — Structured Memory
- Compact prompt design (inspired by Claude Code's `prompt.ts`)
- Independent session with lightweight model for summarization
- Versioned JSON storage with legacy format migration
- Priority-based loading: same-source entries first
- Thread-safe via `asyncio.Lock`

### `heartbeat.py` — Background Tasks
- Runs on a configurable interval in a separate asyncio task
- Reads `HEARTBEAT.md` for task checklist
- Uses independent Copilot session
- Tracks tool usage to distinguish real work from no-ops
- Optionally saves work summaries to memory

### `langfuse_tracer.py` — Observability
- Maps Copilot SDK events to Langfuse traces and spans
- One user message = one trace
- Tracks: model, input/output tokens, cost, tool executions, errors

### `sandbox.py` — Security
- `on_pre_tool_use` hook enforcing path boundaries
- Read access: unrestricted
- Write/edit access: restricted to sandbox directory
- Shell access: blocked for dangerous command patterns

## Data Flow

### Interactive Conversation
```
User Input
    │
    ▼
send_with_retry()
    │
    ├── session.send(prompt)
    │       │
    │       ▼
    │   Copilot CLI → Model → Response events
    │       │
    │       ├── USER_MESSAGE        → Langfuse: create trace
    │       ├── ASSISTANT_TURN_START → Langfuse: turn span
    │       ├── ASSISTANT_USAGE     → Langfuse: buffer tokens/cost
    │       ├── TOOL_EXECUTION_*    → Langfuse: tool span + Sandbox: check
    │       ├── ASSISTANT_MESSAGE   → Langfuse: generation + ResponseWaiter: capture
    │       └── SESSION_IDLE        → Langfuse: end trace + ResponseWaiter: signal
    │
    ▼
Display response to user
    │
    ▼
Append to conversation_log (if memory enabled)
```

### Memory Summarization (on exit)
```
conversation_log
    │
    ▼
summarize_conversation()
    │
    ├── Build compact prompt (transcript + instructions)
    ├── Create independent session (lightweight model)
    ├── Send prompt (non-blocking)
    ├── Wait for ASSISTANT_MESSAGE + SESSION_IDLE
    │
    ▼
format_compact_summary()
    │
    ├── Strip <analysis> blocks
    ├── Extract <summary> content
    ├── Clean whitespace
    │
    ▼
add_memory_entry()
    │
    ├── Load memory.json (under lock)
    ├── Append entry
    ├── FIFO rotate if over max
    └── Atomic write (tmp → rename)
```

## Concurrency Model

copilot-clam uses **asyncio** for concurrency:

- **Main conversation loop** runs in the main task, using `asyncio.to_thread(input)` for non-blocking user input
- **Heartbeat** runs as an independent `asyncio.Task`, with its own session
- **Memory summarization** uses an independent session that does not block the main conversation
- **Memory file I/O** is protected by `asyncio.Lock` to prevent concurrent read-write corruption

## Extension Points

1. **Custom tools** — Add tools via the Copilot SDK's `tools` parameter in `SESSION_CONFIG`
2. **Custom agents** — Define specialized sub-agents via `custom_agents` in session config
3. **MCP servers** — Integrate external MCP servers via `mcp_servers` in session config
4. **Skills** — Add skill directories to `.claude/skills/` (auto-discovered)
5. **Hooks** — Extend `sandbox.py` or add new hooks (post-tool, prompt enrichment, etc.)
6. **BYOK** — Use any model provider by adding a `provider` config to `SESSION_CONFIG`
