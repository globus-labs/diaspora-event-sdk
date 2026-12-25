"""What the Client sends to the web service and to Globus."""

import io
import pathlib
import time

import globus_sdk
import globus_sdk.token_storage
import pytest
import requests
import responses

import diaspora_event_sdk

TOPICS = (
    'https://diaspora-web-service.qpp943wkvr7b2.us-east-1'
    '.cs.amazonlightsail.com/api/v4/topics'
)
GLOBUS = 'https://auth.globus.org/v2/oauth2'
SERVICE_ID = '2b9d2f5c-fa32-45b5-875b-b24cd343b917'
SCOPES = {
    'auth.globus.org': 'openid profile email',
    SERVICE_ID: f'https://auth.globus.org/scopes/{SERVICE_ID}/action_all',
}
USER = '1f0c3a52-8d1b-4c7e-9a44-456789abcdef'


@pytest.fixture
def storage(
    monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path
) -> globus_sdk.token_storage.SQLiteTokenStorage:
    """The login of a person, as SDK 0.4.7 and later store it."""
    monkeypatch.setenv('DIASPORA_USER_DIR', str(tmp_path))
    for name in ('URL', 'CLIENT_ID', 'CLIENT_SECRET'):
        monkeypatch.delenv(f'DIASPORA_SDK_{name}', raising=False)
    found = globus_sdk.token_storage.SQLiteTokenStorage(
        tmp_path / 'storage.db', namespace='user/production'
    )
    found.store_token_data_by_resource_server(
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
    return found


def _with(token: str) -> object:
    """Matches a request that has this token."""
    return responses.matchers.header_matcher(
        {'Authorization': f'Bearer {token}'}
    )


@pytest.fixture
def person(
    storage: globus_sdk.token_storage.SQLiteTokenStorage,
) -> diaspora_event_sdk.Client:
    """A person who has signed in before."""
    return diaspora_event_sdk.Client()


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
    assert person.list_topics() == []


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


def test_nan_is_refused(person: diaspora_event_sdk.Client) -> None:
    with pytest.raises(ValueError, match='JSON'):
        person.produce('ns-456789abcdef.readings', {'t': float('nan')})


@responses.activate
def test_login_that_globus_no_longer_accepts(
    person: diaspora_event_sdk.Client, monkeypatch: pytest.MonkeyPatch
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
