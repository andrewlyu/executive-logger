"""Plugin loader for Executive Logger."""

import os
from pathlib import Path
from typing import Any

import yaml
from jinja2 import Template


# Security: Plugin limits to prevent abuse
MAX_PROMPT_SIZE = 50_000  # 50KB max prompt size
MAX_PLUGIN_FILE_SIZE = 100_000  # 100KB max plugin file size
MAX_PLUGINS_PER_REPORT = 10  # Maximum plugins that can be used in a single report


def get_builtin_plugins_path() -> Path:
    """Get the path to built-in plugins."""
    return Path(__file__).parent.parent.parent.parent / "plugins"


def get_user_plugins_path() -> Path:
    """Get the path to user plugins."""
    plugins_path = os.environ.get("EXLOG_PLUGINS_PATH", "~/.executive-logger/plugins")
    return Path(plugins_path).expanduser()


class PluginValidationError(Exception):
    """Raised when plugin validation fails."""

    pass


def load_plugin_file(plugin_path: Path) -> dict[str, Any]:
    """Load a single plugin from a YAML file.

    Args:
        plugin_path: Path to the plugin YAML file.

    Returns:
        Plugin configuration dictionary.

    Raises:
        PluginValidationError: If plugin file is too large or invalid.
    """
    # Security: Check file size before loading
    file_size = plugin_path.stat().st_size
    if file_size > MAX_PLUGIN_FILE_SIZE:
        raise PluginValidationError(
            f"Plugin file '{plugin_path.name}' exceeds maximum size "
            f"({file_size} > {MAX_PLUGIN_FILE_SIZE} bytes)"
        )

    with open(plugin_path, "r") as f:
        plugin = yaml.safe_load(f)

    if not isinstance(plugin, dict):
        raise PluginValidationError(f"Plugin file '{plugin_path.name}' must contain a YAML mapping")

    if "name" not in plugin:
        plugin["name"] = plugin_path.stem

    plugin["_path"] = str(plugin_path)

    # Validate plugin before returning
    errors = validate_plugin(plugin)
    if errors:
        raise PluginValidationError(f"Plugin '{plugin['name']}': {'; '.join(errors)}")

    return plugin


def load_plugins() -> list[dict[str, Any]]:
    """Load all available plugins from built-in and user plugin directories.

    Returns:
        List of plugin configuration dictionaries.
    """
    plugins = []
    seen_names = set()

    # Load built-in plugins
    builtin_path = get_builtin_plugins_path()
    if builtin_path.exists():
        for plugin_file in builtin_path.glob("*.yaml"):
            try:
                plugin = load_plugin_file(plugin_file)
                if plugin["name"] not in seen_names:
                    plugins.append(plugin)
                    seen_names.add(plugin["name"])
            except Exception as e:
                print(f"Warning: Failed to load plugin {plugin_file}: {e}")

    # Load user plugins (override built-in plugins with same name)
    user_path = get_user_plugins_path()
    if user_path.exists():
        for plugin_file in user_path.glob("*.yaml"):
            try:
                plugin = load_plugin_file(plugin_file)
                if plugin["name"] in seen_names:
                    # Replace built-in plugin with user plugin
                    plugins = [p for p in plugins if p["name"] != plugin["name"]]
                plugins.append(plugin)
                seen_names.add(plugin["name"])
            except Exception as e:
                print(f"Warning: Failed to load plugin {plugin_file}: {e}")

    return plugins


def render_plugin_prompt(plugin: dict[str, Any], logs_text: str) -> str:
    """Render a plugin's prompt with log data.

    Args:
        plugin: Plugin configuration dictionary.
        logs_text: Formatted log entries text.

    Returns:
        Rendered prompt string.
    """
    prompt_template = plugin.get("prompt", "")

    template = Template(prompt_template)
    rendered = template.render(logs=logs_text)

    return rendered


def validate_plugin(plugin: dict[str, Any]) -> list[str]:
    """Validate a plugin configuration.

    Args:
        plugin: Plugin configuration dictionary.

    Returns:
        List of validation error messages (empty if valid).
    """
    errors = []

    if "name" not in plugin:
        errors.append("Plugin must have a 'name' field")

    # Validate name format (alphanumeric, underscore, hyphen only)
    name = plugin.get("name", "")
    if name and not all(c.isalnum() or c in "_-" for c in name):
        errors.append(
            "Plugin name must contain only alphanumeric characters, underscores, and hyphens"
        )

    if "prompt" not in plugin:
        errors.append("Plugin must have a 'prompt' field")
    else:
        # Security: Check prompt size
        prompt = plugin.get("prompt", "")
        if len(prompt) > MAX_PROMPT_SIZE:
            errors.append(
                f"Plugin prompt exceeds maximum size ({len(prompt)} > {MAX_PROMPT_SIZE} characters)"
            )

    valid_types = ["section", "artifact"]
    plugin_type = plugin.get("type", "section")
    if plugin_type not in valid_types:
        errors.append(f"Invalid plugin type '{plugin_type}'. Must be one of: {valid_types}")

    valid_formats = ["markdown", "html", "json"]
    output_format = plugin.get("output_format", "markdown")
    if output_format not in valid_formats:
        errors.append(f"Invalid output format '{output_format}'. Must be one of: {valid_formats}")

    return errors
