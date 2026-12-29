"""SuperAI plugin package for wsl-path-env-chk."""

from .wsl_path_env_chk import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_python_env,
    compare_py_envs,
    detect_stdlib_shadows,
    handle_tool_call,
    main,
    suggest_clean_pythonpath,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_python_env",
    "compare_py_envs",
    "detect_stdlib_shadows",
    "handle_tool_call",
    "main",
    "suggest_clean_pythonpath",
]
