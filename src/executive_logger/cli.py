"""CLI for Executive Logger."""

import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

import click
from dotenv import load_dotenv
from pypdf import PdfReader
from rich.console import Console
from rich.prompt import Confirm, Prompt
from rich.table import Table

from executive_logger.storage import LogType, Repository, backup_database

load_dotenv()

console = Console()


def get_repo() -> Repository:
    """Get the repository instance."""
    return Repository()


def parse_date(date_str: str) -> datetime:
    """Parse a date string in YYYY-MM-DD format."""
    return datetime.strptime(date_str, "%Y-%m-%d")


def format_datetime(dt: datetime) -> str:
    """Format a datetime for display."""
    return dt.strftime("%Y-%m-%d %H:%M")


def extract_pdf_text(pdf_path: str, max_pages: Optional[int] = None) -> tuple[str, dict]:
    """Extract text content from a PDF file.

    Args:
        pdf_path: Path to the PDF file.
        max_pages: Maximum number of pages to extract (None for all).

    Returns:
        Tuple of (extracted text, metadata dict).
    """
    reader = PdfReader(pdf_path)
    metadata = {
        "total_pages": len(reader.pages),
        "file_name": Path(pdf_path).name,
        "file_size_kb": Path(pdf_path).stat().st_size / 1024,
    }

    if reader.metadata:
        if reader.metadata.title:
            metadata["title"] = reader.metadata.title
        if reader.metadata.author:
            metadata["author"] = reader.metadata.author
        if reader.metadata.creation_date:
            metadata["creation_date"] = str(reader.metadata.creation_date)

    pages_to_extract = reader.pages[:max_pages] if max_pages else reader.pages
    text_parts = []

    for i, page in enumerate(pages_to_extract, 1):
        page_text = page.extract_text()
        if page_text:
            text_parts.append(f"--- Page {i} ---\n{page_text}")

    metadata["pages_extracted"] = len(text_parts)
    return "\n\n".join(text_parts), metadata


def select_project_interactive(repo: Repository) -> Optional[int]:
    """Interactive project selection prompt.

    Returns:
        Project ID or None if cancelled.
    """
    projects = repo.list_projects(include_archived=False)

    if not projects:
        console.print("[yellow]No projects found. Create one first.[/yellow]")
        name = Prompt.ask("Enter project name")
        if name:
            project = repo.create_project(name)
            console.print(f"[green]Created project '{name}'[/green]")
            return project.id
        return None

    console.print("\n[bold]Select a project:[/bold]")
    for i, (project, log_count) in enumerate(projects, 1):
        console.print(f"  [{i}] {project.name} ({log_count} logs)")
    console.print("  [n] Create new project")
    console.print("  [q] Cancel")

    choice = Prompt.ask(f"Enter choice [1-{len(projects)}, n, q]")

    if choice.lower() == "q":
        return None
    elif choice.lower() == "n":
        name = Prompt.ask("Enter project name")
        if name:
            project = repo.create_project(name)
            console.print(f"[green]Created project '{name}'[/green]")
            return project.id
        return None
    else:
        try:
            idx = int(choice) - 1
            if 0 <= idx < len(projects):
                return projects[idx][0].id
        except ValueError:
            pass
        console.print("[red]Invalid choice[/red]")
        return None


@click.group()
@click.version_option()
def cli():
    """Executive Logger - Log meeting notes and technical work."""
    pass


# Project commands


@cli.group()
def project():
    """Manage projects."""
    pass


@project.command("list")
@click.option("--all", "include_all", is_flag=True, help="Include archived projects")
def project_list(include_all: bool):
    """List all projects."""
    repo = get_repo()
    projects = repo.list_projects(include_archived=include_all)

    if not projects:
        console.print("[yellow]No projects found.[/yellow]")
        return

    table = Table(title="Projects")
    table.add_column("ID", style="cyan")
    table.add_column("Name", style="green")
    table.add_column("Logs", justify="right")
    table.add_column("Status")

    for project, log_count in projects:
        status = "[green]Active[/green]" if project.is_active else "[dim]Archived[/dim]"
        table.add_row(str(project.id), project.name, str(log_count), status)

    console.print(table)


