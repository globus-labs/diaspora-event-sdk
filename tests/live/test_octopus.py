"""The way that a user goes, through Globus, the web service, AWS and Kafka.

    pytest -m 'live and not slow'

DIASPORA_SDK_CLIENT_ID and DIASPORA_SDK_CLIENT_SECRET sign the tests in, on
production or on the service that DIASPORA_SDK_URL names. With the same two
variables ending in _2, a second user takes part.
"""

import json
import os
import time
import uuid
from collections.abc import Iterator

import kafka.errors
import pytest

import diaspora_event_sdk

Client = diaspora_event_sdk.Client
KafkaConsumer = diaspora_event_sdk.KafkaConsumer
KafkaProducer = diaspora_event_sdk.KafkaProducer

pytestmark = pytest.mark.live


@pytest.fixture
def client() -> Client:
    """The user that the environment signs in."""
    return Client()


@pytest.fixture
def name(client: Client) -> Iterator[str]:
    """A name for this test alone, whose topics and namespace it deletes.

    It holds the end of the user's ID, since a test service may give access to
    such names only.
    """
    name = f'live-{client.namespace[3:]}-{uuid.uuid4().hex[:8]}'
    yield name
    for topic in client.list_topics():
        if name in topic['name']:
            client.delete_topic(topic['name'])
    if name in [n['name'] for n in client.list_namespaces()]:
        client.delete_namespace(name)


def _consumer(topic: str, group: str) -> KafkaConsumer:
    """Returns a consumer that gives up if no record comes for 30 seconds."""
    return KafkaConsumer(
        topic,
        group_id=group,
        auto_offset_reset='earliest',
        consumer_timeout_ms=30_000,
    )


def test_a_group_goes_on_over_kafka_and_http(client: Client, name: str) -> None:
    topic = group = f'{client.namespace}.{name}'
    client.create_topic(topic, num_partitions=2)
    with KafkaProducer() as producer:
        for i in range(4):
            producer.send(topic, {'i': i}, partition=i % 2)
    with _consumer(topic, group) as consumer:
        read = [json.loads(next(consumer).value)['i'] for _ in range(4)]
    assert sorted(read) == [0, 1, 2, 3]

    offsets = client.committed(group, topic)
    assert offsets == {0: 2, 1: 2}
    client.produce(topic, {'i': 4}, partition=1)
    records, offsets[1] = client.read(topic, 1, offsets[1])
    assert [r.value for r in records] == [{'i': 4}]
    client.commit(group, topic, offsets)

    client.produce(topic, {'i': 5}, partition=1)
    with _consumer(topic, group) as consumer:
        assert json.loads(next(consumer).value) == {'i': 5}


def test_reset_topic_twice(client: Client, name: str) -> None:
    client.create_topic(name)
    client.produce(name, 'old')
    client.reset_topic(name)
    client.reset_topic(name)
    assert client.produce(name, 'new') == {'partition': 0, 'offset': 0}
    records, _ = client.read(name, 0)
    assert [r.value for r in records] == ['new']


def test_new_partition_takes_records_at_once(client: Client, name: str) -> None:
    client.create_topic(name)
    client.produce(name, 1)
    client.create_topic(name, num_partitions=3)
    place = client.produce(name, 2, partition=2)
    assert place == {'partition': 2, 'offset': 0}


def test_compacted_topic(client: Client, name: str) -> None:
    client.create_topic(name)
    client.create_topic(name, retention_ms=3_600_000, cleanup_policy='compact')
    client.produce(name, 'on', key='lab-3')
    client.produce(name, 'off', key='lab-3')
    first = client.read(name, 0)[0][0]
    records, _ = client.read(name, 0, timestamp_ms=first.timestamp + 1)
    assert [r.value for r in records] == ['off']


def test_namespace(client: Client, name: str) -> None:
    client.create_namespace(name)
    topic = f'{name}.readings'
    client.create_topic(topic)
    with KafkaProducer() as producer:
        producer.send(topic, 1)
    with _consumer(topic, f'{name}.workers') as consumer:
        assert next(consumer).value == b'1'
    assert client.committed(f'{name}.workers', topic) == {0: 1}


def test_kafka_refuses_a_topic_of_somebody_else(
    client: Client, name: str
) -> None:
    client.create_topic(name)
    with KafkaProducer() as producer:
        producer.send(f'{client.namespace}.{name}', 1).get(30)
        # Kafka does not say whether this topic exists.
        with pytest.raises(kafka.errors.TopicAuthorizationFailedError):
            producer.send(f'ns-000000000000.{name}', 1).get(30)


@pytest.mark.skipif(
    not os.environ.get('DIASPORA_SDK_CLIENT_SECRET_2'),
    reason='needs a second user',
)
def test_shared_topic(
    client: Client, name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    shared = f'{client.namespace}.{name}-1'
    hidden = f'{client.namespace}.{name}-2'
    client.create_topic(shared)
    client.create_topic(hidden)

    # From here on, a new Client or Kafka client is that of the second user.
    for variable in ('DIASPORA_SDK_CLIENT_ID', 'DIASPORA_SDK_CLIENT_SECRET'):
        monkeypatch.setenv(variable, os.environ[f'{variable}_2'])
    bob = Client()
    client.share_topic(shared, bob.subject_openid, 'write')
    bob.produce(shared, 1)
    with KafkaProducer() as producer:
        producer.send(shared, 2).get(30)
    with _consumer(shared, f'{bob.namespace}.{name}') as consumer:
        assert [next(consumer).value for _ in range(2)] == [b'1', b'2']

    client.share_topic(shared, bob.subject_openid, 'read')
    assert len(bob.read(shared, 0)[0]) == 2
    for topic, code in {
        shared: 'PERMISSION_DENIED',
        hidden: 'NOT_FOUND',
    }.items():
        with pytest.raises(diaspora_event_sdk.WebAPIError) as error:
            bob.produce(topic, 3)
        assert error.value.code == code
        with (
            KafkaProducer() as producer,
            pytest.raises(kafka.errors.TopicAuthorizationFailedError),
        ):
            producer.send(topic, 3).get(30)

    client.unshare_topic(shared, bob.subject_openid)
    with pytest.raises(diaspora_event_sdk.WebAPIError) as error:
        bob.read(shared, 0)
    assert error.value.code == 'NOT_FOUND'


@pytest.mark.slow
def test_clients_go_on_with_a_new_key(client: Client, name: str) -> None:
    """Writes and reads for 20 minutes. An access key ends after 15."""
    topic = group = f'{client.namespace}.{name}'
    client.create_topic(topic)
    until = time.monotonic() + 20 * 60
    with KafkaProducer() as producer, _consumer(topic, group) as consumer:
        providers = [
            c.config['sasl_oauth_token_provider'] for c in (producer, consumer)
        ]
        first = [p.key for p in providers]
        while time.monotonic() < until:
            offset = producer.send(topic, 1).get(60).offset
            assert next(consumer).offset == offset
            time.sleep(1)
        assert all(p.key != f for p, f in zip(providers, first))
