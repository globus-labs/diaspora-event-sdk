"""The sign-in of the Kafka clients."""

import base64
import datetime as dt
import time
import urllib.parse
from typing import Any

import botocore.auth  # type: ignore[import-untyped]
import botocore.awsrequest  # type: ignore[import-untyped]
import botocore.credentials  # type: ignore[import-untyped]
import globus_sdk
import pytest

from diaspora_event_sdk.sdk import client, kafka_client


def _key(seconds: float) -> dict[str, Any]:
    """Returns an access key that lives for this long."""
    return {
        'access_key': 'ASIAEXAMPLE',
        'secret_key': 'secret/+=',  # pragma: allowlist secret
        'session_token': 'session/+=',
        'expires_at': time.time() + seconds,
        'bootstrap_servers': 'b-1:9198,b-2:9198',
    }


def _query(url: str) -> dict[str, str]:
    return dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))


def _read(token: str) -> dict[str, str]:
    """Returns what a token for Amazon MSK holds."""
    padding = '=' * (-len(token) % 4)
    return _query(base64.urlsafe_b64decode(token + padding).decode())


def test_signature_is_that_of_botocore(monkeypatch: pytest.MonkeyPatch) -> None:
    key = _key(900)
    token = _read(kafka_client._TokenProvider(lambda: key).token())

    signed_at = dt.datetime.strptime(token['X-Amz-Date'], '%Y%m%dT%H%M%SZ')
    monkeypatch.setattr(
        botocore.auth, 'get_current_datetime', lambda: signed_at
    )
    request = botocore.awsrequest.AWSRequest(
        'GET',
        'https://kafka.us-east-1.amazonaws.com/',
        params={'Action': 'kafka-cluster:Connect'},
    )
    botocore.auth.SigV4QueryAuth(
        botocore.credentials.Credentials(
            key['access_key'], key['secret_key'], key['session_token']
        ),
        'kafka-cluster',
        'us-east-1',
        expires=900,
    ).add_auth(request)

    assert token.pop('User-Agent') == 'diaspora-event-sdk'
    assert token == _query(request.url)


class _Service:
    """Gives keys, or fails."""

    def __init__(self) -> None:
        self.calls = 0
        self.key: dict[str, Any] | None = None

    def create_key(self) -> dict[str, Any]:
        self.calls += 1
        if self.key is None:
            raise globus_sdk.NetworkError('No answer', Exception())
        return self.key


def test_token_provider_renews_its_key() -> None:
    service = _Service()
    service.key = first = _key(301)
    provider = kafka_client._TokenProvider(service.create_key)
    provider.token()
    assert (provider.key, service.calls) == (first, 1)

    first['expires_at'] -= 2  # less than 5 minutes are left
    service.key = second = _key(900)
    provider.token()
    provider.token()
    assert (provider.key, service.calls) == (second, 2)


def test_token_provider_without_the_service(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pauses: list[float] = []
    monkeypatch.setattr(time, 'sleep', pauses.append)
    service = _Service()
    service.key = key = _key(10)
    provider = kafka_client._TokenProvider(service.create_key)

    service.key = None
    assert _read(provider.token())['X-Amz-Security-Token'] == 'session/+='
    assert (service.calls, pauses) == (2, [])

    key['expires_at'] -= 10
    with pytest.raises(globus_sdk.NetworkError):
        provider.token()
    assert (service.calls, pauses) == (3, [1])

    service.key = _key(900)
    provider.token()
    assert provider.key == service.key


@pytest.mark.filterwarnings('error::pytest.PytestUnraisableExceptionWarning')
def test_failed_start_raises_one_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(client, 'Client', _Service)
    with pytest.raises(globus_sdk.NetworkError):
        kafka_client.KafkaProducer()
    with pytest.raises(TypeError):
        kafka_client.KafkaProducer('topic')  # type: ignore[call-arg]