@project.command("create")
@click.argument("name")
@click.option("--description", "-d", help="Project description")
def project_create(name: str, description: Optional[str]):
    """Create a new project."""
    repo = get_repo()

    existing = repo.get_project_by_name(name)
    if existing:
        console.print(f"[red]Project '{name}' already exists[/red]")
        return

    project = repo.create_project(name, description)
    console.print(f"[green]✓ Created project '{name}' (ID: {project.id})[/green]")


@project.command("archive")
@click.argument("name")
def project_archive(name: str):
    """Archive a project."""
    repo = get_repo()
    project = repo.get_project_by_name(name)

    if not project:
        console.print(f"[red]Project '{name}' not found[/red]")
        return

    if repo.archive_project(project.id):
        console.print(f"[green]✓ Archived project '{name}'[/green]")
    else:
        console.print(f"[red]Failed to archive project '{name}'[/red]")


@project.command("unarchive")
@click.argument("name")
def project_unarchive(name: str):
    """Unarchive a project."""
    repo = get_repo()
    project = repo.get_project_by_name(name)

    if not project:
        console.print(f"[red]Project '{name}' not found[/red]")
        return

    if repo.unarchive_project(project.id):
        console.print(f"[green]✓ Unarchived project '{name}'[/green]")
    else:
        console.print(f"[red]Failed to unarchive project '{name}'[/red]")


# Log commands


@cli.command("log")
@click.argument("log_type", type=click.Choice(["meeting", "technical"]), required=False)
@click.argument("title", required=False)
@click.option("--project", "-p", "project_name", help="Project name")
@click.option("--tags", "-t", help="Comma-separated tags")
@click.option(
    "--file", "-f", "file_path", type=click.Path(exists=True), help="Read content from file"
)
def log_create(
    log_type: Optional[str],
    title: Optional[str],
    project_name: Optional[str],
    tags: Optional[str],
    file_path: Optional[str],
):
    """Create a new log entry."""
    repo = get_repo()

    # Interactive mode if no arguments provided
    if not log_type:
        log_type = Prompt.ask("Log type", choices=["meeting", "technical"])

    if not title:
        title = Prompt.ask("Title")

    # Get project
    if project_name:
        project = repo.get_or_create_project(project_name)
        project_id = project.id
    else:
        project_id = select_project_interactive(repo)
        if not project_id:
            console.print("[red]Cancelled[/red]")
            return

    # Get content
    if file_path:
        with open(file_path, "r") as f:
            content = f.read()
        file_size = Path(file_path).stat().st_size
        file_info = f" (content: {file_size / 1024:.1f}KB from {Path(file_path).name})"
    else:
        content = Prompt.ask("Enter notes")
        file_info = ""

    # Parse tags
    tag_list = [t.strip() for t in tags.split(",")] if tags else None

    # Create log
    log_type_enum = LogType.MEETING if log_type == "meeting" else LogType.TECHNICAL
    log = repo.create_log(project_id, log_type_enum, title, content, tag_list)

    console.print(
        f"[green]✓ Log #{log.id} created at {format_datetime(log.created_at)}{file_info}[/green]"
    )


@cli.command("list")
@click.option("--from", "from_date", help="Start date (YYYY-MM-DD)")
@click.option("--to", "to_date", help="End date (YYYY-MM-DD)")
@click.option("--project", "-p", "project_name", help="Project name")
@click.option("--archived", is_flag=True, help="Show only archived logs")
@click.option("--all", "include_all", is_flag=True, help="Include archived logs")
@click.option("--tags", "-t", help="Filter by comma-separated tags")
def log_list(
    from_date: Optional[str],
    to_date: Optional[str],
    project_name: Optional[str],
    archived: bool,
    include_all: bool,
    tags: Optional[str],
):
    """List log entries."""
    repo = get_repo()

    # Parse dates
    from_dt = parse_date(from_date) if from_date else None
    to_dt = parse_date(to_date) if to_date else None
    if to_dt:
        to_dt = to_dt.replace(hour=23, minute=59, second=59)

    # Get project ID
    project_id = None
    if project_name:
        project = repo.get_project_by_name(project_name)
        if not project:
            console.print(f"[red]Project '{project_name}' not found[/red]")
            return
        project_id = project.id

    # Parse tags
    tag_list = [t.strip() for t in tags.split(",")] if tags else None

    logs = repo.list_logs(
        project_id=project_id,
        from_date=from_dt,
        to_date=to_dt,
        include_archived=include_all,
        archived_only=archived,
        tag_names=tag_list,
    )

    if not logs:
        console.print("[yellow]No logs found.[/yellow]")
        return

    table = Table(title="Logs")
    table.add_column("ID", style="cyan")
    table.add_column("Date/Time")
    table.add_column("Type")
    table.add_column("Title", max_width=40)
    table.add_column("Tags", style="dim")

    for log in logs:
        log_type_style = "blue" if log.log_type == LogType.MEETING else "magenta"
        tags_str = ", ".join(t.name for t in log.tags) if log.tags else ""
        title_display = log.title[:37] + "..." if len(log.title) > 40 else log.title

        if log.is_archived:
            title_display = f"[dim]{title_display}[/dim]"

        table.add_row(
            str(log.id),
            format_datetime(log.created_at),
            f"[{log_type_style}]{log.log_type.value}[/{log_type_style}]",
            title_display,
            tags_str,
        )

    console.print(table)


