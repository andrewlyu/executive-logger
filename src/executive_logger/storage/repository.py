"""Repository for database operations."""

import os
import shutil
import stat
from datetime import datetime
from pathlib import Path
from typing import Optional

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from executive_logger.storage.models import Base, Log, LogType, Project, Report, Tag


# Security: Restrictive file permissions for database and backups
_SECURE_FILE_MODE = stat.S_IRUSR | stat.S_IWUSR  # 0o600 - owner read/write only


def get_default_db_path() -> Path:
    """Get the default database path."""
    db_path = os.environ.get("EXLOG_DB_PATH", "~/.executive-logger/data/logs.db")
    return Path(db_path).expanduser()


def get_default_backup_path() -> Path:
    """Get the default backup path."""
    backup_path = os.environ.get("EXLOG_BACKUP_PATH", "~/.executive-logger/backups")
    return Path(backup_path).expanduser()


def backup_database(output_path: Optional[str] = None) -> str:
    """Backup the database to a file.

    Args:
        output_path: Optional custom output path. If not provided, uses default backup location.

    Returns:
        Path to the backup file.
    """
    db_path = get_default_db_path()

    if not db_path.exists():
        raise FileNotFoundError(f"Database not found at {db_path}")

    if output_path:
        backup_file = Path(output_path).expanduser()
    else:
        backup_dir = get_default_backup_path()
        backup_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        backup_file = backup_dir / f"logs_{timestamp}.db"

    backup_file.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(db_path, backup_file)

    # Security: Set restrictive permissions on backup file
    os.chmod(backup_file, _SECURE_FILE_MODE)

    return str(backup_file)


