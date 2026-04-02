"""Langfuse tracer — maps Copilot SDK session events to Langfuse traces.

One user question = one trace, with multiple turns as child spans:

  user.message   -> create trace (root span)
  turn_start     -> create turn span (child)
  usage          -> buffer model / tokens / cost
  message        -> create generation (attached to turn span)
  tool.start     -> create tool span (attached to root)
  tool.complete  -> span.end()
  turn_end       -> end turn span
  session.idle   -> end root span (trace complete)
"""

from copilot.generated.session_events import SessionEventType
from langfuse import Langfuse


class LangfuseTracer:

    def __init__(self, langfuse: Langfuse, session_id: str, user_id: str = "anonymous"):
        self.langfuse = langfuse
        self.session_id = session_id
        self.user_id = user_id
        self.root_span = None
        self.trace_id: str | None = None
        self.turn_span = None
        self.turn_count = 0
        self.pending_usage: dict | None = None
        self.tool_spans: dict[str, object] = {}

    def _flush_pending_usage(self, output=None, metadata_extra=None):
        """Flush buffered usage as a generation observation."""
        if not self.pending_usage:
            return
        parent = self.turn_span or self.root_span
        if not parent:
            self.pending_usage = None
            return

        usage = self.pending_usage
        meta = {
            "duration_ms": usage.get("duration_ms"),
            "cache_read_tokens": usage.get("cache_read_tokens", 0),
            "cost": usage.get("cost", 0),
        }
        if metadata_extra:
            meta.update(metadata_extra)

        gen = parent.start_observation(
            name="llm-call",
            as_type="generation",
            model=usage.get("model"),
            output=output,
            usage_details={
                "input": usage.get("input_tokens", 0),
                "output": usage.get("output_tokens", 0),
            },
            metadata=meta,
        )
        gen.end()

        print(
            f"  [Langfuse] Generation: model={usage.get('model')}, "
            f"in={usage.get('input_tokens')}, out={usage.get('output_tokens')}, "
            f"cost={usage.get('cost')}"
        )
        self.pending_usage = None

    def handle_event(self, event):
        """Unified event handler — dispatches based on event type."""

        if event.type == SessionEventType.USER_MESSAGE:
            self.trace_id = Langfuse.create_trace_id()
            self.turn_count = 0
            self.root_span = self.langfuse.start_span(
                name="copilot-request",
                trace_context={"trace_id": self.trace_id},
                input=event.data.content,
            )
            self.root_span.update_trace(
                name=event.data.content[:80],
                session_id=self.session_id,
                user_id=self.user_id,
                input=event.data.content,
            )
            print(f"  [Langfuse] Trace created: {event.data.content[:50]}")

        elif event.type == SessionEventType.ASSISTANT_TURN_START:
            if self.root_span:
                self.turn_span = self.root_span.start_span(
                    name=f"turn-{self.turn_count}",
                    metadata={"turn_id": event.data.turn_id},
                )
                self.turn_count += 1

        elif event.type == SessionEventType.ASSISTANT_USAGE:
            self._flush_pending_usage()
            self.pending_usage = {
                "model": event.data.model,
                "input_tokens": event.data.input_tokens or 0,
                "output_tokens": event.data.output_tokens or 0,
                "cache_read_tokens": event.data.cache_read_tokens or 0,
                "cost": event.data.cost or 0,
                "duration_ms": event.data.duration,
            }

        elif event.type == SessionEventType.ASSISTANT_MESSAGE:
            self._flush_pending_usage(
                output=event.data.content,
                metadata_extra={"message_id": event.data.message_id},
            )

        elif event.type == SessionEventType.TOOL_EXECUTION_START:
            if self.root_span:
                span = self.root_span.start_span(
                    name=f"tool:{event.data.tool_name}",
                    input=event.data.arguments,
                )
                self.tool_spans[event.data.tool_call_id] = span

        elif event.type == SessionEventType.TOOL_EXECUTION_COMPLETE:
            span = self.tool_spans.pop(event.data.tool_call_id, None)
            if span:
                if event.data.success:
                    span.update(output={"success": True})
                else:
                    span.update(
                        output={"success": False},
                        status_message=str(event.data.error),
                        level="ERROR",
                    )
                span.end()

        elif event.type == SessionEventType.ASSISTANT_TURN_END:
            self._flush_pending_usage()
            if self.turn_span:
                self.turn_span.end()
                self.turn_span = None

        elif event.type == SessionEventType.SESSION_IDLE:
            if self.root_span:
                self.root_span.end()
                self.root_span = None
            print(f"  [Langfuse] Trace complete ({self.turn_count} turns)")

        elif event.type == SessionEventType.SESSION_ERROR:
            if self.root_span:
                self.langfuse.create_event(
                    name="error",
                    trace_context={"trace_id": self.trace_id},
                    metadata={
                        "error_type": event.data.error_type,
                        "message": event.data.message,
                    },
                    level="ERROR",
                )