@cli.command("show")
@click.argument("log_id", type=int)
def log_show(log_id: int):
    """Show details of a log entry."""
    repo = get_repo()
    log = repo.get_log(log_id)

    if not log:
        console.print(f"[red]Log #{log_id} not found[/red]")
        return

    console.print(f"\n[bold cyan]Log #{log.id}[/bold cyan]")
    console.print(f"[bold]Title:[/bold] {log.title}")
    console.print(f"[bold]Type:[/bold] {log.log_type.value}")
    console.print(f"[bold]Created:[/bold] {format_datetime(log.created_at)}")
    console.print(f"[bold]Updated:[/bold] {format_datetime(log.updated_at)}")
    console.print(f"[bold]Archived:[/bold] {log.is_archived}")

    if log.tags:
        tags_str = ", ".join(t.name for t in log.tags)
        console.print(f"[bold]Tags:[/bold] {tags_str}")

    console.print("\n[bold]Content:[/bold]")
    console.print(log.content)


@cli.command("update")
@click.argument("log_id", type=int)
@click.option("--title", help="New title")
@click.option("--content", is_flag=True, help="Update content interactively")
@click.option(
    "--file", "-f", "file_path", type=click.Path(exists=True), help="Read content from file"
)
@click.option("--tags", "-t", help="New comma-separated tags (replaces existing)")
def log_update(
    log_id: int,
    title: Optional[str],
    content: bool,
    file_path: Optional[str],
    tags: Optional[str],
):
    """Update a log entry."""
    repo = get_repo()

    log = repo.get_log(log_id)
    if not log:
        console.print(f"[red]Log #{log_id} not found[/red]")
        return

    new_content = None
    if file_path:
        with open(file_path, "r") as f:
            new_content = f.read()
    elif content:
        console.print(f"[dim]Current content:[/dim]\n{log.content}\n")
        new_content = Prompt.ask("Enter new content")

    tag_list = [t.strip() for t in tags.split(",")] if tags else None

    updated_log = repo.update_log(
        log_id,
        title=title,
        content=new_content,
        tag_names=tag_list,
    )

    if updated_log:
        console.print(f"[green]✓ Log #{log_id} updated[/green]")
    else:
        console.print(f"[red]Failed to update log #{log_id}[/red]")


@cli.command("archive")
@click.argument("log_id", type=int)
def log_archive(log_id: int):
    """Archive a log entry."""
    repo = get_repo()

    if repo.archive_log(log_id):
        console.print(f"[green]✓ Log #{log_id} archived[/green]")
    else:
        console.print(f"[red]Log #{log_id} not found[/red]")


@cli.command("unarchive")
@click.argument("log_id", type=int)
def log_unarchive(log_id: int):
    """Unarchive a log entry."""
    repo = get_repo()

    if repo.unarchive_log(log_id):
        console.print(f"[green]✓ Log #{log_id} unarchived[/green]")
    else:
        console.print(f"[red]Log #{log_id} not found[/red]")


@cli.command("delete")
@click.argument("log_id", type=int)
@click.option("--force", is_flag=True, required=True, help="Confirm permanent deletion")
def log_delete(log_id: int, force: bool):
    """Permanently delete a log entry (requires --force)."""
    repo = get_repo()

    log = repo.get_log(log_id)
    if not log:
        console.print(f"[red]Log #{log_id} not found[/red]")
        return

    if not force:
        console.print("[red]Use --force to confirm permanent deletion[/red]")
        return

    if repo.delete_log(log_id):
        console.print(f"[green]✓ Log #{log_id} permanently deleted[/green]")
    else:
        console.print(f"[red]Failed to delete log #{log_id}[/red]")


