"""Structured memory system — cross-session context continuation.

Uses a compact prompt design inspired by Claude Code's prompt.ts to produce
structured summaries via an independent session with a lightweight model.

Design reference:
  https://github.com/hangsman/claude-code-source/blob/main/src/services/compact/prompt.ts
"""

import asyncio
import json
import re
import uuid
from datetime import datetime, timezone

from copilot import CopilotClient, PermissionHandler
from copilot.generated.session_events import SessionEventType

from copilot_clam.config import (
    MEMORY_FILE,
    MEMORY_MAX_ENTRIES,
    MEMORY_FETCH_RECENT,
    MEMORY_SUMMARY_MODEL,
)


# ──────────────────────────────────────────────
# Compact Prompt constants
# ──────────────────────────────────────────────

NO_TOOLS_PREAMBLE = "Respond with TEXT ONLY. Do NOT call any tools.\n\n"

COMPACT_PROMPT = """Summarize the following conversation.
First, think step-by-step inside <analysis> tags.
Then, write your final summary inside <summary> tags with these 4 sections:

1. What was accomplished: What did the user ask for and what did we do?
2. Key facts: Technologies, file names, decisions, and important details.
3. Errors and fixes: Any errors encountered and how they were resolved.
4. Next step: Suggest a simple follow-up the user might want to do next.

Rules:
- Use the SAME LANGUAGE as the user for all content (if user speaks Chinese, write in Chinese).
- Do NOT mention implementation details such as databases, tables, storage format, or file paths. Only summarize what the user sees and cares about.
- For "Next step", always give a brief, helpful suggestion even if the conversation seems complete. Never write just "None".

<analysis>
[Your thought process here]
</analysis>

<summary>
1. What was accomplished:
   [Description]

2. Key facts:
   - [Fact 1]
   - [Fact 2]

3. Errors and fixes:
   - [Error → Fix]

4. Next step:
   [A helpful suggestion for what to do next]
</summary>
"""

# Concurrency guard
_memory_lock = asyncio.Lock()


# ──────────────────────────────────────────────
# Prompt construction
# ──────────────────────────────────────────────

def get_compact_prompt(
    transcript: str,
    custom_instructions: str | None = None,
) -> str:
    """Build a compact prompt (transcript + summarization instructions)."""
    prompt = NO_TOOLS_PREAMBLE
    prompt += f"Conversation transcript:\n\n{transcript}\n\n"
    prompt += COMPACT_PROMPT
    if custom_instructions and custom_instructions.strip():
        prompt += f"\nAdditional Instructions:\n{custom_instructions}"
    return prompt


# ──────────────────────────────────────────────
# Summary formatting
# ──────────────────────────────────────────────

def format_compact_summary(raw_summary: str) -> str:
    """Post-process raw AI summary:
    1. Strip <analysis> scratch blocks
    2. Extract <summary> content
    3. Clean excessive blank lines
    """
    result = raw_summary
    result = re.sub(r"<analysis>[\s\S]*?</analysis>", "", result)

    match = re.search(r"<summary>([\s\S]*?)</summary>", result)
    if match:
        content = match.group(1).strip()
        result = f"Summary:\n{content}"

    result = re.sub(r"\n\n+", "\n\n", result)
    return result.strip()


# ──────────────────────────────────────────────
# Memory file I/O
# ──────────────────────────────────────────────

def _empty_memory() -> dict:
    return {"version": 1, "entries": [], "updated_at": None}


