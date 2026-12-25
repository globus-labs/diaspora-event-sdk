"""Gives the contract tests users of a running service.

The service is the one of diaspora-service's own contract tests. Start it
there first, in Python 3.14, with a Kafka of two brokers:

    python -m tests.contract.service 8000 127.0.0.1:19092,127.0.0.1:19093

It also stands in for Globus: the token of a user is their Globus ID.
"""

import os
import uuid
from typing import Any

import globus_sdk
import pytest

import diaspora_event_sdk

SERVICE = os.environ.get('TEST_SERVICE', 'http://127.0.0.1:8000')


@pytest.fixture(autouse=True)
def service(monkeypatch: pytest.MonkeyPatch, tmp_path: Any) -> None:
    """Points the SDK at the test service, and signs a new program in."""
    monkeypatch.setenv('DIASPORA_SDK_URL', SERVICE)
    monkeypatch.setenv('GLOBUS_SDK_SERVICE_URL_AUTH', f'{SERVICE}/globus')
    monkeypatch.setenv('DIASPORA_SDK_CLIENT_ID', str(uuid.uuid4()))
    monkeypatch.setenv('DIASPORA_SDK_CLIENT_SECRET', 'secret')
    monkeypatch.setenv('DIASPORA_USER_DIR', str(tmp_path))


def _client() -> diaspora_event_sdk.Client:
    token = globus_sdk.AccessTokenAuthorizer(str(uuid.uuid4()))
    return diaspora_event_sdk.Client(authorizer=token)


@pytest.fixture
def alice() -> diaspora_event_sdk.Client:
    """A user."""
    return _client()


@pytest.fixture
def bob() -> diaspora_event_sdk.Client:
    """Another user."""
    return _client()


@pytest.fixture
def team() -> str:
    """A name for a new namespace."""
    return f'team-{uuid.uuid4().hex[:8]}'