# Backup command


@cli.command("backup")
@click.option("--output", "-o", help="Output path for backup file")
@click.option("--quiet", "-q", is_flag=True, help="Only output backup path")
def backup_cmd(output: Optional[str], quiet: bool):
    """Backup the database."""
    try:
        backup_path = backup_database(output)
        if quiet:
            click.echo(backup_path)
        else:
            console.print(f"[green]✓ Database backed up to: {backup_path}[/green]")
    except FileNotFoundError as e:
        if quiet:
            click.echo("", err=True)
        else:
            console.print(f"[red]{e}[/red]")


# PDF commands


@cli.group()
def pdf():
    """PDF analysis commands."""
    pass


@pdf.command("analyze")
@click.argument("pdf_path", type=click.Path(exists=True))
@click.option("--prompt", "-p", help="Custom analysis prompt")
@click.option("--max-pages", type=int, help="Maximum pages to analyze")
@click.option("--output", "-o", type=click.Path(), help="Output file for analysis")
@click.option("--quiet", "-q", is_flag=True, help="Only output the analysis result")
def pdf_analyze(
    pdf_path: str,
    prompt: Optional[str],
    max_pages: Optional[int],
    output: Optional[str],
    quiet: bool,
):
    """Analyze a PDF document using Claude API.

    Extracts text from the PDF and sends it to Claude for analysis.
    """
    import anthropic

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        console.print("[red]Error: ANTHROPIC_API_KEY environment variable not set[/red]")
        return

    if not quiet:
        console.print("[bold]Extracting text from PDF...[/bold]")

    text, metadata = extract_pdf_text(pdf_path, max_pages)

    if not text.strip():
        console.print("[red]Error: No text could be extracted from the PDF[/red]")
        return

    if not quiet:
        console.print(f"  File: {metadata['file_name']}")
        console.print(f"  Size: {metadata['file_size_kb']:.1f}KB")
        console.print(f"  Pages: {metadata['pages_extracted']}/{metadata['total_pages']}")
        if "title" in metadata:
            console.print(f"  Title: {metadata['title']}")
        if "author" in metadata:
            console.print(f"  Author: {metadata['author']}")

    default_prompt = """Analyze this document and provide:
1. A brief summary (2-3 sentences)
2. Key points or main takeaways
3. Any action items or important dates mentioned
4. Notable topics or themes"""

    analysis_prompt = prompt or default_prompt

    full_prompt = f"""{analysis_prompt}

Document metadata:
- File: {metadata['file_name']}
- Pages: {metadata['pages_extracted']}

Document content:
{text}"""

    if not quiet:
        console.print("\n[bold]Analyzing with Claude...[/bold]")

    client = anthropic.Anthropic(api_key=api_key)

    try:
        response = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=4096,
            messages=[{"role": "user", "content": full_prompt}],
        )

        analysis = response.content[0].text

        if output:
            output_path = Path(output)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, "w") as f:
                f.write(f"# PDF Analysis: {metadata['file_name']}\n\n")
                pages = f"{metadata['pages_extracted']}/{metadata['total_pages']}"
                f.write(f"**Pages analyzed:** {pages}\n\n")
                f.write("---\n\n")
                f.write(analysis)
            if not quiet:
                console.print(f"\n[green]✓ Analysis saved to: {output_path}[/green]")
            else:
                click.echo(str(output_path))
        else:
            if quiet:
                click.echo(analysis)
            else:
                console.print("\n[bold cyan]Analysis Result:[/bold cyan]\n")
                console.print(analysis)

    except anthropic.APIError as e:
        console.print(f"[red]API Error: {e}[/red]")


