# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Build and Development Commands

```bash
# Setup (uses virtual environment)
python3 -m venv venv
source venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env  # Add your ANTHROPIC_API_KEY

# Run tests
pytest tests/ -v

# Run a single test
pytest tests/test_repository.py::TestLogOperations::test_create_log -v

# Linting and formatting
black src/ tests/
ruff check src/ tests/

# CLI usage (after install)
exlog --help
```

## Architecture Overview

This is a Python CLI tool for logging meeting notes and technical work, with Claude API-powered report generation.

### Core Components

**CLI Layer** (`src/executive_logger/cli.py`)
- Click-based CLI entry point registered as `exlog`
- Command groups: `project`, `log`, `plugins`, `report`, `backup`
- Uses Rich library for terminal output and interactive prompts

**Storage Layer** (`src/executive_logger/storage/`)
- SQLAlchemy 2.0 ORM with SQLite backend
- Models: `Project`, `Log`, `Tag`, `Report` with relationships
- `Repository` class provides all database operations with session management
- Default database: `~/.executive-logger/data/logs.db`

**Plugin System** (`src/executive_logger/plugins/`)
- YAML-based plugin configuration files in `plugins/` directory
- Two plugin types: `section` (inline in report) and `artifact` (separate file)
- Jinja2 templating for prompts using `{{logs}}` placeholder
- User plugins in `~/.executive-logger/plugins/` override built-in ones

**Report Generator** (`src/executive_logger/report/`)
- Calls Claude API (claude-sonnet-4-20250514) with rendered plugin prompts
- Outputs to `~/.executive-logger/output/` with artifacts in `output/artifacts/`

### Data Flow

1. Logs are created via CLI with project association and optional tags
2. Reports query logs by date range and project
3. Logs are formatted into text and passed to plugin prompts
4. Claude API generates content for each plugin
5. Section plugins merge into main report; artifact plugins create separate files

### Environment Variables

- `ANTHROPIC_API_KEY` - Required for report generation
- `EXLOG_DB_PATH` - Custom database location
- `EXLOG_PLUGINS_PATH` - Custom user plugins directory
- `EXLOG_OUTPUT_PATH` - Custom report output directory
- `EXLOG_BACKUP_PATH` - Custom backup directory

### Naming Convention

Private members use `m_` prefix (e.g., `m_engine`, `m_db_path`, `m_session_factory`).
