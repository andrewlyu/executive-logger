"""Plugins module for Executive Logger."""

from executive_logger.plugins.loader import (
    MAX_PLUGIN_FILE_SIZE,
    MAX_PLUGINS_PER_REPORT,
    MAX_PROMPT_SIZE,
    PluginValidationError,
    load_plugins,
    render_plugin_prompt,
)

__all__ = [
    "load_plugins",
    "render_plugin_prompt",
    "PluginValidationError",
    "MAX_PROMPT_SIZE",
    "MAX_PLUGIN_FILE_SIZE",
    "MAX_PLUGINS_PER_REPORT",
]
