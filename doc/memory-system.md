# Memory System

## Overview

The memory system enables cross-session context continuation. When a conversation ends, key information is summarized into a structured format and stored. On the next session start, relevant memories are loaded into the system message, allowing the AI to resume naturally.

## Design Inspiration

The design is inspired by [Claude Code's compact prompt](https://github.com/hangsman/claude-code-source/blob/main/src/services/compact/prompt.ts), simplified from 9 sections to 4 for task-oriented agents.

## Compact Prompt Design

### Two-Phase Output

The AI produces output in two phases:

```
<analysis>                        ← Scratch pad: AI organizes thoughts (NOT stored)
User asked about FastAPI...
422 error was due to missing response_model...
</analysis>

<summary>                         ← Formal summary: structured sections (stored)
1. What was accomplished: ...
2. Key facts: ...
3. Errors and fixes: ...
4. Next step: ...
</summary>
```

**Why two phases?**
- `<analysis>` is a "draft pad" — lets the AI think freely, improving summary quality, but is **not stored**
- `<summary>` is the "formal report" — structured, stored in memory
- Similar to Claude's extended thinking: think first, answer second

### 4-Section Structure

| # | Section | Purpose |
|---|---------|---------|
| 1 | What was accomplished | What the user asked for and what was done |
| 2 | Key facts | Technologies, file names, decisions, important details |
| 3 | Errors and fixes | Errors encountered and how they were resolved |
| 4 | Next step | A helpful follow-up suggestion |

**Why 4 sections instead of Claude Code's 9?**

Claude Code needs 9 sections because it's a full IDE assistant tracking every user message, file operation, and debug attempt. A task-oriented agent only needs: what happened, what matters, what broke, and what's next.

### NO_TOOLS_PREAMBLE

```
Respond with TEXT ONLY. Do NOT call any tools.
```

This prefix prevents the model from attempting tool calls during summarization. In Claude Code, this is critical because compact requests inherit the parent session's full tool set. In copilot-clam, the summarization runs in a separate session, but the preamble is kept as a best practice.

## Summarization Pipeline

```
Main conversation (strong model)      Summary session (lightweight model)
┌──────────────────────┐
│ Turn 1: User + AI    │
│ Turn 2: User + AI    │  Collect conversation_log
│ Turn 3: User + AI    │──────────────┐
└──────────────────────┘              │
                                      ▼
                              ┌──────────────────┐
                              │ gpt-5.4-mini     │
                              │ send() non-block  │
                              │ Event listener    │
                              └──────┬───────────┘
                                     │
                                     ▼
                              format_compact_summary()
                                     │
                                     ▼
                              add_memory_entry()
                                     │
                                     ▼
                              memory.json (atomic write)
```

### Why a Separate Session?

1. **Cost** — Main conversation uses a strong model; summarization doesn't need that
2. **Timeout risk** — Summarization reviews the entire conversation and could exceed timeouts
3. **Non-blocking** — Uses `send()` + event listener instead of `send_and_wait()`

## Memory Storage

### Format

```json
{
  "version": 1,
  "entries": [
    {
      "id": "uuid",
      "summary": "Summary:\n1. What was accomplished: ...\n2. Key facts: ...",
      "source": "interactive",
      "created_at": "2025-04-01T10:00:00+00:00"
    }
  ],
  "updated_at": "2025-04-01T10:00:00+00:00"
}
```

### Fields

| Field | Description |
|-------|-------------|
| `id` | UUID for each entry |
| `summary` | Formatted summary text (after `format_compact_summary()`) |
| `source` | Origin: `"interactive"`, `"heartbeat"`, or `"legacy"` |
| `created_at` | ISO 8601 timestamp |

### FIFO Rotation

When entries exceed `MEMORY_MAX_ENTRIES` (default: 50), the oldest entries are removed:

```
[entry_1, entry_2, ..., entry_49, entry_50]  ← at max
                                        + new_entry
[entry_2, entry_3, ..., entry_50, new_entry] ← oldest removed
```

### Atomic Writes

Writes use a tmp-then-rename pattern to prevent corruption:

```python
tmp = memory.json.tmp
write(tmp)
rename(tmp → memory.json)  # atomic on most filesystems
```

## Memory Loading

### Priority-Based Selection

When building the system message, memories are selected with priority:

1. **Same-source entries first** — If loading for an `interactive` session, prioritize interactive memories
2. **Fill remaining slots** — Use other sources (e.g., heartbeat) to reach `MEMORY_FETCH_RECENT` count
3. **Sort by time** — Final selection sorted chronologically

```python
# Example: MEMORY_FETCH_RECENT = 5, loading for "interactive"
own = [interactive_1, interactive_2, interactive_3]  # 3 same-source
others = [heartbeat_1, heartbeat_2, heartbeat_3]     # 3 other-source

selected = [heartbeat_2, heartbeat_3,  # fill 2 remaining slots
            interactive_1, interactive_2, interactive_3]  # all 3 own
# → sorted by created_at
```

### System Message Format

```
The following memories from previous sessions provide context:

[Memory from interactive, 2025-04-01T10:00:00+00:00]:
Summary:
1. What was accomplished: ...
2. Key facts: ...

[Memory from heartbeat, 2025-04-01T11:00:00+00:00]:
Summary:
1. What was accomplished: ...

Use these memories as background context. Resume naturally.
```

## Legacy Format Migration

The system automatically migrates from older formats:

```json
// Old format (feature_tmp style)
{"summaries": ["summary text 1", "summary text 2"], "updated_at": "..."}

// Auto-migrated to
{"version": 1, "entries": [{"id": "...", "summary": "summary text 1", "source": "legacy", ...}], ...}
```

## Concurrency Safety

All memory writes are protected by `asyncio.Lock()`:

```python
_memory_lock = asyncio.Lock()

async def add_memory_entry(summary, source):
    async with _memory_lock:
        memory = load_memory()
        # ... modify ...
        _save_memory_sync(memory)
```

This prevents race conditions when both the interactive session exit and a heartbeat task try to write simultaneously.

## Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `MEMORY_ENABLED` | `false` | Enable/disable the memory system |
| `MEMORY_FILE` | `./memory.json` | Path to the memory file |
| `MEMORY_MAX_ENTRIES` | `50` | Maximum entries before FIFO rotation |
| `MEMORY_FETCH_RECENT` | `5` | Number of entries to load per session |
| `MEMORY_SUMMARY_MODEL` | `gpt-5.4-mini` | Model for summarization |
