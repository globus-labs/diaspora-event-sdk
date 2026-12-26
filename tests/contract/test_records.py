"""Records and offsets, over HTTP and with the Kafka clients of the SDK."""

import time
from typing import Any

import pytest

import diaspora_event_sdk
from diaspora_event_sdk import KafkaConsumer, KafkaProducer

Client = diaspora_event_sdk.Client

# The Kafka of the tests has no sign-in. The live tests check that part.
PLAIN = {'security_protocol': 'PLAINTEXT'}


def test_record_over_http(alice: Client) -> None:
    alice.create_topic('readings', num_partitions=2)
    now = int(time.time() * 1000)
    place = alice.produce(
        'readings',
        {'t': 21.5},
        key='lab-3',
        headers=[('unit', b'C')],
        partition=1,
        timestamp_ms=now,
    )
    assert place == {'partition': 1, 'offset': 0}
    records, next_offset = alice.read('readings', 1)
    assert next_offset == 1
    record = records[0]
    assert (record.topic, record.partition, record.offset) == (
        f'{alice.namespace}.readings',
        1,
        0,
    )
    assert (record.key, record.value) == ('lab-3', {'t': 21.5})
    assert (record.headers, record.timestamp) == ([('unit', b'C')], now)
    # What HTTP does not carry.
    assert (record.leader_epoch, record.timestamp_type) == (-1, None)


@pytest.mark.parametrize(
    ('value', 'value_format', 'read'),
    [
        ({'t': 1}, 'json', {'t': 1}),
        ({'t': 1}, 'string', '{"t": 1}'),
        ({'t': 1}, 'binary', b'{"t": 1}'),
        ('text', 'json', 'text'),
        ('text', 'string', '"text"'),
        (None, 'json', None),
        (b'\xff', 'json', b'\xff'),
        (b'hello', 'json', 'hello'),
    ],
)
def test_formats_of_a_value(
    alice: Client, value: Any, value_format: Any, read: Any
) -> None:
    alice.create_topic('readings')
    alice.produce('readings', value)
    records, _ = alice.read('readings', 0, value_format=value_format)
    assert [r.value for r in records] == [read]


def test_batch_and_offsets(alice: Client) -> None:
    alice.create_topic('readings')
    places = alice.produce_batch(
        'readings', [{'value': i, 'key': b'\xff'} for i in range(3)]
    )
    assert [p['offset'] for p in places] == [0, 1, 2]
    assert alice.committed('workers', 'readings') == {}
    alice.commit('workers', 'readings', {0: 2})
    assert alice.committed('workers', 'readings') == {0: 2}
    records, _ = alice.read('readings', 0, 2)
    assert [(r.key, r.value) for r in records] == [(b'\xff', 2)]
    assert alice.read('readings', 0, 'latest') == ([], 3)


def test_read_from_a_time(alice: Client) -> None:
    alice.create_topic('readings')
    now = int(time.time() * 1000)
    for i in range(3):
        alice.produce('readings', i, timestamp_ms=now + i)
    records, next_offset = alice.read('readings', 0, timestamp_ms=now + 1)
    assert ([r.value for r in records], next_offset) == ([1, 2], 3)
    assert alice.read('readings', 0, timestamp_ms=now + 3) == ([], 3)
    # An offset counts more, so a loop can repeat the time.
    assert alice.read('readings', 0, 3, timestamp_ms=now) == ([], 3)


def test_first_program_of_the_documentation() -> None:
    client = Client()  # signs in with the client secret, as KafkaProducer does
    topic = f'{client.namespace}.readings'
    group = f'{client.namespace}.workers'
    client.create_topic(topic, num_partitions=2)
    with KafkaProducer(**PLAIN) as producer:
        producer.send(topic, {'t': 21.5}, key=b'lab-3')
    with KafkaConsumer(
        topic, group_id=group, auto_offset_reset='earliest', **PLAIN
    ) as consumer:
        assert next(consumer).value == b'{"t": 21.5}'
    # HTTP goes on where the Kafka client stopped.
    assert 1 in client.committed(group, topic).values()


def test_value_serializer_of_the_program(alice: Client) -> None:
    client = Client()
    client.create_topic('readings')
    with KafkaProducer(value_serializer=str.encode, **PLAIN) as producer:
        producer.send(f'{client.namespace}.readings', 'raw').get(30)
    records, _ = client.read('readings', 0, value_format='string')
    assert records[0].value == 'raw'
