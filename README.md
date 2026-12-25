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
pip install -U "diaspora-event-sdk>=0.6"
```

If pip fails, use Python 3.10 or later, and remove a pin such as `kafka-python<3`. Older releases of the SDK no longer work. The [changelog](https://github.com/globus-labs/diaspora-event-sdk/blob/main/CHANGELOG.md) says what to change in your program.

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

`KafkaProducer` and `KafkaConsumer` are [kafka-python](https://kafka-python.readthedocs.io/)'s own classes, already signed in. `send()` does not wait. To see whether it worked, call `.get()` on its result. A topic keeps its records in one or more partitions, for at least 7 days. A group saves how far its readers have read, and the next run continues there. Topics and groups are in a namespace, and `client.namespace` is your default one.

If every call fails with an `AuthAPIError`, such as after 6 months without use, run `Client().logout()` and sign in again.

## Records over HTTP

Kafka clients connect to port 9198, which some networks block. There, use the `Client`, over HTTPS:

```python
from diaspora_event_sdk import Client

client = Client()
client.create_topic('results')
client.produce('results', {'step': 1, 'loss': 0.52}, key='job-42')

records, next_offset = client.read('results', partition=0)
for record in records:
    print(record.key, record.value)  # job-42 {'step': 1, 'loss': 0.52}
```

`read()` covers one partition, and starts at its oldest record unless you pass `offset=next_offset`. To save the offset for the next run, use `commit()` and `committed()`, as in [records_over_http.ipynb](https://github.com/globus-labs/diaspora-event-sdk/blob/main/diaspora_event_sdk/examples/records_over_http.ipynb). The short name `results` means the topic in your default namespace. Kafka clients need full names.

## Share a topic

Ask the other person for their `client.subject_openid`, which is their Globus ID. Then let them read your topic, or read and write with `'write'`:

```python
client.share_topic('results', bob_id, 'read')
```

They use the topic by its full name:

```python
records, next_offset = client.read('ns-456789abcdef.results', partition=0)
```

## Programs that sign themselves in

A program that runs without you signs in with an ID and a secret of its own. Register it as a **Service Account** in the [Globus developer settings](https://app.globus.org/settings/developers), and create a client secret there. Then set both where the program runs:

```bash
export DIASPORA_SDK_CLIENT_ID=...
export DIASPORA_SDK_CLIENT_SECRET=...
```

The program is then a user of its own, with its own default namespace. To let it use your topic, share the topic with its client ID.

## Workers that get a token

A worker on another machine can act as you, with a token that you send it. Get the token where you or your program is signed in:

```python
from diaspora_event_sdk import Client, get_globus_app

app = get_globus_app()
client = Client(app=app)
# The client signs a program in, and the app signs a person in.
authorizer = client.authorizer or app.get_authorizer(client.resource_server)
token = authorizer.get_authorization_header().removeprefix('Bearer ')
```

The worker needs the token and the topic's full name:

```python
import globus_sdk

from diaspora_event_sdk import Client

client = Client(authorizer=globus_sdk.AccessTokenAuthorizer(token))
client.produce('ns-456789abcdef.readings', {'t': 21.5})
```

- Keep the token secret. Whoever has it can do everything in Octopus that you can.
- The token ends at `authorizer.expires_at`, in seconds since 1970. For a longer job, sign the worker in with a client ID and a secret.
- The Kafka clients do not take a token. Such a worker uses the `Client`.

## More

- The [Octopus spec](https://claude.ai/artifact/14swARMreaRy35FJQxDexK) describes every method, limit and error, and the HTTP API for other languages.
- [kafka_clients.ipynb](https://github.com/globus-labs/diaspora-event-sdk/blob/main/diaspora_event_sdk/examples/kafka_clients.ipynb) and [records_over_http.ipynb](https://github.com/globus-labs/diaspora-event-sdk/blob/main/diaspora_event_sdk/examples/records_over_http.ipynb) are notebooks to run.

## Acknowledgment

We thank the entire team of the Diaspora Project for their helpful comments and feedback. This material is based upon work supported by the U.S. Department of Energy (DOE), Office of Science, Office of Advanced Scientific Computing Research, under Contract DE-AC02-06CH11357.

## License

This project is licensed under the [Apache License 2.0](https://github.com/globus-labs/diaspora-event-sdk/blob/main/LICENSE).
