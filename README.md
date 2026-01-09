# Executive Logger

A Python CLI tool for logging meeting notes and daily technical work, with Claude API-powered report generation and a plugin system for business techniques.

## Features

- **Log Management** - Record meeting notes and technical work with timestamps, tags, and project organization
- **File Input** - Import large meeting notes from Markdown files
- **Project Organization** - Organize logs by project with archive support
- **Claude-Powered Reports** - Generate stakeholder-friendly reports using Claude API
- **Plugin System** - Extensible YAML-based plugins for business techniques (risk matrix, action items, etc.)
- **Database Backup** - Built-in backup API for external automation scripts

## Installation

### Quick Setup

```bash
git clone https://github.com/yourusername/executive-logger.git
cd executive-logger
./setup.sh
```

### Manual Setup

```bash
python3 -m venv venv
source venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
```

### Configuration

Edit `.env` and add your Anthropic API key:

```
ANTHROPIC_API_KEY=sk-ant-...
```

## Usage

### Project Management

```bash
# List projects
exlog project list

# Create a project
exlog project create "my-project"

# Archive a project
exlog project archive "old-project"
```

### Logging

```bash
# Log a meeting (interactive)
exlog log meeting "Sprint Planning" --project my-project --tags sprint,q1

# Log technical work
exlog log technical "Fixed auth bug" --project my-project --tags bugfix

# Log from a Markdown file
exlog log meeting "Architecture Review" --project my-project --file ./notes/review.md

# Interactive mode (prompts for all fields)
exlog log
```

### Viewing Logs

```bash
# List all logs
exlog list

# Filter by date range
exlog list --from 2024-01-01 --to 2024-01-31

# Filter by project
exlog list --project my-project

# Show archived logs
exlog list --archived

# View a specific log
exlog show 12
```

### Managing Logs

```bash
# Update a log
exlog update 12 --title "New Title"
exlog update 12 --tags newtag1,newtag2
exlog update 12 --file ./updated-notes.md

# Archive a log (safe - excluded from reports)
exlog archive 12

# Restore archived log
exlog unarchive 12

# Permanently delete (requires --force)
exlog delete 12 --force
```

### Report Generation

```bash
# Generate report for a date range
exlog report --from 2024-01-01 --to 2024-01-31 --project my-project --plugins executive_summary

# Generate report for current week
exlog report --this-week --project my-project --all-plugins

# Preview without calling API
exlog report --this-week --project my-project --dry-run

# Skip confirmation prompt
exlog report --this-week --project my-project --plugins risk_matrix --yes
```

### Database Backup

```bash
# Backup to default location
exlog backup

# Backup to specific path
exlog backup --output ./my-backup.db

# Script-friendly (outputs only the path)
exlog backup --quiet
```

Python API for external scripts:

```python
from executive_logger.storage import backup_database

backup_path = backup_database()
# Or: backup_path = backup_database(output_path="./my-backup.db")
```

## Plugins

Plugins are YAML files that define prompts for Claude API. Built-in plugins:

| Plugin | Type | Description |
|--------|------|-------------|
| `executive_summary` | section | High-level stakeholder summary |
| `risk_matrix` | artifact | Risk assessment table |
| `action_items` | artifact | Extracted action items |

### List Available Plugins

```bash
exlog plugins list
```

### Custom Plugins

Create a YAML file in `~/.executive-logger/plugins/`:

```yaml
name: my_plugin
description: "My custom analysis"
type: artifact  # or 'section'
output_format: markdown

prompt: |
  Based on the following work logs, generate...

  {{logs}}
```

- `section` - Added to the main report
- `artifact` - Generated as a standalone file

## Data Storage

Default locations:

| Data | Path |
|------|------|
| Database | `~/.executive-logger/data/logs.db` |
| Plugins | `~/.executive-logger/plugins/` |
| Reports | `~/.executive-logger/output/` |
| Backups | `~/.executive-logger/backups/` |

Override with environment variables:

```
EXLOG_DB_PATH=~/custom/path/logs.db
EXLOG_PLUGINS_PATH=~/custom/plugins
EXLOG_OUTPUT_PATH=~/custom/output
EXLOG_BACKUP_PATH=~/custom/backups
```

## Development

### Running Tests

```bash
source venv/bin/activate
pytest tests/ -v
```

### Code Formatting

```bash
black src/ tests/
ruff check src/ tests/
```

## Security

### Data Protection

- **Database files** are created with restrictive permissions (0600 - owner read/write only)
- **Backup files** inherit the same restrictive permissions
- **API keys** are loaded from environment variables, never stored in code

### Built-in Limits

To prevent accidental API cost overruns and abuse:

| Limit | Default | Description |
|-------|---------|-------------|
| Max logs per report | 500 | Maximum logs included in a single report |
| Max plugins per report | 10 | Maximum plugins used in a single report |
| Max prompt size | 200KB | Maximum rendered prompt size sent to API |
| Max plugin file size | 100KB | Maximum size of a plugin YAML file |
| API rate limit | 0.5s | Minimum interval between API calls |

### Plugin Security

- Plugins are validated before use (schema, size limits, name format)
- User plugins in `~/.executive-logger/plugins/` override built-in plugins
- Plugin names must be alphanumeric with underscores/hyphens only
- `yaml.safe_load()` is used to prevent code execution from YAML

### Recommendations

- Keep your `.env` file secure and never commit it to version control
- Regularly backup your database using `exlog backup`
- On shared systems, verify database file permissions with `ls -la ~/.executive-logger/data/`

## License

MIT
