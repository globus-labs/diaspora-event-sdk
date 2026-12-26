"""The sign-in of the Kafka clients."""

import base64
import datetime as dt
import pathlib
import time
import urllib.parse
from typing import Any

import botocore.auth  # type: ignore[import-untyped]
import botocore.awsrequest  # type: ignore[import-untyped]
import botocore.credentials  # type: ignore[import-untyped]
import globus_sdk
import kafka.codec
import kafka.errors
import pytest
import responses

from diaspora_event_sdk.sdk import client, kafka_client

# With these, a Kafka client starts without a Kafka.
OFFLINE = {'bootstrap_servers': '127.0.0.1:9', 'api_version': (3, 8)}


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
    with pytest.raises(kafka.errors.KafkaConnectionError, match='No answer'):
        provider.token()
    assert (service.calls, pauses) == (3, [1])

    service.key = _key(900)
    provider.token()
    assert provider.key == service.key


@responses.activate
@pytest.mark.parametrize(
    ('status', 'error'),
    [(502, kafka.errors.KafkaConnectionError), (401, client.WebAPIError)],
)
def test_token_provider_with_a_service_that_refuses(
    status: int, error: type[Exception], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(time, 'sleep', lambda _: None)
    worker = client.Client(authorizer=globus_sdk.AccessTokenAuthorizer('token'))
    responses.post(f'{worker.base_url}/key', json=_key(0))
    responses.post(f'{worker.base_url}/key', status=status)
    provider = kafka_client._TokenProvider(worker.create_key)
    with pytest.raises(error, match=str(status)):
        provider.token()


@pytest.mark.filterwarnings('error::pytest.PytestUnraisableExceptionWarning')
def test_failed_start_raises_one_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(client, 'Client', _Service)
    with pytest.raises(globus_sdk.NetworkError):
        kafka_client.KafkaProducer()
    with pytest.raises(TypeError):
        kafka_client.KafkaProducer('topic')  # type: ignore[call-arg]


@responses.activate
@pytest.mark.parametrize(
    'kind', [kafka_client.KafkaProducer, kafka_client.KafkaConsumer]
)
def test_worker_that_only_has_a_token(
    kind: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path
) -> None:
    monkeypatch.setenv('DIASPORA_USER_DIR', str(tmp_path / 'login'))
    worker = client.Client(authorizer=globus_sdk.AccessTokenAuthorizer('token'))
    with_token = responses.matchers.header_matcher(
        {'Authorization': 'Bearer token'}
    )
    url = f'{worker.base_url}/key'
    responses.post(url, json=_key(10), match=[with_token])
    with kind(client=worker, **OFFLINE) as opened:
        opened.config['sasl_oauth_token_provider'].token()
    responses.assert_call_count(url, 2)  # to start, and to renew the key
    assert not (tmp_path / 'login').exists()


def test_batches_hold_128_kb_by_default() -> None:
    service = _Service()
    service.key = _key(900)
    with kafka_client.KafkaProducer(client=service, **OFFLINE) as producer:
        assert producer.config['batch_size'] == 128 * 1024
    with kafka_client.KafkaProducer(
        client=service, batch_size=1000, **OFFLINE
    ) as producer:
        assert producer.config['batch_size'] == 1000


def test_zstd_is_installed() -> None:
    assert kafka.codec.has_zstd()