@pdf.command("import")
@click.argument("pdf_path", type=click.Path(exists=True))
@click.option("--project", "-p", "project_name", help="Project name")
@click.option("--title", "-t", help="Log title (defaults to PDF filename)")
@click.option("--tags", help="Comma-separated tags")
@click.option("--max-pages", type=int, help="Maximum pages to import")
@click.option(
    "--type",
    "log_type",
    type=click.Choice(["meeting", "technical"]),
    default="technical",
    help="Log type",
)
def pdf_import(
    pdf_path: str,
    project_name: Optional[str],
    title: Optional[str],
    tags: Optional[str],
    max_pages: Optional[int],
    log_type: str,
):
    """Import a PDF as a log entry.

    Extracts text from the PDF and creates a new log entry with the content.
    """
    repo = get_repo()

    console.print("[bold]Extracting text from PDF...[/bold]")

    text, metadata = extract_pdf_text(pdf_path, max_pages)

    if not text.strip():
        console.print("[red]Error: No text could be extracted from the PDF[/red]")
        return

    console.print(f"  File: {metadata['file_name']}")
    console.print(f"  Size: {metadata['file_size_kb']:.1f}KB")
    console.print(f"  Pages: {metadata['pages_extracted']}/{metadata['total_pages']}")

    # Use PDF title from metadata or filename as default
    if not title:
        title = metadata.get("title") or Path(pdf_path).stem

    # Get project
    if project_name:
        project = repo.get_or_create_project(project_name)
        project_id = project.id
    else:
        project_id = select_project_interactive(repo)
        if not project_id:
            console.print("[red]Cancelled[/red]")
            return

    # Parse tags
    tag_list = [t.strip() for t in tags.split(",")] if tags else None

    # Create log with PDF metadata header
    content_header = f"""[PDF Import]
Source: {metadata['file_name']}
Pages: {metadata['pages_extracted']}/{metadata['total_pages']}
Size: {metadata['file_size_kb']:.1f}KB
"""
    if "author" in metadata:
        content_header += f"Author: {metadata['author']}\n"
    if "creation_date" in metadata:
        content_header += f"Created: {metadata['creation_date']}\n"

    full_content = f"{content_header}\n---\n\n{text}"

    # Create log
    log_type_enum = LogType.MEETING if log_type == "meeting" else LogType.TECHNICAL
    log = repo.create_log(project_id, log_type_enum, title, full_content, tag_list)

    console.print(f"\n[green]✓ Log #{log.id} created from PDF '{metadata['file_name']}'[/green]")
    console.print(f"  Title: {title}")
    console.print(f"  Content: {len(text)} characters from {metadata['pages_extracted']} pages")


@pdf.command("extract")
@click.argument("pdf_path", type=click.Path(exists=True))
@click.option("--output", "-o", type=click.Path(), help="Output file (default: stdout)")
@click.option("--max-pages", type=int, help="Maximum pages to extract")
def pdf_extract(
    pdf_path: str,
    output: Optional[str],
    max_pages: Optional[int],
):
    """Extract raw text from a PDF file.

    Useful for previewing PDF content before analysis or import.
    """
    text, metadata = extract_pdf_text(pdf_path, max_pages)

    if not text.strip():
        console.print("[red]Error: No text could be extracted from the PDF[/red]")
        return

    if output:
        output_path = Path(output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, "w") as f:
            f.write(f"# Extracted from: {metadata['file_name']}\n")
            f.write(f"# Pages: {metadata['pages_extracted']}/{metadata['total_pages']}\n\n")
            f.write(text)
        console.print(f"[green]✓ Text extracted to: {output_path}[/green]")
    else:
        console.print(f"[bold]File:[/bold] {metadata['file_name']}")
        console.print(
            f"[bold]Pages:[/bold] {metadata['pages_extracted']}/{metadata['total_pages']}"
        )
        console.print(f"[bold]Size:[/bold] {metadata['file_size_kb']:.1f}KB\n")
        console.print("[bold]Content:[/bold]\n")
        console.print(text)


# Plugin commands


@cli.group()
def plugins():
    """Manage plugins."""
    pass


@plugins.command("list")
def plugins_list():
    """List available plugins."""
    from executive_logger.plugins import load_plugins

    plugin_list = load_plugins()

    if not plugin_list:
        console.print("[yellow]No plugins found.[/yellow]")
        return

    table = Table(title="Plugins")
    table.add_column("Name", style="cyan")
    table.add_column("Type")
    table.add_column("Description")
    table.add_column("Output")

    for plugin in plugin_list:
        table.add_row(
            plugin["name"],
            plugin.get("type", "section"),
            plugin.get("description", ""),
            plugin.get("output_format", "markdown"),
        )

    console.print(table)


# Report command


