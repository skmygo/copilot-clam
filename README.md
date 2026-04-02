# copilot-clam

An interactive AI agent framework built on the [GitHub Copilot SDK](https://github.com/github/copilot-sdk). Features structured memory, background heartbeat tasks, sandbox security, and Langfuse observability — all in a clean, extensible Python package.

## Features

- **Interactive multi-turn conversations** — CLI-based chat with automatic session recovery and retry logic
- **Structured memory system** — Cross-session context using compact prompt summarization (inspired by [Claude Code](https://github.com/hangsman/claude-code-source/blob/main/src/services/compact/prompt.ts))
- **Heartbeat background tasks** — Periodic automated task execution via independent sessions
- **Sandbox security** — Optional path-based isolation with dangerous command blocking
- **Langfuse tracing** — Full observability: traces, spans, token usage, and cost tracking
- **Infinite sessions** — Automatic context compaction when the context window fills up
- **BYOK support** — Bring your own API key (OpenAI, Anthropic, Azure, Ollama, etc.)

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                     copilot-clam                        │
│                                                         │
│  ┌──────────┐  ┌───────────┐  ┌──────────────────────┐ │
│  │  main.py │  │ heartbeat │  │  memory (compact      │ │
│  │  (CLI)   │  │ (background│  │  prompt + lightweight │ │
│  │          │  │  tasks)   │  │  model summarization) │ │
│  └────┬─────┘  └─────┬─────┘  └──────────┬───────────┘ │
│       │              │                    │             │
│       ▼              ▼                    ▼             │
│  ┌─────────────────────────────────────────────────┐   │
│  │           session_manager                        │   │
│  │   (create / resume / send_with_retry)            │   │
│  └──────────────────────┬──────────────────────────┘   │
│                         │                               │
│  ┌──────────┐  ┌───────┴────────┐  ┌────────────────┐ │
│  │ sandbox  │  │ Copilot SDK    │  │ langfuse_tracer │ │
│  │ (hooks)  │  │ (CopilotClient)│  │ (observability) │ │
│  └──────────┘  └───────┬────────┘  └────────────────┘ │
│                         │                               │
└─────────────────────────┼───────────────────────────────┘
                          │
                          ▼
                  GitHub Copilot CLI
                     ↕
                Model Provider
```

## Prerequisites

- **Python 3.12+**
- **GitHub Copilot CLI** installed and authenticated (`copilot --version`)
- **GitHub Copilot subscription** (Individual, Business, or Enterprise) — not required for BYOK
- **Langfuse** account or self-hosted instance (for tracing)

## Quick Start

```bash
# Clone the repository
git clone https://github.com/copilot-clam/copilot-clam.git
cd copilot-clam

# Create virtual environment and install
uv venv && source .venv/bin/activate
uv pip install -e .

# Configure environment
cp .env.example .env
# Edit .env with your Langfuse credentials

# Run
copilot-clam
# or
python -m copilot_clam.main
```

## Configuration

All settings are managed via environment variables (`.env` file). See [.env.example](.env.example) for all available options.

| Variable | Default | Description |
|----------|---------|-------------|
| `COPILOT_MODEL` | `claude-sonnet-4.6` | Model to use for the main conversation |
| `SANDBOX_ENABLED` | `false` | Restrict agent to `SANDBOX_DIR` |
| `SANDBOX_DIR` | `./workspace` | Sandbox working directory |
| `LANGFUSE_HOST` | — | Langfuse server URL |
| `LANGFUSE_PUBLIC_KEY` | — | Langfuse public key |
| `LANGFUSE_SECRET_KEY` | — | Langfuse secret key |
| `HEARTBEAT_ENABLED` | `false` | Enable periodic background tasks |
| `HEARTBEAT_INTERVAL` | `10` | Heartbeat interval in minutes |
| `MEMORY_ENABLED` | `false` | Enable cross-session memory |
| `MEMORY_MAX_ENTRIES` | `50` | Maximum memory entries (FIFO rotation) |
| `MEMORY_SUMMARY_MODEL` | `gpt-5.4-mini` | Lightweight model for summarization |

For detailed configuration, see [doc/configuration.md](doc/configuration.md).

## Documentation

Detailed design documentation is available in the [`doc/`](doc/) directory:

| Document | Description |
|----------|-------------|
| [Architecture](doc/architecture.md) | System design, module relationships, data flow |
| [Memory System](doc/memory-system.md) | Compact prompt design, summarization pipeline |
| [Session Management](doc/session-management.md) | Session lifecycle, retry, recovery |
| [Heartbeat](doc/heartbeat.md) | Background task automation |
| [Sandbox](doc/sandbox.md) | Security model, path restrictions |
| [Langfuse Tracing](doc/langfuse-tracing.md) | Observability, event-to-trace mapping |
| [Configuration](doc/configuration.md) | All environment variables and options |

## Project Structure

```
copilot-clam/
├── copilot_clam/              # Python package
│   ├── __init__.py
│   ├── main.py                # CLI entry point
│   ├── config.py              # Environment-based configuration
│   ├── session_manager.py     # Session lifecycle & retry
│   ├── memory.py              # Structured memory system
│   ├── heartbeat.py           # Background task runner
│   ├── langfuse_tracer.py     # Langfuse tracing integration
│   └── sandbox.py             # Sandbox security module
├── examples/                  # Example scripts
│   ├── structured_memory_demo.py
│   └── README.md
├── doc/                       # Design documentation
├── workspace/                 # Default sandbox directory
├── HEARTBEAT.md               # Heartbeat task checklist
├── pyproject.toml             # Package metadata & dependencies
├── .env.example               # Environment variable template
├── LICENSE                    # MIT License
└── README.md
```

## Examples

See the [`examples/`](examples/) directory for runnable demo scripts:

- **Structured Memory Demo** — Multi-turn conversation → structured summarization → memory persistence → context continuation

```bash
python examples/structured_memory_demo.py
```

## Contributing

Contributions are welcome! Please:

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Make your changes
4. Run tests (`pytest`)
5. Commit (`git commit -m 'Add amazing feature'`)
6. Push (`git push origin feature/amazing-feature`)
7. Open a Pull Request

## License

This project is licensed under the MIT License — see [LICENSE](LICENSE) for details.
