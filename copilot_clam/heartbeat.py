"""Heartbeat — periodic background task runner using an independent session."""

import asyncio

from copilot.generated.session_events import SessionEventType

from copilot_clam.config import HEARTBEAT_INTERVAL, HEARTBEAT_FILE, MEMORY_ENABLED
from copilot_clam.session_manager import ResponseWaiter, create_new_session, send_with_retry
from copilot_clam.langfuse_tracer import LangfuseTracer
from copilot_clam.memory import build_memory_system_message, summarize_and_save


async def heartbeat_loop(client, langfuse):
    """Periodically read HEARTBEAT.md and execute tasks via an independent session."""
    system_message = None
    if MEMORY_ENABLED:
        system_message = build_memory_system_message(source="heartbeat")

    hb_waiter = ResponseWaiter()
    hb_session, hb_sid = await create_new_session(
        client, hb_waiter, session_id="heartbeat", system_message=system_message,
    )
    hb_tracer = None
    if langfuse:
        hb_tracer = LangfuseTracer(langfuse, session_id=hb_sid, user_id="heartbeat")
        hb_session.on(hb_tracer.handle_event)

    await asyncio.sleep(HEARTBEAT_INTERVAL)  # Wait one cycle before first run
    while True:
        try:
            if HEARTBEAT_FILE.exists():
                content = HEARTBEAT_FILE.read_text().strip()
                if content:
                    prompt = (
                        f"[Heartbeat] The following is your periodic task checklist. "
                        f"Check and execute each item.\n"
                        f"- If you did NOT perform any action, reply with 'HEARTBEAT_OK'\n"
                        f"- If you DID perform any action (write/read files, run commands, etc.), "
                        f"report what you did in detail. Do NOT reply HEARTBEAT_OK\n\n"
                        f"{content}"
                    )
                    tool_used = False

                    def _track_tools(event):
                        nonlocal tool_used
                        if event.type == SessionEventType.TOOL_EXECUTION_START:
                            tool_used = True

                    hb_session.on(_track_tools)

                    print(f"\n💓 Heartbeat triggered...")
                    hb_session, hb_sid, response = await send_with_retry(
                        client, hb_session, hb_sid, prompt, hb_waiter, tracer=hb_tracer
                    )
                    if response:
                        text = response.data.content
                        did_work = tool_used or text.strip() != "HEARTBEAT_OK"
                        if did_work:
                            print(f"\n[Heartbeat] {text}")
                        else:
                            print("💓 All good")
                        if MEMORY_ENABLED and did_work:
                            try:
                                hb_log = [f"Result:\n{text}"]
                                await summarize_and_save(client, hb_log, source="heartbeat")
                            except Exception as e:
                                print(f"  [Memory] Heartbeat memory save failed: {e}")
                    else:
                        print("\n[Heartbeat] No response")
        except asyncio.CancelledError:
            raise
        except Exception as e:
            print(f"\n[Heartbeat] Error: {e}")
        print("\nYou: ", end="", flush=True)
        await asyncio.sleep(HEARTBEAT_INTERVAL)
