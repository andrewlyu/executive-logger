"""Report generation module for Executive Logger."""

from executive_logger.report.generator import (
    MAX_LOGS_PER_REPORT,
    MAX_RENDERED_PROMPT_SIZE,
    ReportGenerationError,
    generate_report,
)

__all__ = [
    "generate_report",
    "ReportGenerationError",
    "MAX_LOGS_PER_REPORT",
    "MAX_RENDERED_PROMPT_SIZE",
]
