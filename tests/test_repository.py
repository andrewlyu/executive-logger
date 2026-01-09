"""Tests for the repository module."""

import tempfile
from datetime import datetime
from pathlib import Path

import pytest

from executive_logger.storage import LogType, Repository


@pytest.fixture
def repo():
    """Create a repository with a temporary database."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name

    repository = Repository(db_path=db_path)
    yield repository

    Path(db_path).unlink(missing_ok=True)


class TestProjectOperations:
    def test_create_project(self, repo):
        project = repo.create_project("Test Project", "A test project")
        assert project.id is not None
        assert project.name == "Test Project"
        assert project.description == "A test project"
        assert project.is_active is True

    def test_get_project_by_name(self, repo):
        repo.create_project("MyProject")
        project = repo.get_project_by_name("MyProject")
        assert project is not None
        assert project.name == "MyProject"

    def test_get_or_create_project_existing(self, repo):
        created = repo.create_project("Existing")
        retrieved = repo.get_or_create_project("Existing")
        assert created.id == retrieved.id

    def test_get_or_create_project_new(self, repo):
        project = repo.get_or_create_project("NewProject")
        assert project.name == "NewProject"

    def test_archive_project(self, repo):
        project = repo.create_project("ToArchive")
        assert repo.archive_project(project.id) is True
        archived = repo.get_project(project.id)
        assert archived.is_active is False

    def test_list_projects_excludes_archived(self, repo):
        repo.create_project("Active")
        archived = repo.create_project("Archived")
        repo.archive_project(archived.id)

        projects = repo.list_projects(include_archived=False)
        names = [p[0].name for p in projects]
        assert "Active" in names
        assert "Archived" not in names


class TestLogOperations:
    def test_create_log(self, repo):
        project = repo.create_project("TestProject")
        log = repo.create_log(
            project_id=project.id,
            log_type=LogType.MEETING,
            title="Test Meeting",
            content="Meeting notes here",
            tag_names=["tag1", "tag2"],
        )
        assert log.id is not None
        assert log.title == "Test Meeting"
        assert log.log_type == LogType.MEETING
        assert len(log.tags) == 2

    def test_list_logs_by_date_range(self, repo):
        project = repo.create_project("TestProject")
        repo.create_log(project.id, LogType.TECHNICAL, "Log 1", "Content 1")
        repo.create_log(project.id, LogType.TECHNICAL, "Log 2", "Content 2")

        logs = repo.list_logs(project_id=project.id)
        assert len(logs) == 2

    def test_update_log(self, repo):
        project = repo.create_project("TestProject")
        log = repo.create_log(project.id, LogType.MEETING, "Original", "Original content")

        updated = repo.update_log(log.id, title="Updated Title")
        assert updated.title == "Updated Title"

    def test_archive_log(self, repo):
        project = repo.create_project("TestProject")
        log = repo.create_log(project.id, LogType.MEETING, "ToArchive", "Content")

        assert repo.archive_log(log.id) is True

        logs = repo.list_logs(project_id=project.id, include_archived=False)
        assert len(logs) == 0

        logs = repo.list_logs(project_id=project.id, archived_only=True)
        assert len(logs) == 1

    def test_delete_log(self, repo):
        project = repo.create_project("TestProject")
        log = repo.create_log(project.id, LogType.MEETING, "ToDelete", "Content")

        assert repo.delete_log(log.id) is True
        assert repo.get_log(log.id) is None
