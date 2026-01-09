# Executive Logger - Project Plan

## Overview
A Python CLI tool for logging meeting notes and technical work, with Claude API-powered report generation and a plugin system for business techniques.

---

## Architecture

```
executive-logger/
├── src/
│   └── executive_logger/
│       ├── __init__.py
│       ├── cli.py              # Click-based CLI entry point
│       ├── storage/
│       │   ├── __init__.py
│       │   ├── models.py       # SQLAlchemy models (Log, Tag, Report)
│       │   └── repository.py   # CRUD operations
│       ├── report/
│       │   ├── __init__.py
│       │   ├── generator.py    # Claude API integration
│       │   └── renderer.py     # Output formatting (MD/HTML)
│       └── plugins/
│           ├── __init__.py
│           ├── loader.py       # Plugin discovery & loading
│           └── base.py         # Plugin base class
├── plugins/                    # User plugin folder (prompt templates)
│   ├── risk_matrix.yaml
│   ├── stakeholder_map.yaml
│   └── executive_summary.yaml
├── data/                       # SQLite DB location
├── output/                     # Generated reports & artifacts
├── pyproject.toml
└── .env.example
```

---

## Core Components

### 1. Storage (SQLite + SQLAlchemy)
**Models:**
- `Project`: id, name, description, is_active (bool), created_at
- `Log`: id, created_at (datetime), updated_at (datetime), log_type (meeting|technical), title, content, tags[], project_id (FK), is_archived (bool, default=False)
- `Tag`: id, name
- `Report`: id, generated_at, time_range_start, time_range_end, content, plugins_used[], project_id (FK)

**CRUD Operations:**
- **Create**: Add new log with auto-generated timestamp
- **Read**: Retrieve logs by ID, date range, tags, project (excludes archived by default)
- **Update**: Modify existing log (title, content, tags); auto-update `updated_at`
- **Archive**: Mark log as archived (excluded from reports, recoverable)
- **Unarchive**: Restore archived log
- **Delete**: Permanently remove log (requires `--force`, dangerous)

**Project Management:**
- Projects are auto-created when first referenced, or explicitly via `project create`
- Only active projects shown in selection prompts
- Archive projects to hide from selection (data preserved)

**Database Backup API:**
- `backup()` function in repository - copies SQLite file with timestamp
- Returns backup path for external script integration
- CLI command exposes this for manual/scripted backups

### 2. Claude API Integration
- Use `anthropic` Python SDK
- Pass log entries + plugin prompts to Claude for report generation
- Stream responses for better UX

### 3. Plugin System (Prompt/Template Based)
Each plugin is a YAML file with:
```yaml
name: risk_matrix
description: "Generates a risk assessment matrix"
type: artifact  # or 'section'
prompt: |
  Based on the following work logs, generate a risk matrix with:
  - Risk description
  - Likelihood (Low/Medium/High)
  - Impact (Low/Medium/High)
  - Mitigation strategy

  Format as a markdown table.

  Logs:
  {{logs}}
output_format: markdown  # or 'html', 'json'
```

**Plugin types:**
- `section`: Adds a section to the main report
- `artifact`: Generates a standalone file

### 4. CLI Commands
```bash
# Project management
exlog project list                    # List all active projects
exlog project list --all              # Include archived projects
exlog project create "Project Name"   # Create new project
exlog project archive <project_name>  # Archive a project

# Create logs (auto-records date/time)
exlog log meeting "Sprint Planning" --project myproject --tags planning,q1
exlog log technical "Fixed auth bug" --project myproject --tags bugfix
exlog log meeting "Sprint Planning" --file ./notes/sprint-planning.md  # From markdown file
exlog log technical "Architecture Review" -f ./docs/arch-notes.md --tags architecture
exlog log  # Interactive mode - prompts for project selection

# Read/List logs
exlog list --from 2024-01-01 --to 2024-01-31 --project myproject
exlog show <log_id>  # Show single log details

# Update logs
exlog update <log_id> --title "New Title"
exlog update <log_id> --content  # Opens editor or interactive prompt
exlog update <log_id> --file ./updated-notes.md  # Replace content from file
exlog update <log_id> --tags newtag1,newtag2

# Archive/Unarchive logs (safe - excluded from reports)
exlog archive <log_id>         # Archive a log
exlog unarchive <log_id>       # Restore archived log
exlog list --archived          # Show only archived logs

# Delete logs (dangerous - permanent)
exlog delete <log_id> --force  # Requires --force flag

# Report generation (requires --from for context window)
exlog report --from 2024-01-01 --to 2024-01-31 --project myproject --plugins risk_matrix
exlog report --from 2024-01-15 --this-week --all-plugins  # Prompts for project selection
exlog report  # Interactive mode - prompts for all options

# Plugin management
exlog plugins list
exlog plugins add <template>

# Database backup (for external scripts)
exlog backup                        # Backup to default location with timestamp
exlog backup --output ./backup.db   # Backup to specific path
exlog backup --quiet                # Only output backup path (for scripts)
```

