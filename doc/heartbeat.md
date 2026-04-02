# Heartbeat

## Overview

The heartbeat system runs periodic background tasks using an independent Copilot session. It reads a task checklist from `HEARTBEAT.md` and executes tasks at a configurable interval.

## How It Works

```
┌───────────────────────────────────┐
│       heartbeat_loop()            │
│                                   │
│  1. Load memory (if enabled)      │
│  2. Create independent session    │
│  3. Wait one interval             │
│  4. Loop:                         │
│     ├── Read HEARTBEAT.md         │
│     ├── Send task prompt          │
│     ├── Track tool usage          │
│     ├── Classify: work or no-op   │
│     ├── Save to memory (if work)  │
│     └── Sleep(interval)           │
└───────────────────────────────────┘
```

## HEARTBEAT.md Format

```markdown
# Heartbeat Tasks

## On each run

- [ ] Write a joke to `workspace/joke.txt`
- [ ] Check if `workspace/report.txt` needs updating
```

The file uses a markdown checklist format. The entire content is sent as part of the heartbeat prompt.

## Work Detection

The heartbeat distinguishes between "real work" (tool usage) and "no-op" (nothing to do):

```python
tool_used = False

def _track_tools(event):
    nonlocal tool_used
    if event.type == SessionEventType.TOOL_EXECUTION_START:
        tool_used = True

# After response:
did_work = tool_used or response.strip() != "HEARTBEAT_OK"
```

- If the agent replies with exactly `HEARTBEAT_OK`, it means no action was needed
- If any tool was executed, or the response is anything else, it counts as real work
- Only real work is saved to memory

## Prompt Design

```
[Heartbeat] The following is your periodic task checklist.
Check and execute each item.
- If you did NOT perform any action, reply with 'HEARTBEAT_OK'
- If you DID perform any action (write/read files, run commands, etc.),
  report what you did in detail. Do NOT reply HEARTBEAT_OK

{HEARTBEAT.md content}
```

## Crash Recovery

The main loop monitors the heartbeat task and auto-restarts on crash:

```python
if hb_task and hb_task.done():
    exc = hb_task.exception() if not hb_task.cancelled() else None
    if exc:
        print(f"Heartbeat crashed: {exc}, restarting...")
    hb_task = asyncio.create_task(heartbeat_loop(client, langfuse))
```

## Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `HEARTBEAT_ENABLED` | `false` | Enable/disable heartbeat |
| `HEARTBEAT_INTERVAL` | `10` | Interval in minutes |
| `HEARTBEAT_FILE` | `HEARTBEAT.md` | Path to task checklist |

## Memory Integration

When both heartbeat and memory are enabled:
- Heartbeat loads memories at startup (source: `"heartbeat"`)
- After real work, the result is summarized and saved to memory
- Interactive sessions can see heartbeat memories and vice versa

This creates a feedback loop where the heartbeat's work history influences future conversations.
