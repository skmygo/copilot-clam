"""Session lifecycle — create, resume, send with retry, and event-driven response handling."""

import asyncio
import uuid

from copilot.generated.session_events import SessionEventType

from copilot_clam.config import MAX_RETRIES, RETRY_DELAY, SESSION_CONFIG


class ResponseWaiter:
    """Wait for session idle and collect the last assistant message (no timeout)."""

    def __init__(self):
        self._idle = asyncio.Event()
        self._response = None
        self._error = None

    def handle_event(self, event):
        if event.type == SessionEventType.ASSISTANT_MESSAGE:
            self._response = event
        elif event.type == SessionEventType.SESSION_IDLE:
            self._idle.set()
        elif event.type == SessionEventType.SESSION_ERROR:
            self._error = Exception(
                f"Session error: {getattr(event.data, 'message', str(event.data))}"
            )
            self._idle.set()

    async def wait(self):
        await self._idle.wait()
        if self._error:
            raise self._error
        return self._response

    def reset(self):
        self._idle.clear()
        self._response = None
        self._error = None


def _register_handlers(session, waiter, tracer=None):
    """Register waiter and optional tracer event handlers on a session."""
    session.on(waiter.handle_event)
    if tracer:
        session.on(tracer.handle_event)


async def create_new_session(client, waiter, session_id=None, tracer=None, system_message=None):
    """Create a new session with an explicit session_id for later resume."""
    sid = session_id or str(uuid.uuid4())
    kwargs = {**SESSION_CONFIG}
    if system_message:
        kwargs["system_message"] = system_message
    session = await client.create_session(session_id=sid, **kwargs)
    _register_handlers(session, waiter, tracer)
    print(f"✓ Session created ({sid})")
    return session, sid


async def resume_or_create_session(client, session_id, waiter, tracer=None, system_message=None):
    """Try to resume an existing session; create a new one on failure."""
    try:
        session = await client.resume_session(
            session_id,
            on_permission_request=SESSION_CONFIG["on_permission_request"],
        )
        _register_handlers(session, waiter, tracer)
        print(f"✓ Session resumed ({session_id})")
        return session, session_id
    except Exception as e:
        print(f"⚠ Resume failed ({e}), creating new session...")
        return await create_new_session(client, waiter, tracer=tracer, system_message=system_message)


def is_session_lost(error: Exception) -> bool:
    """Detect session expiry / loss errors."""
    msg = str(error).lower()
    return "session not found" in msg or "session expired" in msg


async def send_with_retry(client, session, session_id, prompt, waiter, tracer=None):
    """Send a message and wait for completion (event-driven, no timeout).

    Automatically recovers from lost sessions.
    """
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            waiter.reset()
            await session.send(prompt)
            response = await waiter.wait()
            return session, session_id, response
        except Exception as e:
            print(f"\n⚠ Call failed ({attempt}/{MAX_RETRIES}): {e}")
            if is_session_lost(e):
                print("  Session lost, attempting recovery...")
                try:
                    session, session_id = await resume_or_create_session(
                        client, session_id, waiter, tracer=tracer
                    )
                    continue
                except Exception as re_err:
                    print(f"  Recovery failed: {re_err}")
            if attempt < MAX_RETRIES:
                print(f"  Retrying in {RETRY_DELAY}s...")
                await asyncio.sleep(RETRY_DELAY)
            else:
                print("  Max retries reached, skipping this request.")
                return session, session_id, None
