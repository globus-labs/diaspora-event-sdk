"""Namespaces, topics, permissions and access keys through the Client."""

import time

import pytest

import diaspora_event_sdk

Client = diaspora_event_sdk.Client


def _code(error: pytest.ExceptionInfo[diaspora_event_sdk.WebAPIError]) -> str:
    return str(error.value.code)


def test_namespaces(alice: Client, team: str) -> None:
    default = {'name': alice.namespace, 'access': 'owner'}
    alice.create_namespace(team)
    alice.create_namespace(team)  # a second time changes nothing
    assert alice.list_namespaces() == [
        default,
        {'name': team, 'access': 'owner'},
    ]
    alice.delete_namespace(team)
    assert alice.list_namespaces() == [default]
    with pytest.raises(diaspora_event_sdk.WebAPIError) as error:
        alice.delete_namespace(team)
    assert _code(error) == 'NOT_FOUND'


def test_topics(alice: Client, team: str) -> None:
    alice.create_topic('readings')  # a short name, in the default namespace
    alice.create_namespace(team)
    alice.create_topic(f'{team}.readings', num_partitions=2)
    assert alice.list_topics() == [
        {
            'name': f'{alice.namespace}.readings',
            'num_partitions': 1,
            'access': 'owner',
        },
        {'name': f'{team}.readings', 'num_partitions': 2, 'access': 'owner'},
    ]
    alice.create_topic('readings', num_partitions=3)
    assert len(alice.describe_topic('readings')) == 3
    alice.delete_topic('readings')
    assert [t['name'] for t in alice.list_topics()] == [f'{team}.readings']


def test_settings_of_a_topic(alice: Client) -> None:
    alice.create_topic('states', cleanup_policy='compact')
    alice.create_topic('states', retention_ms=3_600_000)
    with pytest.raises(diaspora_event_sdk.WebAPIError) as error:
        alice.produce('states', 'on')  # without a key
    assert _code(error) == 'INVALID_REQUEST'
    alice.reset_topic('states')
    alice.produce('states', 'on')


def test_reset_topic(alice: Client, bob: Client) -> None:
    alice.create_topic('readings', num_partitions=2)
    alice.share_topic('readings', bob.subject_openid, 'read')
    alice.produce('readings', 1)
    alice.reset_topic('readings')
    assert alice.describe_topic('readings') == [
        {'partition': 0, 'earliest': 0, 'latest': 0, 'num_records': 0}
    ]
    assert alice.list_topic_permissions('readings') == []


def test_permissions(alice: Client, bob: Client, team: str) -> None:
    alice.create_topic('readings')
    alice.create_namespace(team)
    alice.create_topic(f'{team}.events')
    alice.share_topic('readings', bob.subject_openid, 'read')
    alice.share_namespace(team, bob.subject_openid, 'write')
    assert alice.list_topic_permissions('readings') == [
        {'user': bob.subject_openid, 'access': 'read'}
    ]
    assert alice.list_namespace_permissions(team) == [
        {'user': bob.subject_openid, 'access': 'write'}
    ]
    assert [t['access'] for t in bob.list_topics()] == ['read', 'write']

    bob.produce(f'{team}.events', 'hello')
    with pytest.raises(diaspora_event_sdk.WebAPIError) as error:
        bob.produce(f'{alice.namespace}.readings', 'hello')
    assert _code(error) == 'PERMISSION_DENIED'

    alice.unshare_topic('readings', bob.subject_openid)
    alice.unshare_namespace(team, bob.subject_openid)
    assert bob.list_topics() == []


def test_access_key(alice: Client) -> None:
    key = alice.create_key()
    assert 880 < key['expires_at'] - time.time() <= 901
    assert key['bootstrap_servers']


def test_delete_user(alice: Client, bob: Client, team: str) -> None:
    alice.create_namespace(team)
    alice.create_topic(f'{team}.readings')
    alice.create_topic('readings')
    alice.share_namespace(alice.namespace, bob.subject_openid, 'read')
    bob.create_topic('mine')
    bob.share_namespace(bob.namespace, alice.subject_openid, 'write')
    alice.delete_user()
    # What others share stays.
    assert {n['name']: n['access'] for n in alice.list_namespaces()} == {
        alice.namespace: 'owner',
        bob.namespace: 'write',
    }
    assert alice.list_namespace_permissions(alice.namespace) == []
    shared = [f'{bob.namespace}.mine']
    assert [t['name'] for t in alice.list_topics()] == shared
