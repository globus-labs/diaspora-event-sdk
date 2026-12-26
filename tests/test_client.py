"""What the Client sends to the web service and to Globus."""

import concurrent.futures
import io
import pathlib
import pickle
import time

import globus_sdk
import globus_sdk.token_storage
import pytest
import requests
import responses

import diaspora_event_sdk

TOPICS = 'https://diaspora-web-service.qpp943wkvr7b2.us-east-1.cs.amazonlightsail.com/api/v4/topics'
GLOBUS = 'https://auth.globus.org/v2/oauth2'
SERVICE_ID = '2b9d2f5c-fa32-45b5-875b-b24cd343b917'
SCOPES = {
    'auth.globus.org': 'openid profile email',
    SERVICE_ID: f'https://auth.globus.org/scopes/{SERVICE_ID}/action_all',
}
USER = '1f0c3a52-8d1b-4c7e-9a44-456789abcdef'


@pytest.fixture
def person(
    monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path
) -> diaspora_event_sdk.Client:
    """A person whose login is stored, as by SDK 0.4.7 and later."""
    monkeypatch.setenv('HOME', str(tmp_path))
    for name in ('USER_DIR', 'SDK_URL', 'SDK_CLIENT_SECRET'):
        monkeypatch.delenv(f'DIASPORA_{name}', raising=False)
    folder = tmp_path / '.diaspora'
    folder.mkdir()
    storage = globus_sdk.token_storage.SQLiteTokenStorage(
        folder / 'storage.db', namespace='user/production'
    )
    storage.store_token_data_by_resource_server(
        {
            server: globus_sdk.token_storage.TokenStorageData(
                resource_server=server,
                identity_id=USER,
                scope=scope,
                access_token=f'token for {server}',
                refresh_token='refresh',
                expires_at_seconds=int(time.time()) + 3600,
                token_type='Bearer',
            )
            for server, scope in SCOPES.items()
        }
    )
    return diaspora_event_sdk.Client()


def _with(token: str) -> object:
    """Matches a request that has this token."""
    return responses.matchers.header_matcher(
        {'Authorization': f'Bearer {token}'}
    )


@responses.activate
def test_stored_login_is_found(person: diaspora_event_sdk.Client) -> None:
    responses.get(
        TOPICS, json={'topics': []}, match=[_with(f'token for {SERVICE_ID}')]
    )
    assert person.list_topics() == []
    responses.get(
        f'{GLOBUS}/userinfo',
        json={'sub': USER},
        match=[_with('token for auth.globus.org')],
    )
    assert person.namespace == 'ns-456789abcdef'


@responses.activate
def test_expired_token_is_renewed(person: diaspora_event_sdk.Client) -> None:
    responses.get(TOPICS, status=401, match=[_with(f'token for {SERVICE_ID}')])
    responses.post(
        f'{GLOBUS}/token',
        json={
            'access_token': 'new token',
            'refresh_token': 'refresh',
            'expires_in': 172800,
            'resource_server': SERVICE_ID,
            'scope': SCOPES[SERVICE_ID],
            'token_type': 'Bearer',
            'other_tokens': [],
        },
    )
    responses.get(TOPICS, json={'topics': []}, match=[_with('new token')])
    # A Kafka client also calls from a thread of its own.
    with concurrent.futures.ThreadPoolExecutor() as pool:
        assert pool.submit(person.list_topics).result() == []


@pytest.mark.usefixtures('person')
def test_threads_store_tokens_at_the_same_time() -> None:
    storage = diaspora_event_sdk.get_globus_app().token_storage
    store = storage.store_token_data_by_resource_server
    tokens = storage.get_token_data_by_resource_server()
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        list(pool.map(store, [tokens] * 100))  # raises the first error


@responses.activate
def test_failed_request_is_not_repeated(
    person: diaspora_event_sdk.Client,
) -> None:
    topic = 'ns-456789abcdef.readings'
    records = f'{TOPICS}/{topic}/records'
    responses.post(records, status=502)
    with pytest.raises(diaspora_event_sdk.WebAPIError) as error:
        person.produce(topic, 1)
    assert (error.value.http_status, error.value.code) == (502, None)
    responses.replace(responses.POST, records, body=requests.ConnectionError())
    with pytest.raises(globus_sdk.NetworkError):
        person.produce(topic, 1)
    responses.assert_call_count(records, 2)


@responses.activate
def test_create_topic_sends_what_is_set(
    person: diaspora_event_sdk.Client,
) -> None:
    topic = 'ns-456789abcdef.readings'
    body = responses.matchers.json_params_matcher({'num_partitions': 2})
    responses.put(f'{TOPICS}/{topic}', match=[body])
    person.create_topic(topic, num_partitions=2)


@responses.activate
def test_read_sends_its_arguments(person: diaspora_event_sdk.Client) -> None:
    topic = 'ns-456789abcdef.readings'
    query = {'offset': 'latest', 'timeout_ms': 5000, 'value_format': 'binary'}
    responses.get(
        f'{TOPICS}/{topic}/partitions/0/records',
        json={'records': [], 'next_offset': 7},
        match=[responses.matchers.query_param_matcher(query)],
    )
    assert person.read(topic, 0, 'latest', 5000, 'binary') == ([], 7)


@responses.activate
def test_error_can_be_pickled(person: diaspora_event_sdk.Client) -> None:
    body = {'code': 'NOT_FOUND', 'message': 'There is no such topic.'}
    responses.get(TOPICS, status=404, json=body)
    with pytest.raises(diaspora_event_sdk.WebAPIError) as raised:
        person.list_topics()
    pickled = pickle.dumps(raised.value)
    assert f'token for {SERVICE_ID}'.encode() not in pickled
    error = pickle.loads(pickled)
    assert (error.http_status, error.code) == (404, 'NOT_FOUND')
    assert error.message == 'There is no such topic.'
    assert str(error) == str(raised.value)


def test_address_may_end_in_a_slash(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv('DIASPORA_SDK_URL', 'http://127.0.0.1:8000/')
    client = diaspora_event_sdk.Client(
        authorizer=globus_sdk.AccessTokenAuthorizer('token')
    )
    assert client.base_url.startswith('http://127.0.0.1:8000/api/v4')


def test_nan_is_refused(person: diaspora_event_sdk.Client) -> None:
    with pytest.raises(ValueError, match='JSON'):
        person.produce('ns-456789abcdef.readings', {'t': float('nan')})


@responses.activate
def test_login_that_globus_no_longer_accepts(
    person: diaspora_event_sdk.Client,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    responses.get(TOPICS, status=401)
    responses.post(
        f'{GLOBUS}/token', status=400, json={'error': 'invalid_grant'}
    )
    with pytest.raises(globus_sdk.AuthAPIError):
        person.list_topics()
    responses.post(f'{GLOBUS}/token/revoke', json={'active': False})
    person.logout()
    monkeypatch.setattr('sys.stdin', io.StringIO())  # nobody enters a code
    with pytest.raises(EOFError):
        diaspora_event_sdk.Client()  # starts a new sign-in at once
    # The link that it prints asks for Octopus.
    assert f'{SERVICE_ID}%2Faction_all' in capsys.readouterr().out
