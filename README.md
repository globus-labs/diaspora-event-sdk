# Diaspora Event SDK

[![PyPI](https://img.shields.io/pypi/v/diaspora-event-sdk)](https://pypi.org/project/diaspora-event-sdk/)
[![Tests](https://github.com/globus-labs/diaspora-event-sdk/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/globus-labs/diaspora-event-sdk/actions/workflows/tests.yml)

Octopus is the event fabric of the [Diaspora project](https://diaspora-project.github.io/). One program writes records to a topic in the cloud, such as the readings of an instrument, and others read them from anywhere. This package is the Python SDK of Octopus.

## Install

```bash
pip install -U "diaspora-event-sdk>=0.6"
```

You need Python 3.10 or later. Older releases of the SDK no longer work. The [changelog](https://github.com/globus-labs/diaspora-event-sdk/blob/main/CHANGELOG.md) says what to change in your program.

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

- A topic keeps each record for at least 7 days. `client.delete_topic(topic)` deletes it earlier, with all its records.
- A group saves how far it has read. If you run the program again, it prints only the new record.
- Topics and groups are in a namespace. `client.namespace` is your default one.
- `KafkaProducer` and `KafkaConsumer` are [kafka-python](https://kafka-python.readthedocs.io/)'s own classes, already signed in.
- `send()` does not wait. To see whether it worked, call `.get()` on its result.

If every call fails with an `AuthAPIError`, call `Client().logout()` and sign in again. This happens after 6 months without use.

## Where port 9198 is blocked

If a Kafka client fails with `Unable to bootstrap`, your network blocks port 9198. There, use the `Client`, over HTTPS:

```python
from diaspora_event_sdk import Client

client = Client()
client.create_topic('results')
client.produce('results', {'step': 1, 'loss': 0.52})

records, next_offset = client.read('results', partition=0)
for record in records:
    print(record.value)  # {'step': 1, 'loss': 0.52}
```

The short name `results` means the topic in your default namespace. The next time, pass `offset=next_offset` to read only new records.

## Share a topic

Ask the other person for their Globus ID, which is their `client.subject_openid`. With `'write'` in place of `'read'`, they can also write:

```python
client.share_topic('results', their_id, 'read')
```

They use the full name of the topic, such as `ns-456789abcdef.results`.

## Programs that sign themselves in

A program can also be a user of its own, and sign in without you. Register it as a **Service Account** in the [Globus developer settings](https://app.globus.org/settings/developers), and create a client secret there. Then set its ID and its secret where the program runs:

```bash
export DIASPORA_SDK_CLIENT_ID=...
export DIASPORA_SDK_CLIENT_SECRET=...
```

To let the program use your topic, share the topic with its client ID.

## Workers that get a token

A worker on another machine can act as you if you send it a token. Get the token where you are signed in:

```python
from diaspora_event_sdk import Client, get_globus_app

app = get_globus_app()
client = Client(app=app)
# The app signs a person in, and the client signs a program in.
authorizer = client.authorizer or app.get_authorizer(client.resource_server)
token = authorizer.get_authorization_header().removeprefix('Bearer ')
```

The worker uses the token, and the full name of the topic:

```python
import globus_sdk

from diaspora_event_sdk import Client

client = Client(authorizer=globus_sdk.AccessTokenAuthorizer(token))
client.produce('ns-456789abcdef.results', {'step': 2, 'loss': 0.41})
```

Keep the token secret, because it can do everything in Octopus that you can. It ends at `authorizer.expires_at`, in seconds since 1970. For a longer job, use an ID and a secret. The Kafka clients do not take a token.

## Tutorials

Each tutorial is a notebook to run:

1. [Watch an instrument](https://github.com/globus-labs/diaspora-event-sdk/blob/main/tutorials/1_watch_an_instrument.ipynb), and go on where you stopped.
2. [Share the work between workers](https://github.com/globus-labs/diaspora-event-sdk/blob/main/tutorials/2_share_the_work.ipynb), with the partitions of a topic.
3. [Follow a job on a supercomputer](https://github.com/globus-labs/diaspora-event-sdk/blob/main/tutorials/3_follow_a_job.ipynb) over HTTPS, and share its reports.

## Documentation

The [Octopus Documentation](https://claude.ai/artifact/14swARMreaRy35FJQxDexK) describes every method, limit and error, and the HTTP API for other languages.

## Acknowledgment

We thank the entire team of the Diaspora Project for their helpful comments and feedback. This material is based upon work supported by the U.S. Department of Energy (DOE), Office of Science, Office of Advanced Scientific Computing Research, under Contract DE-AC02-06CH11357.

## License

This project is licensed under the [Apache License 2.0](https://github.com/globus-labs/diaspora-event-sdk/blob/main/LICENSE).
