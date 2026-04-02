"""Configuration — environment-based settings for all subsystems."""

import os
from pathlib import Path

from dotenv import load_dotenv
from copilot import PermissionHandler

# Load .env from project root (one level up from this file)
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_PROJECT_ROOT / ".env")

# ── Retry ──
MAX_RETRIES = 10
RETRY_DELAY = 2

# ── Sandbox ──
SANDBOX_ENABLED = os.environ.get("SANDBOX_ENABLED", "false").lower() == "true"
SANDBOX_DIR = os.path.abspath(os.environ.get("SANDBOX_DIR", "./workspace"))

# ── Session ──
SESSION_CONFIG = {
    "model": os.environ.get("COPILOT_MODEL", "claude-sonnet-4.6"),
    "on_permission_request": PermissionHandler.approve_all,
    "skill_directories": ["./.claude/skills"],
    "infinite_sessions": {
        "enabled": True,
        "background_compaction_threshold": 0.70,
        "buffer_exhaustion_threshold": 0.80,
    },
}

if SANDBOX_ENABLED:
    from copilot_clam.sandbox import create_pre_tool_hook

    os.makedirs(SANDBOX_DIR, exist_ok=True)
    SESSION_CONFIG["working_directory"] = SANDBOX_DIR
    SESSION_CONFIG["hooks"] = {
        "on_pre_tool_use": create_pre_tool_hook(SANDBOX_DIR),
    }

# ── Langfuse ──
LANGFUSE_ENABLED = os.environ.get("LANGFUSE_ENABLED", "false").lower() == "true"
LANGFUSE_PUBLIC_KEY = os.environ.get("LANGFUSE_PUBLIC_KEY", "")
LANGFUSE_SECRET_KEY = os.environ.get("LANGFUSE_SECRET_KEY", "")
LANGFUSE_HOST = os.environ.get("LANGFUSE_HOST", "")

# ── Heartbeat ──
HEARTBEAT_ENABLED = os.environ.get("HEARTBEAT_ENABLED", "false").lower() == "true"
HEARTBEAT_INTERVAL = int(os.environ.get("HEARTBEAT_INTERVAL", "10")) * 60  # minutes -> seconds
HEARTBEAT_FILE = Path("HEARTBEAT.md")

# ── Memory ──
MEMORY_ENABLED = os.environ.get("MEMORY_ENABLED", "false").lower() == "true"
MEMORY_FILE = Path(os.environ.get("MEMORY_FILE", "./memory.json")).resolve()
MEMORY_MAX_ENTRIES = int(os.environ.get("MEMORY_MAX_ENTRIES", "50"))
MEMORY_FETCH_RECENT = int(os.environ.get("MEMORY_FETCH_RECENT", "5"))
MEMORY_SUMMARY_MODEL = os.environ.get("MEMORY_SUMMARY_MODEL", "gpt-5.4-mini")
