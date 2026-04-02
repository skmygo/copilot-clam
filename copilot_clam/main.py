"""Interactive CLI entry point for copilot-clam."""

import asyncio

from copilot import CopilotClient
from langfuse import Langfuse

from copilot_clam.config import (
    LANGFUSE_ENABLED,
    LANGFUSE_PUBLIC_KEY,
    LANGFUSE_SECRET_KEY,
    LANGFUSE_HOST,
    HEARTBEAT_ENABLED,
    HEARTBEAT_INTERVAL,
    HEARTBEAT_FILE,
    SANDBOX_ENABLED,
    SANDBOX_DIR,
    MEMORY_ENABLED,
)
from copilot_clam.session_manager import ResponseWaiter, create_new_session, send_with_retry
from copilot_clam.heartbeat import heartbeat_loop
from copilot_clam.langfuse_tracer import LangfuseTracer
from copilot_clam.memory import build_memory_system_message, summarize_and_save


async def run():
    langfuse = None
    if LANGFUSE_ENABLED:
        langfuse = Langfuse(
            public_key=LANGFUSE_PUBLIC_KEY,
            secret_key=LANGFUSE_SECRET_KEY,
            host=LANGFUSE_HOST,
        )
        print(f"[Langfuse] Connected to {LANGFUSE_HOST}")

    client = CopilotClient()
    await client.start()

    conversation_log = []

    try:
        # Load memory
        system_message = None
        if MEMORY_ENABLED:
            system_message = build_memory_system_message(source="interactive")

        # Interactive session
        interactive_waiter = ResponseWaiter()
        session, session_id = await create_new_session(
            client, interactive_waiter, system_message=system_message,
        )
        tracer = None
        if langfuse:
            tracer = LangfuseTracer(langfuse, session_id=session_id, user_id="anonymous")
            session.on(tracer.handle_event)

        # Start heartbeat background task (independent session)
        hb_task = None
        if HEARTBEAT_ENABLED:
            hb_task = asyncio.create_task(heartbeat_loop(client, langfuse))

        print("Copilot 互動模式（輸入 'exit'、 'quit'、 'q' 或 Ctrl+C 離開）")
        if SANDBOX_ENABLED:
            print(f"  沙箱已啟用：代理限制在 {SANDBOX_DIR}")
        else:
            print("  沙箱已停用")
        if HEARTBEAT_ENABLED:
            print(f"  心跳已啟用：每 {HEARTBEAT_INTERVAL // 60} 分鐘檢查 HEARTBEAT.md")
        else:
            print("  心跳已停用")
        if MEMORY_ENABLED:
            print("  記憶已啟用：結束時自動摘要")
        else:
            print("  記憶已停用")
        if LANGFUSE_ENABLED:
            print("  Langfuse 已啟用")
        else:
            print("  Langfuse 已停用")
        if HEARTBEAT_ENABLED and HEARTBEAT_FILE.exists():
            hb_content = HEARTBEAT_FILE.read_text().strip()
            if hb_content:
                print(f"\n📋 目前 HEARTBEAT.md 內容：")
                for line in hb_content.splitlines():
                    print(f"  {line}")
        print("-" * 40)
        print("💡 提示：可透過對話請 AI 幫你在 HEARTBEAT.md 新增背景任務指令")
        print("-" * 40)

        while True:
            # Check if heartbeat task crashed unexpectedly
            if hb_task and hb_task.done():
                exc = hb_task.exception() if not hb_task.cancelled() else None
                if exc:
                    print(f"\n[Heartbeat] Background task crashed: {exc}, restarting...")
                else:
                    print("\n[Heartbeat] Background task ended, restarting...")
                hb_task = asyncio.create_task(heartbeat_loop(client, langfuse))

            try:
                user_input = await asyncio.to_thread(input, "\nYou: ")
            except (EOFError, asyncio.CancelledError):
                break

            if user_input.strip().lower() in ("exit", "quit", "q"):
                break

            if not user_input.strip():
                continue

            session, session_id, response = await send_with_retry(
                client, session, session_id, user_input,
                interactive_waiter, tracer=tracer,
            )
            if response:
                content = response.data.content
                print(f"\nCopilot: {content}")
                if MEMORY_ENABLED:
                    conversation_log.append(f"User: {user_input}")
                    conversation_log.append(f"AI: {content}")
            else:
                print("\n(No response received, please try again)")
    except (KeyboardInterrupt, asyncio.CancelledError):
        print("\nGoodbye!")
    finally:
        # Summarize and save memory on exit
        if MEMORY_ENABLED and conversation_log:
            print("\n[Memory] Summarizing conversation...")
            try:
                await summarize_and_save(client, conversation_log, source="interactive")
            except Exception as e:
                print(f"[Memory] Save failed: {e}")

        if hb_task:
            hb_task.cancel()
        if langfuse:
            langfuse.flush()
            print("[Langfuse] All traces flushed")
        try:
            await client.stop()
        except (Exception, BaseExceptionGroup):
            pass


def main():
    """CLI entry point."""
    asyncio.run(run())


if __name__ == "__main__":
    main()
