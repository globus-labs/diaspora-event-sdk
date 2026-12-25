# Diaspora Event SDK

[![PyPI](https://img.shields.io/pypi/v/diaspora-event-sdk)](https://pypi.org/project/diaspora-event-sdk/)
[![Tests](https://github.com/globus-labs/diaspora-event-sdk/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/globus-labs/diaspora-event-sdk/actions/workflows/tests.yml)

Octopus carries records, such as the readings of an instrument, between programs. One program writes them to a topic in the cloud, and others read them from anywhere. Octopus is part of the [Diaspora project](https://diaspora-project.github.io/), and stores the records in Apache Kafka. This package is the Python SDK of Octopus.

## Install

```bash
pip install -U "diaspora-event-sdk>=0.6"
```

You need Python 3.10 or later. Releases before 0.6 no longer work. The [changelog](https://github.com/globus-labs/diaspora-event-sdk/blob/main/CHANGELOG.md) says what to change in your program.

## First program

This program creates a topic, writes a record and reads it:

```python
import json

from diaspora_event_sdk import Client, KafkaConsumer, KafkaProducer

client = Client()
topic = f'{client.namespace}.readings'
client.create_topic(topic)

with KafkaProducer() as producer:
    producer.send(topic, {'celsius': 21.5})

with KafkaConsumer(
    topic,
    group_id=f'{client.namespace}.my-readers',
    auto_offset_reset='earliest',
    consumer_timeout_ms=15_000,  # Stop after 15 seconds without a record.
) as consumer:
    for record in consumer:
        print(json.loads(record.value))
```

The first time, it prints a link. Open it, sign in with Globus, and paste the code that you get. Then the program prints `{'celsius': 21.5}`, and ends 15 seconds later.

- A topic keeps each record for at least 7 days.
- The group saves how far it has read, so the next run prints only the new record.
- Topics and groups are in a namespace. `client.namespace` is your default one.
- `KafkaProducer` and `KafkaConsumer` are [kafka-python](https://kafka-python.readthedocs.io/)'s own classes, already signed in.
- `send()` does not wait. To see whether it worked, call `.get()` on its result.

If every call fails with an `AuthAPIError`, call `Client().logout()` and sign in again.

## Where port 9198 is blocked

If `KafkaProducer` or `KafkaConsumer` fails with `Unable to bootstrap`, your network blocks port 9198. There, use the `Client`, over HTTPS:

```python
from diaspora_event_sdk import Client

client = Client()
client.create_topic('results')
client.produce('results', {'step': 1, 'loss': 0.52})

records, next_offset = client.read('results', partition=0)
print(records[0].value)  # {'step': 1, 'loss': 0.52}
```

- `read()` covers one partition, from the oldest record on. A topic has one partition, 0, unless you ask for more.
- To go on where the last run stopped, save `next_offset`, as in [tutorial 3](https://github.com/globus-labs/diaspora-event-sdk/blob/main/tutorials/3_follow_a_job.ipynb).
- The `Client` puts your default namespace before a short name such as `results`. Kafka clients need the full name.

## Share a topic

Ask the other person for their Globus ID, which is their `client.subject_openid`:

```python
client.share_topic('results', their_id, 'read')  # or 'write'
```

They use the full name of the topic, such as `ns-456789abcdef.results`.

## Programs that sign themselves in

A program can be a user of its own, with its own namespace. Register it as a **Service Account** in the [Globus developer settings](https://app.globus.org/settings/developers), and create a client secret there. Then set its ID and its secret where the program runs:

```bash
export DIASPORA_SDK_CLIENT_ID=...
export DIASPORA_SDK_CLIENT_SECRET=...
```

To let the program use your topic, share the topic with its client ID.

A worker can also act as you, with a token that you send it. The Octopus Documentation shows how, under [Workers that get a token](https://claude.ai/artifact/14swARMreaRy35FJQxDexK#1d8e2ea6-d83b).

## Learn more

- Run the tutorials, which are notebooks: [watch an instrument](https://github.com/globus-labs/diaspora-event-sdk/blob/main/tutorials/1_watch_an_instrument.ipynb), [share the work between workers](https://github.com/globus-labs/diaspora-event-sdk/blob/main/tutorials/2_share_the_work.ipynb), and [follow a job over HTTPS](https://github.com/globus-labs/diaspora-event-sdk/blob/main/tutorials/3_follow_a_job.ipynb).
- Look up methods, limits, errors and the HTTP API in the [Octopus Documentation](https://claude.ai/artifact/14swARMreaRy35FJQxDexK).

## Acknowledgment

We thank the entire team of the Diaspora Project for their helpful comments and feedback. This material is based upon work supported by the U.S. Department of Energy (DOE), Office of Science, Office of Advanced Scientific Computing Research, under Contract DE-AC02-06CH11357.

## License

This project is licensed under the [Apache License 2.0](https://github.com/globus-labs/diaspora-event-sdk/blob/main/LICENSE).
