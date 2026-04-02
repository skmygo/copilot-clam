"""
Structured Memory Demo — Compact Prompt Summarization

Demonstrates the memory system's compact prompt design:
- Demo 1: Multi-turn conversation → structured summarization → memory persistence
- Demo 2: Load memory → verify AI retains context from previous session

Design inspiration:
  Claude Code's compact prompt (prompt.ts)
  https://github.com/hangsman/claude-code-source/blob/main/src/services/compact/prompt.ts

Usage:
  python examples/structured_memory_demo.py
"""

import asyncio
import json
import os
import re
import sys

from copilot import CopilotClient, PermissionHandler
from copilot.generated.session_events import SessionEventType

# ── Configuration ──
SUMMARY_MODEL = os.environ.get("MEMORY_SUMMARY_MODEL", "gpt-5.4-mini")
MEMORY_FILE = os.path.join(os.path.dirname(__file__), "demo_memory.json")

# ── Compact Prompt (same design as copilot_clam.memory) ──
NO_TOOLS_PREAMBLE = "Respond with TEXT ONLY. Do NOT call any tools.\n\n"

COMPACT_PROMPT = """Summarize the following conversation.
First, think step-by-step inside <analysis> tags.
Then, write your final summary inside <summary> tags with these 4 sections:

1. What was accomplished: What did the user ask for and what did we do?
2. Key facts: Technologies, file names, decisions, and important details.
3. Errors and fixes: Any errors encountered and how they were resolved.
4. Next step: Suggest a simple follow-up the user might want to do next.

Rules:
- Use the SAME LANGUAGE as the user for all content.
- Do NOT mention implementation details. Only summarize what the user sees and cares about.
- For "Next step", always give a brief, helpful suggestion. Never write just "None".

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


def get_compact_prompt(transcript, custom_instructions=None):
    prompt = NO_TOOLS_PREAMBLE + f"Conversation transcript:\n\n{transcript}\n\n" + COMPACT_PROMPT
    if custom_instructions and custom_instructions.strip():
        prompt += f"\nAdditional Instructions:\n{custom_instructions}"
    return prompt


def format_compact_summary(raw_summary):
    result = re.sub(r"<analysis>[\s\S]*?</analysis>", "", raw_summary)
    match = re.search(r"<summary>([\s\S]*?)</summary>", result)
    if match:
        result = f"Summary:\n{match.group(1).strip()}"
    return re.sub(r"\n\n+", "\n\n", result).strip()


def build_continuation_message(summary):
    formatted = format_compact_summary(summary)
    return (
        "This session is being continued from a previous conversation "
        "that ran out of context. The summary below covers the earlier portion.\n\n"
        f"{formatted}\n\n"
        "Continue the conversation from where it left off. "
        "Resume directly — do not acknowledge the summary."
    )


def load_memory():
    if os.path.exists(MEMORY_FILE):
        with open(MEMORY_FILE, encoding="utf-8") as f:
            return json.load(f)
    return {"summaries": [], "updated_at": None}


def save_memory(memory):
    from datetime import datetime, timezone
    memory["updated_at"] = datetime.now(timezone.utc).isoformat()
    with open(MEMORY_FILE, "w", encoding="utf-8") as f:
        json.dump(memory, f, ensure_ascii=False, indent=2)
    print(f"  [Memory] Written to {MEMORY_FILE}")


def build_memory_system_message():
    memory = load_memory()
    summaries = memory.get("summaries", [])
    if summaries:
        content = build_continuation_message(summaries[-1])
        print("  [Memory] Loaded latest structured summary")
        return {"content": content}
    print("  [Memory] No history (first run)")
    return {"content": "This is the first conversation. No prior memory."}


async def summarize_conversation(client, conversation_log, custom_instructions=None):
    transcript = "\n".join(conversation_log)
    prompt = get_compact_prompt(transcript, custom_instructions)

    result = None
    done = asyncio.Event()

    async with await client.create_session(
        model=SUMMARY_MODEL,
        on_permission_request=PermissionHandler.approve_all,
    ) as session:
        def on_event(event):
            nonlocal result
            if event.type == SessionEventType.ASSISTANT_MESSAGE:
                result = event.data.content
            elif event.type == SessionEventType.SESSION_IDLE:
                done.set()

        session.on(on_event)
        print(f"  [Summary] Using model: {SUMMARY_MODEL}")
        await session.send(prompt)

        try:
            await asyncio.wait_for(done.wait(), timeout=120)
        except TimeoutError:
            print("  [Summary] Timed out (120s)")
            return None

    return result


# ── Demo 1: Build Memory ──

async def demo_structured_summary(client):
    print("=" * 60)
    print("Demo 1: Structured Summary (Build Memory)")
    print("=" * 60)

    system_msg = build_memory_system_message()
    conversation_log = []

    async with await client.create_session(
        model="claude-sonnet-4.6",
        on_permission_request=PermissionHandler.approve_all,
        system_message=system_msg,
    ) as session:
        questions = [
            "My name is Alice and my favorite language is Python. Remember this.",
            "I have a cat named Whiskers, she's 3 years old.",
            "I'm traveling to Tokyo next week. Suggest one attraction.",
        ]

        for i, q in enumerate(questions, 1):
            print(f"\n--- Turn {i} ---")
            print(f"  Q: {q[:80]}")
            conversation_log.append(f"User: {q}")
            try:
                response = await session.send_and_wait(q, timeout=120)
            except TimeoutError:
                conversation_log.append("AI: (timed out)")
                continue
            if response:
                content = response.data.content
                conversation_log.append(f"AI: {content}")
                print(f"  A: {content[:300]}{'...' if len(content) > 300 else ''}")

    print("\n--- Summarizing with lightweight model ---")
    raw_summary = await summarize_conversation(
        client, conversation_log,
        custom_instructions="Focus on recording the user's personal information and preferences.",
    )

    if raw_summary:
        formatted = format_compact_summary(raw_summary)
        print(f"\n  --- Formatted Summary ({len(formatted)} chars) ---")
        print(f"  {formatted[:600]}{'...' if len(formatted) > 600 else ''}")

        memory = load_memory()
        memory["summaries"].append(formatted)
        save_memory(memory)


# ── Demo 2: Verify Memory Continuation ──

async def demo_continue_with_memory(client):
    print("\n" + "=" * 60)
    print("Demo 2: Load Memory (Verify Continuation)")
    print("=" * 60)

    system_msg = build_memory_system_message()

    async with await client.create_session(
        model="claude-sonnet-4.6",
        on_permission_request=PermissionHandler.approve_all,
        system_message=system_msg,
    ) as session:
        test_questions = [
            "What's my name? What's my favorite programming language?",
            "What's my cat's name? How old?",
            "Where am I traveling next week?",
        ]

        for i, q in enumerate(test_questions, 1):
            print(f"\n--- Test {i} ---")
            print(f"  Q: {q}")
            try:
                response = await session.send_and_wait(q, timeout=120)
            except TimeoutError:
                continue
            if response:
                content = response.data.content
                print(f"  A: {content[:400]}{'...' if len(content) > 400 else ''}")


# ── Main ──

async def main():
    print("Structured Memory Demo: Compact Prompt Summarization\n")

    if os.path.exists(MEMORY_FILE):
        os.remove(MEMORY_FILE)
        print(f"[Cleanup] Removed old {MEMORY_FILE}\n")

    client = CopilotClient()
    await client.start()

    await demo_structured_summary(client)
    await demo_continue_with_memory(client)

    await client.stop()

    print("\n" + "=" * 60)
    print("Key Takeaways:")
    print("  1. Compact Prompt — structured template instead of 'please summarize'")
    print("  2. <analysis> + <summary> — think first, answer second")
    print("  3. format_compact_summary() — strip drafts, extract essentials")
    print("  4. Independent session + lightweight model — cost-efficient")
    print("  5. Non-blocking send() + event listener — no timeout issues")


if __name__ == "__main__":
    asyncio.run(main())