**Backup API for External Scripts:**
```python
# Can be imported in external backup scripts
from executive_logger.storage import backup_database

# Returns path to backup file
backup_path = backup_database()  # -> ~/.executive-logger/backups/logs_2024-01-15_143022.db
backup_path = backup_database(output_path="./my-backup.db")
```

### 5. Interactive Project Selection
When `--project` is not specified, CLI shows active projects:
```
Select a project:
  [1] myproject (15 logs)
  [2] backend-api (8 logs)
  [3] mobile-app (3 logs)
  [n] Create new project

Enter choice [1-3, n]: _
```

### 6. Report Generation Workflow (Interactive)
**Before generating any report, the CLI will:**
1. Query logs within the specified time window (`--from` required)
2. Display a table of all logs that will be included:
   ```
   ┌────┬─────────────────────┬──────────┬─────────────────────────┐
   │ ID │ Date/Time           │ Type     │ Title                   │
   ├────┼─────────────────────┼──────────┼─────────────────────────┤
   │ 12 │ 2024-01-15 09:30    │ meeting  │ Sprint Planning         │
   │ 13 │ 2024-01-15 14:00    │ technical│ Fixed auth bug          │
   │ 14 │ 2024-01-16 10:00    │ meeting  │ Stakeholder Review      │
   └────┴─────────────────────┴──────────┴─────────────────────────┘
   Found 3 logs. Plugins: risk_matrix, executive_summary
   ```
3. Prompt user: `Proceed with report generation? [y/N]`
4. Only proceed after explicit user approval
5. Option `--yes` to skip confirmation (for automation)

---

## Implementation Steps

### Phase 1: Core Infrastructure
1. [ ] Initialize Python project with `pyproject.toml` (dependencies: click, sqlalchemy, anthropic, pyyaml, jinja2, python-dotenv, rich)
2. [ ] Create SQLAlchemy models (Project, Log, Tag, Report) with datetime fields
3. [ ] Implement repository with full CRUD operations
4. [ ] Implement basic CLI structure with Click

### Phase 2: Project Management
5. [ ] Implement `project list` command (show active projects with log counts)
6. [ ] Implement `project create` command
7. [ ] Implement `project archive` command
8. [ ] Implement interactive project selection prompt

### Phase 3: Logging CRUD
9. [ ] Implement `log` command - create with auto timestamp + project selection
10. [ ] Add `--file/-f` option to read content from markdown/text files
11. [ ] Implement `list` command with date range, project, and archived filters
12. [ ] Implement `show` command - view single log details
13. [ ] Implement `update` command - modify title/content/tags (supports --file)
14. [ ] Implement `archive` and `unarchive` commands
15. [ ] Implement `delete` command (requires --force)
16. [ ] Add interactive mode for guided logging
17. [ ] Implement `backup` command and `backup_database()` API function

### Phase 4: Plugin System
18. [ ] Create plugin loader (YAML parsing, validation)
19. [ ] Implement Jinja2 template rendering for prompts
20. [ ] Create built-in plugins: `executive_summary`, `risk_matrix`, `action_items`

### Phase 5: Report Generation
21. [ ] Integrate Claude API with streaming
22. [ ] Implement log preview table (Rich tables)
23. [ ] Implement user confirmation workflow before generation
24. [ ] Implement report generator (combines logs + plugins)
25. [ ] Implement artifact generator (per-plugin outputs)
26. [ ] Add Markdown output renderer