class Repository:
    """Repository for database operations."""

    def __init__(self, db_path: Optional[str] = None):
        """Initialize the repository.

        Args:
            db_path: Optional custom database path.
        """
        if db_path:
            self.m_db_path = Path(db_path).expanduser()
        else:
            self.m_db_path = get_default_db_path()

        self.m_db_path.parent.mkdir(parents=True, exist_ok=True)

        # Track if this is a new database
        is_new_db = not self.m_db_path.exists()

        self.m_engine = create_engine(f"sqlite:///{self.m_db_path}", echo=False)
        Base.metadata.create_all(self.m_engine)

        # Security: Set restrictive permissions on new database files
        if is_new_db and self.m_db_path.exists():
            os.chmod(self.m_db_path, _SECURE_FILE_MODE)

        self.m_session_factory = sessionmaker(bind=self.m_engine)

    def get_session(self) -> Session:
        """Get a new database session."""
        return self.m_session_factory()

    # Project operations

    def create_project(self, name: str, description: Optional[str] = None) -> Project:
        """Create a new project."""
        with self.get_session() as session:
            project = Project(name=name, description=description)
            session.add(project)
            session.commit()
            session.refresh(project)
            return project

    def get_project(self, project_id: int) -> Optional[Project]:
        """Get a project by ID."""
        with self.get_session() as session:
            return session.get(Project, project_id)

    def get_project_by_name(self, name: str) -> Optional[Project]:
        """Get a project by name."""
        with self.get_session() as session:
            stmt = select(Project).where(Project.name == name)
            return session.scalar(stmt)

    def get_or_create_project(self, name: str) -> Project:
        """Get an existing project by name or create a new one."""
        project = self.get_project_by_name(name)
        if project:
            return project
        return self.create_project(name)

    def list_projects(self, include_archived: bool = False) -> list[tuple[Project, int]]:
        """List all projects with log counts.

        Args:
            include_archived: If True, include archived projects.

        Returns:
            List of tuples (project, log_count).
        """
        with self.get_session() as session:
            stmt = select(Project, func.count(Log.id)).outerjoin(
                Log, (Log.project_id == Project.id) & (Log.is_archived == False)
            )

            if not include_archived:
                stmt = stmt.where(Project.is_active == True)

            stmt = stmt.group_by(Project.id).order_by(Project.name)
            results = session.execute(stmt).all()
            return [(row[0], row[1]) for row in results]

    def archive_project(self, project_id: int) -> bool:
        """Archive a project."""
        with self.get_session() as session:
            project = session.get(Project, project_id)
            if project:
                project.is_active = False
                session.commit()
                return True
            return False

    def unarchive_project(self, project_id: int) -> bool:
        """Unarchive a project."""
        with self.get_session() as session:
            project = session.get(Project, project_id)
            if project:
                project.is_active = True
                session.commit()
                return True
            return False

    # Tag operations

    def get_or_create_tag(self, name: str) -> Tag:
        """Get an existing tag by name or create a new one."""
        with self.get_session() as session:
            stmt = select(Tag).where(Tag.name == name)
            tag = session.scalar(stmt)
            if tag:
                return tag

            tag = Tag(name=name)
            session.add(tag)
            session.commit()
            session.refresh(tag)
            return tag

    def get_or_create_tags(self, names: list[str]) -> list[Tag]:
        """Get or create multiple tags by name."""
        return [self.get_or_create_tag(name) for name in names]

    # Log operations

    def create_log(
        self,
        project_id: int,
        log_type: LogType,
        title: str,
        content: str,
        tag_names: Optional[list[str]] = None,
    ) -> Log:
        """Create a new log entry."""
        with self.get_session() as session:
            log = Log(
                project_id=project_id,
                log_type=log_type,
                title=title,
                content=content,
            )

            if tag_names:
                for tag_name in tag_names:
                    stmt = select(Tag).where(Tag.name == tag_name)
                    tag = session.scalar(stmt)
                    if not tag:
                        tag = Tag(name=tag_name)
                        session.add(tag)
                    log.tags.append(tag)

            session.add(log)
            session.commit()
            session.refresh(log)
            return log

    def get_log(self, log_id: int) -> Optional[Log]:
        """Get a log by ID."""
        with self.get_session() as session:
            return session.get(Log, log_id)

    def list_logs(
        self,
        project_id: Optional[int] = None,
        from_date: Optional[datetime] = None,
        to_date: Optional[datetime] = None,
        include_archived: bool = False,
        archived_only: bool = False,
        tag_names: Optional[list[str]] = None,
    ) -> list[Log]:
        """List logs with optional filters.

        Args:
            project_id: Filter by project ID.
            from_date: Filter logs created on or after this date.
            to_date: Filter logs created on or before this date.
            include_archived: If True, include archived logs.
            archived_only: If True, only return archived logs.
            tag_names: Filter by tag names.

        Returns:
            List of logs matching the filters.
        """
        with self.get_session() as session:
            stmt = select(Log)

            if project_id:
                stmt = stmt.where(Log.project_id == project_id)

            if from_date:
                stmt = stmt.where(Log.created_at >= from_date)

            if to_date:
                stmt = stmt.where(Log.created_at <= to_date)

            if archived_only:
                stmt = stmt.where(Log.is_archived == True)
            elif not include_archived:
                stmt = stmt.where(Log.is_archived == False)

            if tag_names:
                stmt = stmt.join(Log.tags).where(Tag.name.in_(tag_names))

            stmt = stmt.order_by(Log.created_at.desc())
            return list(session.scalars(stmt).unique().all())

    def update_log(
        self,
        log_id: int,
        title: Optional[str] = None,
        content: Optional[str] = None,
        tag_names: Optional[list[str]] = None,
    ) -> Optional[Log]:
        """Update a log entry."""
        with self.get_session() as session:
            log = session.get(Log, log_id)
            if not log:
                return None

            if title is not None:
                log.title = title

            if content is not None:
                log.content = content

            if tag_names is not None:
                log.tags.clear()
                for tag_name in tag_names:
                    stmt = select(Tag).where(Tag.name == tag_name)
                    tag = session.scalar(stmt)
                    if not tag:
                        tag = Tag(name=tag_name)
                        session.add(tag)
                    log.tags.append(tag)

            session.commit()
            session.refresh(log)
            return log

    def archive_log(self, log_id: int) -> bool:
        """Archive a log entry."""
        with self.get_session() as session:
            log = session.get(Log, log_id)
            if log:
                log.is_archived = True
                session.commit()
                return True
            return False

    def unarchive_log(self, log_id: int) -> bool:
        """Unarchive a log entry."""
        with self.get_session() as session:
            log = session.get(Log, log_id)
            if log:
                log.is_archived = False
                session.commit()
                return True
            return False

    def delete_log(self, log_id: int) -> bool:
        """Permanently delete a log entry."""
        with self.get_session() as session:
            log = session.get(Log, log_id)
            if log:
                session.delete(log)
                session.commit()
                return True
            return False

    # Report operations

    def create_report(
        self,
        project_id: int,
        time_range_start: datetime,
        time_range_end: datetime,
        content: str,
        output_path: Optional[str] = None,
    ) -> Report:
        """Create a new report."""
        with self.get_session() as session:
            report = Report(
                project_id=project_id,
                time_range_start=time_range_start,
                time_range_end=time_range_end,
                content=content,
                output_path=output_path,
            )
            session.add(report)
            session.commit()
            session.refresh(report)
            return report

    def list_reports(self, project_id: Optional[int] = None) -> list[Report]:
        """List all reports, optionally filtered by project."""
        with self.get_session() as session:
            stmt = select(Report)

            if project_id:
                stmt = stmt.where(Report.project_id == project_id)

            stmt = stmt.order_by(Report.generated_at.desc())
            return list(session.scalars(stmt).all())
