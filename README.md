# Diaspora Event Fabric SDK

[![pre-commit.ci status](https://results.pre-commit.ci/badge/github/globus-labs/diaspora-event-sdk/main.svg)](https://results.pre-commit.ci/latest/github/globus-labs/diaspora-event-sdk/main)
[![Tests](https://github.com/globus-labs/diaspora-event-sdk/actions/workflows/tests.yml/badge.svg)](https://github.com/globus-labs/diaspora-event-sdk/actions/workflows/tests.yml)
[![Release](https://github.com/globus-labs/diaspora-event-sdk/actions/workflows/release.yml/badge.svg)](https://github.com/globus-labs/diaspora-event-sdk/actions/workflows/release.yml)
[![GitHub Release](https://img.shields.io/github/v/release/globus-labs/diaspora-event-sdk?color=teal)](https://github.com/globus-labs/diaspora-event-sdk/releases)
[![PyPI Version](https://img.shields.io/pypi/v/diaspora-event-sdk?color=teal)](https://pypi.org/project/diaspora-event-sdk/)
[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](https://opensource.org/licenses/Apache-2.0)
[![Python Versions](https://img.shields.io/pypi/pyversions/diaspora-event-sdk.svg)](https://pypi.org/project/diaspora-event-sdk/)

Octopus, the event fabric of the Diaspora project, lets programs write records to Kafka topics in the cloud and read them from anywhere. This package is its Python SDK.

## Installation

```bash
pip install -U diaspora-event-sdk
```

You need Python 3.10 or later. SDK 0.5.1 and older releases no longer work. If your program was written for one of them, the [changelog](https://github.com/globus-labs/diaspora-event-sdk/blob/main/CHANGELOG.md) says what to change.

## First program

This program signs in, creates a topic, writes a record and reads it:

```python
from diaspora_event_sdk import Client, KafkaConsumer, KafkaProducer

client = Client()  # prints a link to sign in with Globus the first time
topic = f'{client.namespace}.readings'
group = f'{client.namespace}.workers'
client.create_topic(topic, num_partitions=2)

with KafkaProducer() as producer:
    producer.send(topic, {'t': 21.5}, key=b'lab-3')

with KafkaConsumer(
    topic, group_id=group, auto_offset_reset='earliest'
) as consumer:
    for record in consumer:  # waits for more records until you press Ctrl-C
        print(record.value)  # b'{"t": 21.5}'
```

`KafkaProducer` and `KafkaConsumer` are [kafka-python](https://kafka-python.readthedocs.io/)'s own classes, already signed in. A topic keeps its records in one or more partitions, and deletes each record after 7 days. A group saves how far its readers have read, so that the next run continues there. Topics and groups are in a namespace, and `client.namespace` is your default one.

## Records over HTTP

Kafka clients connect to port 9198, which some networks block. There, write and read with the `Client`, which uses HTTPS:

```python
from diaspora_event_sdk import Client

client = Client()
client.create_topic('results')
client.produce('results', {'step': 1, 'loss': 0.52}, key='job-42')

records, next_offset = client.read('results', partition=0)
for record in records:
    print(record.key, record.value)  # job-42 {'step': 1, 'loss': 0.52}
```

The next read starts at `next_offset`. The `Client` looks for a short name such as `results` in your default namespace. Kafka clients always need the full name.

## Share a topic

Ask the other person for their `client.subject_openid`, which is their Globus ID. Then let them read your topic. With `'write'` in place of `'read'`, they can also write to it:

```python
client.share_topic('readings', bob_id, 'read')
```

They use the topic by its full name:

```python
records, next_offset = client.read('ns-456789abcdef.readings', partition=0)
```

## Programs that sign themselves in

A program that runs without you signs in with an ID and a secret of its own. Register it as a **Service Account** in the [Globus developer settings](https://app.globus.org/settings/developers), and create a client secret there. Then set both where the program runs:

```bash
export DIASPORA_SDK_CLIENT_ID=...
export DIASPORA_SDK_CLIENT_SECRET=...
```

`Client()`, `KafkaProducer()` and `KafkaConsumer()` then sign in with them. The program is a user of its own, with its own default namespace. To let it use your topic, share the topic with its client ID.

## Workers that get a token

A worker on another machine can also act as you, with a token that you send it. Get the token where you or your program is signed in:

```python
from diaspora_event_sdk import Client, get_globus_app

app = get_globus_app()
client = Client(app=app)
# The client signs a program in, and the app signs a person in.
authorizer = client.authorizer or app.get_authorizer(client.resource_server)
token = authorizer.get_authorization_header().removeprefix('Bearer ')
```

The worker needs only the token and the full name of the topic:

```python
import globus_sdk

from diaspora_event_sdk import Client

client = Client(authorizer=globus_sdk.AccessTokenAuthorizer(token))
client.produce('ns-456789abcdef.readings', {'t': 21.5})
```

- Keep the token secret. Whoever has it can do everything in Octopus that you can.
- The token ends at `authorizer.expires_at`, in seconds since 1970. For a longer job, sign the worker in with a client ID and a secret.
- `KafkaProducer` and `KafkaConsumer` do not take a token, so such a worker writes and reads with the `Client`.

## More

- The [Octopus spec](https://claude.ai/artifact/14swARMreaRy35FJQxDexK) describes every method, limit and error, and the HTTP API for other languages.
- [kafka_clients.ipynb](https://github.com/globus-labs/diaspora-event-sdk/blob/main/diaspora_event_sdk/examples/kafka_clients.ipynb) is a notebook that writes and reads with the Kafka clients.
- [records_over_http.ipynb](https://github.com/globus-labs/diaspora-event-sdk/blob/main/diaspora_event_sdk/examples/records_over_http.ipynb) is a notebook that does the same over HTTP, and saves where to continue.

## Acknowledgment

We thank the entire team of the Diaspora Project for their helpful comments and feedback. This material is based upon work supported by the U.S. Department of Energy (DOE), Office of Science, Office of Advanced Scientific Computing Research, under Contract DE-AC02-06CH11357.

## License

This project is licensed under the [Apache License 2.0](LICENSE).