### Phase 6: Polish
27. [ ] Add `--dry-run` mode to preview prompts without API call
28. [ ] Add `--yes` flag to skip confirmation
29. [ ] Error handling and input validation

---

## Dependencies
```
click>=8.0
sqlalchemy>=2.0
anthropic>=0.30
pyyaml>=6.0
jinja2>=3.0
python-dotenv>=1.0
rich>=13.0  # For nice CLI output
```

---

## Environment Variables
```
ANTHROPIC_API_KEY=sk-ant-...
EXLOG_DB_PATH=~/.executive-logger/data/logs.db
EXLOG_PLUGINS_PATH=~/.executive-logger/plugins
EXLOG_OUTPUT_PATH=~/.executive-logger/output
```

---

## Example Workflow

```bash
# Daily use - Create logs (datetime auto-recorded)
$ exlog log meeting "Standup" --tags daily
> Enter notes: Discussed blockers, John taking PTO next week
✓ Log #12 created at 2024-01-15 09:30

$ exlog log technical "Deployed v2.1" --tags release,deployment
✓ Log #13 created at 2024-01-15 14:00

# Large meeting notes from markdown file
$ exlog log meeting "Architecture Review" --file ./notes/arch-review.md --tags architecture
✓ Log #14 created at 2024-01-16 10:00 (content: 2.4KB from arch-review.md)

# View and manage logs
$ exlog list --from 2024-01-15
$ exlog show 12
$ exlog update 12 --tags daily,standup
$ exlog delete 14 --force

# Generate report (interactive confirmation)
$ exlog report --from 2024-01-15 --to 2024-01-21 --plugins executive_summary,risk_matrix

┌────┬─────────────────────┬──────────┬─────────────────────────┐
│ ID │ Date/Time           │ Type     │ Title                   │
├────┼─────────────────────┼──────────┼─────────────────────────┤
│ 12 │ 2024-01-15 09:30    │ meeting  │ Standup                 │
│ 13 │ 2024-01-15 14:00    │ technical│ Deployed v2.1           │
└────┴─────────────────────┴──────────┴─────────────────────────┘
Found 2 logs. Plugins: executive_summary, risk_matrix

Proceed with report generation? [y/N]: y

Generating report...
✓ output/report_2024-01-15_2024-01-21.md
✓ output/artifacts/risk_matrix_2024-01-21.md
```

---

## Key Files to Create
1. `src/executive_logger/cli.py` - CLI entry point
2. `src/executive_logger/storage/models.py` - Data models
3. `src/executive_logger/storage/repository.py` - Data access
4. `src/executive_logger/plugins/loader.py` - Plugin system
5. `src/executive_logger/report/generator.py` - Claude integration
6. `plugins/executive_summary.yaml` - Built-in plugin
7. `plugins/risk_matrix.yaml` - Built-in plugin
8. `plugins/action_items.yaml` - Built-in plugin

---

## Quick Start

### Fresh Machine Setup
```bash
git clone <repository-url>
cd executive-logger
./setup.sh
```

The setup script will:
- Create a Python virtual environment (`venv/`)
- Install all dependencies
- Create `.env` from `.env.example`
- Create default directories in `~/.executive-logger/`

### After Setup
```bash
# Activate the virtual environment
source venv/bin/activate

# Add your API key to .env
echo "ANTHROPIC_API_KEY=sk-ant-..." >> .env

# Verify installation
exlog --help
```

### Basic Usage
```bash
# Create a project
exlog project create "my-project"

# Log a meeting
exlog log meeting "Sprint Planning" --project my-project --tags sprint,planning

# Log from a markdown file
exlog log meeting "Architecture Review" --project my-project --file ./notes/arch.md

# List logs
exlog list --from 2024-01-01 --project my-project

# Generate report (requires ANTHROPIC_API_KEY)
exlog report --this-week --project my-project --plugins executive_summary,risk_matrix

# Backup database
exlog backup
```

### Running Tests
```bash
source venv/bin/activate
pytest tests/ -v
```