@cli.command("report")
@click.option("--from", "from_date", help="Start date (YYYY-MM-DD) - required")
@click.option("--to", "to_date", help="End date (YYYY-MM-DD), defaults to today")
@click.option("--this-week", is_flag=True, help="Generate report for current week")
@click.option("--project", "-p", "project_name", help="Project name")
@click.option("--plugins", "plugin_names", help="Comma-separated plugin names")
@click.option("--all-plugins", is_flag=True, help="Use all available plugins")
@click.option("--yes", "-y", is_flag=True, help="Skip confirmation prompt")
@click.option("--dry-run", is_flag=True, help="Show what would be generated without calling API")
def report_generate(
    from_date: Optional[str],
    to_date: Optional[str],
    this_week: bool,
    project_name: Optional[str],
    plugin_names: Optional[str],
    all_plugins: bool,
    yes: bool,
    dry_run: bool,
):
    """Generate a report using Claude API."""
    from executive_logger.plugins import load_plugins
    from executive_logger.report import generate_report

    repo = get_repo()

    # Determine date range
    if this_week:
        today = datetime.now()
        from_dt = today - timedelta(days=today.weekday())
        from_dt = from_dt.replace(hour=0, minute=0, second=0, microsecond=0)
        to_dt = today.replace(hour=23, minute=59, second=59)
    elif from_date:
        from_dt = parse_date(from_date)
        to_dt = parse_date(to_date) if to_date else datetime.now()
        to_dt = to_dt.replace(hour=23, minute=59, second=59)
    else:
        console.print("[red]Error: --from date is required (or use --this-week)[/red]")
        return

    # Get project
    if project_name:
        project = repo.get_project_by_name(project_name)
        if not project:
            console.print(f"[red]Project '{project_name}' not found[/red]")
            return
        project_id = project.id
    else:
        project_id = select_project_interactive(repo)
        if not project_id:
            console.print("[red]Cancelled[/red]")
            return
        project = repo.get_project(project_id)

    # Get plugins
    available_plugins = load_plugins()
    if all_plugins:
        selected_plugins = available_plugins
    elif plugin_names:
        plugin_name_list = [p.strip() for p in plugin_names.split(",")]
        selected_plugins = [p for p in available_plugins if p["name"] in plugin_name_list]
        if not selected_plugins:
            console.print("[red]No matching plugins found[/red]")
            return
    else:
        console.print("[yellow]No plugins specified. Using executive_summary by default.[/yellow]")
        selected_plugins = [p for p in available_plugins if p["name"] == "executive_summary"]
        if not selected_plugins:
            console.print("[red]Default plugin 'executive_summary' not found[/red]")
            return

    # Get logs
    logs = repo.list_logs(
        project_id=project_id,
        from_date=from_dt,
        to_date=to_dt,
        include_archived=False,
    )

    if not logs:
        console.print("[yellow]No logs found in the specified date range.[/yellow]")
        return

    # Display preview table
    table = Table(title=f"Logs for Report ({from_dt.date()} to {to_dt.date()})")
    table.add_column("ID", style="cyan")
    table.add_column("Date/Time")
    table.add_column("Type")
    table.add_column("Title", max_width=40)

    for log in logs:
        log_type_style = "blue" if log.log_type == LogType.MEETING else "magenta"
        title_display = log.title[:37] + "..." if len(log.title) > 40 else log.title
        table.add_row(
            str(log.id),
            format_datetime(log.created_at),
            f"[{log_type_style}]{log.log_type.value}[/{log_type_style}]",
            title_display,
        )

    console.print(table)

    plugin_names_str = ", ".join(p["name"] for p in selected_plugins)
    console.print(f"\nFound {len(logs)} logs. Plugins: {plugin_names_str}")

    if dry_run:
        console.print("\n[yellow]Dry run - no API call made[/yellow]")
        return

    # Confirm
    if not yes:
        if not Confirm.ask("Proceed with report generation?"):
            console.print("[red]Cancelled[/red]")
            return

    # Generate report
    console.print("\n[bold]Generating report...[/bold]")

    try:
        result = generate_report(
            logs=logs,
            plugins=selected_plugins,
            project_name=project.name,
            from_date=from_dt,
            to_date=to_dt,
        )

        console.print(f"[green]✓ {result['report_path']}[/green]")

        for artifact_path in result.get("artifact_paths", []):
            console.print(f"[green]✓ {artifact_path}[/green]")

    except Exception as e:
        console.print(f"[red]Error generating report: {e}[/red]")


if __name__ == "__main__":
    cli()
