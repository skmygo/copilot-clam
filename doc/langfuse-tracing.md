# Langfuse Tracing

## Overview

The Langfuse tracer provides full observability by mapping Copilot SDK session events to [Langfuse](https://langfuse.com) traces, spans, and generations. Every user message becomes a trace, with tool executions and LLM calls as child spans.

## Event-to-Trace Mapping

```
User Message                          Langfuse
────────────                          ────────
USER_MESSAGE               →    Create trace + root span
  │
  ├── ASSISTANT_TURN_START →      Create turn-N span (child)
  │     │
  │     ├── ASSISTANT_USAGE →       Buffer model/tokens/cost
  │     │
  │     ├── TOOL_EXECUTION_START →  Create tool:name span
  │     ├── TOOL_EXECUTION_COMPLETE → End tool span
  │     │
  │     ├── ASSISTANT_USAGE →       Buffer model/tokens/cost
  │     ├── ASSISTANT_MESSAGE →     Create generation (with output)
  │     │
  │     └── ASSISTANT_TURN_END →  End turn span
  │
  ├── (more turns if tool use triggers follow-up)
  │
  └── SESSION_IDLE           →    End root span (trace complete)

SESSION_ERROR                →    Create error event
```

## Trace Structure

For a single user message with one tool call:

```
Trace: "User asks about X..." (first 80 chars)
├── copilot-request (root span)
│   ├── turn-0 (span)
│   │   └── llm-call (generation) — model, tokens, cost
│   ├── tool:bash (span) — input args, success/error
│   └── turn-1 (span)
│       └── llm-call (generation) — model, tokens, cost
```

## Generation Details

Each LLM call is recorded as a Langfuse generation observation:

| Field | Source |
|-------|--------|
| `name` | `"llm-call"` |
| `model` | `event.data.model` |
| `output` | `event.data.content` (from ASSISTANT_MESSAGE) |
| `usage.input` | `event.data.input_tokens` |
| `usage.output` | `event.data.output_tokens` |
| `metadata.duration_ms` | `event.data.duration` |
| `metadata.cache_read_tokens` | `event.data.cache_read_tokens` |
| `metadata.cost` | `event.data.cost` |

### Usage Buffering

The `ASSISTANT_USAGE` event arrives **before** the corresponding `ASSISTANT_MESSAGE`. The tracer buffers usage data and flushes it when:

1. **A message arrives** → generation created with output text
2. **Another usage event arrives** → previous usage flushed without output (tool-only turn)
3. **Turn ends** → any remaining usage flushed

This handles the case where an LLM call triggers a tool (usage → tool → usage → message).

## Tool Span Details

| Field | Source |
|-------|--------|
| `name` | `"tool:{tool_name}"` |
| `input` | `event.data.arguments` |
| `output.success` | `event.data.success` |
| `status_message` | `event.data.error` (on failure) |
| `level` | `"ERROR"` (on failure) |

## Session Tracking

Each trace includes:

| Field | Description |
|-------|-------------|
| `session_id` | Copilot session ID (groups traces from the same conversation) |
| `user_id` | `"anonymous"` for interactive, `"heartbeat"` for background tasks |
| `trace_id` | Auto-generated unique ID per user message |

## Multiple Tracers

copilot-clam creates separate tracers for each session:

| Session | User ID | Purpose |
|---------|---------|---------|
| Interactive | `"anonymous"` | Main conversation traces |
| Heartbeat | `"heartbeat"` | Background task traces |

Memory summarization sessions do not have a tracer (lightweight, internal operation).

## Configuration

| Variable | Description |
|----------|-------------|
| `LANGFUSE_HOST` | Langfuse server URL (e.g., `https://cloud.langfuse.com`) |
| `LANGFUSE_PUBLIC_KEY` | Langfuse public API key |
| `LANGFUSE_SECRET_KEY` | Langfuse secret API key |

## Viewing Traces

After running copilot-clam:

1. Open your Langfuse dashboard
2. Navigate to **Traces**
3. Filter by session ID or user ID
4. Click a trace to see the span hierarchy, token usage, and cost breakdown

Each trace name shows the first 80 characters of the user's message for easy identification.
