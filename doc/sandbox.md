# Sandbox Security

## Overview

The sandbox module restricts the agent's file system access to a designated directory (`SANDBOX_DIR`), providing a safety boundary for autonomous agent operations. It uses the Copilot SDK's `on_pre_tool_use` hook to intercept and validate every tool invocation.

## Security Model

```
┌─────────────────────────────────────────────┐
│             Tool Invocation                  │
│                                              │
│  ┌─────────┐  ┌────────┐  ┌──────────────┐ │
│  │  read   │  │ write  │  │    shell     │ │
│  │  view   │  │ edit   │  │    bash      │ │
│  └────┬────┘  └───┬────┘  └──────┬───────┘ │
│       │           │              │          │
│       ▼           ▼              ▼          │
│    ALLOW       PATH CHECK    PATTERN CHECK  │
│   (always)     (sandbox)     (dangerous?)   │
│                   │              │          │
│              ┌────┴────┐   ┌────┴────┐     │
│              │ Inside  │   │  Safe   │     │
│              │sandbox? │   │command? │     │
│              └────┬────┘   └────┬────┘     │
│              Yes / No      Yes / No        │
│               │    │        │    │         │
│              ✓    ✗        ✓    ✗          │
│            ALLOW  DENY   ALLOW  DENY       │
└─────────────────────────────────────────────┘
```

## Access Policies

### Read Access
- **Policy:** Allow all paths
- **Rationale:** Reading files outside the sandbox is needed for understanding context (config files, documentation, etc.) and poses no risk

### Write / Edit Access
- **Policy:** Only paths within `SANDBOX_DIR`
- **Exception:** Files in `ALLOWED_FULL_ACCESS_FILES` whitelist
- **Validation:** Uses `os.path.abspath()` to resolve symlinks and prevent `../` traversal

```python
def is_path_allowed(path, sandbox_dir):
    resolved = os.path.abspath(path)
    return resolved.startswith(sandbox_dir + os.sep) or resolved == sandbox_dir
```

### Shell Command Access
- **Policy:** Block dangerous patterns, allow everything else
- **Blocked patterns:**

| Pattern | Threat |
|---------|--------|
| `rm -rf /` | Root filesystem deletion |
| `rm -rf ~` | Home directory deletion |
| `mkfs` | Filesystem formatting |
| `:(){` | Fork bomb |
| `dd if=/dev/zero` | Disk overwrite |
| `dd if=/dev/random` | Disk overwrite |
| `format c:` | Windows disk format |
| `diskpart` | Windows disk partition |

## Whitelist

Specific files can be granted full access regardless of sandbox boundaries:

```python
ALLOWED_FULL_ACCESS_FILES = [
    # Add absolute paths here
]
```

This is useful for files like `HEARTBEAT.md` that the heartbeat system needs to read/write from the project root.

## Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `SANDBOX_ENABLED` | `false` | Enable/disable sandbox |
| `SANDBOX_DIR` | `./workspace` | Sandbox root directory |

When `SANDBOX_ENABLED=true`:
1. `SANDBOX_DIR` is created if it doesn't exist
2. `SESSION_CONFIG["working_directory"]` is set to `SANDBOX_DIR`
3. `on_pre_tool_use` hook is registered

## Limitations

- Pattern-based shell command blocking is not exhaustive; a determined adversary could bypass it
- The sandbox does not restrict network access
- For production use with untrusted inputs, consider OS-level sandboxing (containers, seccomp, etc.) in addition to this application-level guard
