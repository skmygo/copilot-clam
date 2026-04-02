# Examples

## Structured Memory Demo

Demonstrates the memory system's compact prompt design — the core innovation of copilot-clam.

### What it does

1. **Demo 1 (Build Memory):** Runs a 3-turn conversation, then uses a lightweight model in a separate session to produce a structured summary, and saves it to `demo_memory.json`

2. **Demo 2 (Verify Continuation):** Starts a new session, loads the saved memory, and asks the AI to recall details from the previous conversation

### Run

```bash
# From project root
python examples/structured_memory_demo.py
```

### Prerequisites

- GitHub Copilot CLI installed and authenticated
- Python 3.12+
- `github-copilot-sdk` installed

### Key concepts demonstrated

| Concept | Description |
|---------|-------------|
| Compact Prompt | Structured summarization template (4 sections) |
| `<analysis>` + `<summary>` | Two-phase output: think first, then answer |
| `format_compact_summary()` | Post-processing: strip drafts, extract essentials |
| Independent session | Summarization uses a separate, lightweight model session |
| Non-blocking send | Uses `send()` + event listeners instead of `send_and_wait()` |
