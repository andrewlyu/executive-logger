"""Report generator using Claude API."""

import os
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import anthropic
from rich.console import Console

from executive_logger.plugins import MAX_PLUGINS_PER_REPORT, render_plugin_prompt
from executive_logger.storage.models import Log

console = Console()


# Security: API cost controls
MAX_LOGS_PER_REPORT = 500  # Maximum logs that can be included in a single report
MAX_RENDERED_PROMPT_SIZE = 200_000  # 200KB max rendered prompt (including logs)
MIN_API_CALL_INTERVAL = 0.5  # Minimum seconds between API calls (rate limiting)


def get_output_path() -> Path:
    """Get the output path for reports."""
    output_path = os.environ.get("EXLOG_OUTPUT_PATH", "~/.executive-logger/output")
    return Path(output_path).expanduser()


def format_logs_for_prompt(logs: list[Log]) -> str:
    """Format logs into a text representation for prompts.

    Args:
        logs: List of Log objects.

    Returns:
        Formatted string representation of logs.
    """
    formatted_parts = []

    for log in logs:
        tags_str = ", ".join(t.name for t in log.tags) if log.tags else "None"
        formatted_part = f"""
---
Log #{log.id}
Date: {log.created_at.strftime("%Y-%m-%d %H:%M")}
Type: {log.log_type.value}
Title: {log.title}
Tags: {tags_str}

{log.content}
---
"""
        formatted_parts.append(formatted_part)

    return "\n".join(formatted_parts)


class ReportGenerationError(Exception):
    """Raised when report generation fails due to limits or validation."""

    pass


# Track last API call time for rate limiting
_last_api_call_time: float = 0.0


def call_claude_api(prompt: str, system_prompt: str = "") -> str:
    """Call Claude API with the given prompt.

    Args:
        prompt: The user prompt.
        system_prompt: Optional system prompt.

    Returns:
        Claude's response text.

    Raises:
        ReportGenerationError: If prompt exceeds size limits.
        ValueError: If API key is not set.
    """
    global _last_api_call_time

    # Security: Validate prompt size
    if len(prompt) > MAX_RENDERED_PROMPT_SIZE:
        raise ReportGenerationError(
            f"Rendered prompt exceeds maximum size "
            f"({len(prompt)} > {MAX_RENDERED_PROMPT_SIZE} characters). "
            "Try reducing the date range or number of logs."
        )

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise ValueError(
            "ANTHROPIC_API_KEY environment variable not set. "
            "Please set it in your .env file or environment."
        )

    # Security: Rate limiting between API calls
    elapsed = time.time() - _last_api_call_time
    if elapsed < MIN_API_CALL_INTERVAL:
        time.sleep(MIN_API_CALL_INTERVAL - elapsed)

    client = anthropic.Anthropic(api_key=api_key)

    messages = [{"role": "user", "content": prompt}]

    with console.status("[bold blue]Generating with Claude...[/bold blue]"):
        response = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=4096,
            system=system_prompt if system_prompt else "You are a helpful assistant.",
            messages=messages,
        )

    _last_api_call_time = time.time()

    return response.content[0].text


def generate_report(
    logs: list[Log],
    plugins: list[dict[str, Any]],
    project_name: str,
    from_date: datetime,
    to_date: datetime,
) -> dict[str, Any]:
    """Generate a report using Claude API.

    Args:
        logs: List of Log objects to include in the report.
        plugins: List of plugin configurations to apply.
        project_name: Name of the project.
        from_date: Start date of the report period.
        to_date: End date of the report period.

    Returns:
        Dictionary with report_path and artifact_paths.

    Raises:
        ReportGenerationError: If limits are exceeded.
    """
    # Security: Validate limits before processing
    if len(logs) > MAX_LOGS_PER_REPORT:
        raise ReportGenerationError(
            f"Too many logs ({len(logs)} > {MAX_LOGS_PER_REPORT}). " "Try reducing the date range."
        )

    if len(plugins) > MAX_PLUGINS_PER_REPORT:
        raise ReportGenerationError(
            f"Too many plugins ({len(plugins)} > {MAX_PLUGINS_PER_REPORT}). "
            "Reduce the number of plugins."
        )

    output_dir = get_output_path()
    output_dir.mkdir(parents=True, exist_ok=True)

    artifacts_dir = output_dir / "artifacts"
    artifacts_dir.mkdir(parents=True, exist_ok=True)

    # Format logs for prompts
    logs_text = format_logs_for_prompt(logs)

    # Generate report filename
    date_range = f"{from_date.strftime('%Y-%m-%d')}_{to_date.strftime('%Y-%m-%d')}"
    report_filename = f"report_{project_name}_{date_range}.md"
    report_path = output_dir / report_filename

    # Separate plugins by type
    section_plugins = [p for p in plugins if p.get("type", "section") == "section"]
    artifact_plugins = [p for p in plugins if p.get("type") == "artifact"]

    # Build main report
    report_parts = []
    report_parts.append(f"# {project_name} Report")
    report_parts.append(
        f"\n**Period:** {from_date.strftime('%Y-%m-%d')} to {to_date.strftime('%Y-%m-%d')}"
    )
    report_parts.append(f"\n**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    report_parts.append(f"\n**Logs included:** {len(logs)}")
    report_parts.append("\n---\n")

    # Generate section content
    for plugin in section_plugins:
        console.print(f"  Generating {plugin['name']}...")
        prompt = render_plugin_prompt(plugin, logs_text)
        content = call_claude_api(prompt)

        report_parts.append(f"\n## {plugin.get('description', plugin['name'])}\n")
        report_parts.append(content)
        report_parts.append("\n")

    # Write main report
    report_content = "\n".join(report_parts)
    report_path.write_text(report_content)

    # Generate artifacts
    artifact_paths = []
    for plugin in artifact_plugins:
        console.print(f"  Generating artifact: {plugin['name']}...")
        prompt = render_plugin_prompt(plugin, logs_text)
        content = call_claude_api(prompt)

        artifact_filename = f"{plugin['name']}_{to_date.strftime('%Y-%m-%d')}.md"
        artifact_path = artifacts_dir / artifact_filename

        # Add header to artifact
        artifact_content = f"# {plugin.get('description', plugin['name'])}\n"
        artifact_content += f"\n**Project:** {project_name}"
        artifact_content += (
            f"\n**Period:** {from_date.strftime('%Y-%m-%d')} to {to_date.strftime('%Y-%m-%d')}"
        )
        artifact_content += f"\n**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M')}"
        artifact_content += "\n\n---\n\n"
        artifact_content += content

        artifact_path.write_text(artifact_content)
        artifact_paths.append(str(artifact_path))

    return {
        "report_path": str(report_path),
        "artifact_paths": artifact_paths,
        "logs_count": len(logs),
        "plugins_used": [p["name"] for p in plugins],
    }