def load_memory() -> dict:
    """Read memory.json, handling missing / corrupt / legacy formats."""
    if not MEMORY_FILE.exists():
        return _empty_memory()

    try:
        with open(MEMORY_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        print(f"  [Memory] memory.json corrupt ({e}), starting fresh")
        backup = MEMORY_FILE.with_suffix(".json.bak")
        MEMORY_FILE.rename(backup)
        print(f"  [Memory] Backed up to {backup}")
        return _empty_memory()

    # Legacy format migration ({"summaries": [...]} -> versioned)
    if "summaries" in data and "entries" not in data:
        print("  [Memory] Legacy format detected, migrating...")
        entries = []
        for s in data["summaries"]:
            entries.append({
                "id": str(uuid.uuid4()),
                "summary": s,
                "source": "legacy",
                "created_at": data.get("updated_at", datetime.now(timezone.utc).isoformat()),
            })
        return {"version": 1, "entries": entries, "updated_at": data.get("updated_at")}

    return data


def _save_memory_sync(memory: dict):
    """Synchronous write to memory.json (called under lock)."""
    memory["updated_at"] = datetime.now(timezone.utc).isoformat()
    tmp = MEMORY_FILE.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(memory, f, ensure_ascii=False, indent=2)
    tmp.rename(MEMORY_FILE)


# ──────────────────────────────────────────────
# Memory entry management
# ──────────────────────────────────────────────

async def add_memory_entry(summary: str, source: str):
    """Add a memory entry; FIFO-rotate when exceeding max entries."""
    async with _memory_lock:
        memory = load_memory()
        entry = {
            "id": str(uuid.uuid4()),
            "summary": summary,
            "source": source,
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        memory["entries"].append(entry)

        if len(memory["entries"]) > MEMORY_MAX_ENTRIES:
            overflow = len(memory["entries"]) - MEMORY_MAX_ENTRIES
            memory["entries"] = memory["entries"][overflow:]
            print(f"  [Memory] Rotated {overflow} old entries (max {MEMORY_MAX_ENTRIES})")

        _save_memory_sync(memory)
        print(f"  [Memory] Saved (source={source}, total {len(memory['entries'])} entries)")


# ──────────────────────────────────────────────
# Structured summarization (independent session + lightweight model)
# ──────────────────────────────────────────────

async def summarize_conversation(
    client: CopilotClient,
    conversation_log: list[str],
    custom_instructions: str | None = None,
) -> str | None:
    """Produce a structured summary using an independent session with a lightweight model."""
    transcript = "\n".join(conversation_log)
    prompt = get_compact_prompt(transcript, custom_instructions)

    result = None
    done = asyncio.Event()

    async with await client.create_session(
        model=MEMORY_SUMMARY_MODEL,
        on_permission_request=PermissionHandler.approve_all,
    ) as session:

        def on_event(event):
            nonlocal result
            if event.type == SessionEventType.ASSISTANT_MESSAGE:
                result = event.data.content
            elif event.type == SessionEventType.SESSION_IDLE:
                done.set()

        session.on(on_event)

        print(f"  [Memory] Summarizing... (model: {MEMORY_SUMMARY_MODEL})")
        await session.send(prompt)

        try:
            await asyncio.wait_for(done.wait(), timeout=120)
        except TimeoutError:
            print("  [Memory] Summary timed out (120s), skipping")
            return None

    return result


# ──────────────────────────────────────────────
# Build system_message from memory
# ──────────────────────────────────────────────

def build_memory_system_message(source: str = "interactive") -> dict | None:
    """Load recent memories, prioritizing same-source entries."""
    memory = load_memory()
    entries = memory.get("entries", [])

    if not entries:
        print("  [Memory] No history (first conversation)")
        return None

    own = [e for e in entries if e.get("source") == source]
    others = [e for e in entries if e.get("source") != source]

    selected = own[-MEMORY_FETCH_RECENT:]
    remaining = MEMORY_FETCH_RECENT - len(selected)
    if remaining > 0:
        selected = others[-remaining:] + selected

    selected.sort(key=lambda e: e.get("created_at", ""))

    parts = []
    for e in selected:
        s = e.get("source", "unknown")
        created = e.get("created_at", "unknown")
        summary = e.get("summary", "")
        parts.append(f"[Memory from {s}, {created}]:\n{summary}")

    content = (
        "The following memories from previous sessions provide context:\n\n"
        + "\n\n".join(parts)
        + "\n\nUse these memories as background context. Resume naturally."
    )

    print(f"  [Memory] Loaded {len(selected)} entries (source={source} prioritized)")
    return {"content": content}


# ──────────────────────────────────────────────
# High-level: summarize and save
# ──────────────────────────────────────────────

async def summarize_and_save(
    client: CopilotClient,
    conversation_log: list[str],
    source: str = "interactive",
    custom_instructions: str | None = None,
):
    """Summarize a conversation log and persist to memory."""
    if not conversation_log:
        return

    raw_summary = await summarize_conversation(client, conversation_log, custom_instructions)
    if not raw_summary:
        print("  [Memory] No summary produced, skipping save")
        return

    formatted = format_compact_summary(raw_summary)
    print(f"  [Memory] Summary complete ({len(formatted)} chars)")
    await add_memory_entry(formatted, source)
