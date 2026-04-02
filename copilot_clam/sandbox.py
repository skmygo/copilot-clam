"""Sandbox security — restrict the agent to operate within a designated directory.

Uses working_directory + on_pre_tool_use hook:
- working_directory — sets the agent's working directory
- on_pre_tool_use — enforces path boundaries; blocks dangerous commands
"""

import os

DANGEROUS_PATTERNS = [
    "rm -rf /",
    "rm -rf ~",
    "mkfs",
    ":(){",           # fork bomb
    "dd if=/dev/zero",
    "dd if=/dev/random",
    "format c:",
    "diskpart",
]


def is_path_allowed(path: str, sandbox_dir: str) -> bool:
    """Check whether a path falls within the sandbox directory."""
    resolved = os.path.abspath(path)
    return resolved.startswith(sandbox_dir + os.sep) or resolved == sandbox_dir


# Files that are allowed full access regardless of sandbox boundaries
ALLOWED_FULL_ACCESS_FILES: list[str] = []


def create_pre_tool_hook(sandbox_dir: str):
    """Create an on_pre_tool_use hook bound to the given sandbox directory."""
    sandbox_dir = os.path.abspath(sandbox_dir)

    async def pre_tool_hook(input_data, invocation):
        tool_name = input_data.get("toolName", "")
        tool_args = input_data.get("toolArgs", {})
        if not isinstance(tool_args, dict):
            tool_args = {}

        file_path = tool_args.get("file_path", "")

        # Whitelisted files — allow all operations
        if file_path:
            resolved_path = os.path.abspath(file_path)
            if resolved_path in ALLOWED_FULL_ACCESS_FILES:
                return {"permissionDecision": "allow"}

        # Read / view — allow reading any path
        if tool_name in ("read", "view"):
            return {"permissionDecision": "allow"}

        # Write / edit — enforce sandbox boundary
        if tool_name in ("write", "edit"):
            if file_path and not is_path_allowed(file_path, sandbox_dir):
                print(f"  [Blocked] {tool_name} attempted access outside sandbox")
                print(f"           Path: {file_path}")
                print(f"           Allowed: {sandbox_dir}")
                return {
                    "permissionDecision": "deny",
                    "permissionDecisionReason": (
                        f"Access denied. Only paths inside {sandbox_dir} are allowed. "
                        f"Attempted: {os.path.abspath(file_path)}"
                    ),
                }

        # Shell commands — block dangerous patterns
        if tool_name in ("shell", "bash"):
            command = str(tool_args.get("command", ""))
            for pattern in DANGEROUS_PATTERNS:
                if pattern.lower() in command.lower():
                    print(f"  [Blocked] Dangerous command: contains '{pattern}'")
                    return {
                        "permissionDecision": "deny",
                        "permissionDecisionReason": f"Dangerous command blocked: '{pattern}'",
                    }

        return {"permissionDecision": "allow"}

    return pre_tool_hook
