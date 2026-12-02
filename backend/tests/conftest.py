from __future__ import annotations

import os

os.environ.setdefault("DJANGO_DEBUG", "true")

import pytest
from django.test import Client

from apps.accounts.auth import issue_access_token
from apps.accounts.models import User, WorkspaceMembership, create_default_workspace_for_user


@pytest.fixture(autouse=True)
def _media_root(settings, tmp_path):
    from django.core.cache import cache

    cache.clear()
    settings.MEDIA_ROOT = tmp_path / "media"


@pytest.fixture
def api_client() -> Client:
    return Client()


@pytest.fixture
def user_a(db):
    user = User.objects.create_user(email="alice@example.com", password="StrongPassword123!")
    ws = create_default_workspace_for_user(user, name="Alice")
    return user, ws, issue_access_token(user)


@pytest.fixture
def user_b(db):
    user = User.objects.create_user(email="bob@example.com", password="StrongPassword123!")
    ws = create_default_workspace_for_user(user, name="Bob")
    return user, ws, issue_access_token(user)


def _member_of(email: str, workspace, role: str):
    user = User.objects.create_user(email=email, password="StrongPassword123!")
    create_default_workspace_for_user(user, name=f"{email.split('@')[0]} home")
    WorkspaceMembership.objects.create(workspace=workspace, user=user, role=role)
    return user, workspace, issue_access_token(user)


@pytest.fixture
def editor_user(user_a):
    """A user with EDITOR role inside Alice's workspace -> (user, alice_workspace, token)."""
    _, alice_ws, _ = user_a
    return _member_of("editor@example.com", alice_ws, WorkspaceMembership.Role.EDITOR)


@pytest.fixture
def viewer_user(user_a):
    """A user with VIEWER role inside Alice's workspace -> (user, alice_workspace, token)."""
    _, alice_ws, _ = user_a
    return _member_of("viewer@example.com", alice_ws, WorkspaceMembership.Role.VIEWER)


@pytest.fixture
def global_admin(db):
    """A Django superuser / Global Admin with its own vault -> (user, workspace, token)."""
    user = User.objects.create_superuser(email="root@example.com", password="StrongPassword123!")
    ws = create_default_workspace_for_user(user, name="Root")
    return user, ws, issue_access_token(user)
