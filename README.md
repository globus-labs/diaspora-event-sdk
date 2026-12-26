# Diaspora Event SDK

[![PyPI](https://img.shields.io/pypi/v/diaspora-event-sdk)](https://pypi.org/project/diaspora-event-sdk/)
[![Tests](https://github.com/globus-labs/diaspora-event-sdk/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/globus-labs/diaspora-event-sdk/actions/workflows/tests.yml)

Octopus is the event fabric of the [Diaspora project](https://diaspora-project.github.io/). It carries records of events, such as the reading of an instrument or the state of a job, between scientific programs. One program writes them to a topic in the cloud, and others read them from anywhere. A topic keeps each record for at least 7 days, unless its owner chooses otherwise. Octopus stores the records in Apache Kafka.

This package is the Python SDK of Octopus. It offers:

- **Kafka clients that are already signed in.** `KafkaProducer` and `KafkaConsumer` are [kafka-python](https://kafka-python.readthedocs.io/)'s own classes.
- **Records over HTTPS.** The `Client` writes and reads them where a firewall blocks Kafka.
- **Topics.** Create, reset and delete them, in namespaces of your own.
- **Permissions.** Share a topic, or a namespace with all its topics, with another user, to read or to write.
- **Sign-in with Globus.** A person, a program or a worker on another machine can sign in.

## Install

```bash
pip install -U "diaspora-event-sdk>=0.6"
```

You need Python 3.9 or later. Releases before 0.6 no longer work. The [changelog](https://github.com/globus-labs/diaspora-event-sdk/blob/main/CHANGELOG.md) says what to change in your program.

## First program

Create a topic, write a record and read it:

```python
from diaspora_event_sdk import Client

client = Client()  # The first time, it prints a link to sign in with Globus.
client.create_topic('first-program')
client.produce('first-program', {'celsius': 21.5})

records, next_offset = client.read('first-program', partition=0)
print([record.value for record in records])  # [{'celsius': 21.5}]
```

If you run it again, it prints one more record. This program works over HTTPS. The first tutorial uses `KafkaProducer` and `KafkaConsumer`.

## Learn more

- Run the tutorials, which are notebooks: [watch an instrument](https://github.com/globus-labs/diaspora-event-sdk/blob/main/tutorials/1_watch_an_instrument.ipynb), [share the work between workers](https://github.com/globus-labs/diaspora-event-sdk/blob/main/tutorials/2_share_the_work.ipynb), and [follow a job over HTTPS](https://github.com/globus-labs/diaspora-event-sdk/blob/main/tutorials/3_follow_a_job.ipynb).
- The [Octopus Documentation](https://claude.ai/artifact/14swARMreaRy35FJQxDexK#c32797d1-3e01) describes the [methods](https://claude.ai/artifact/14swARMreaRy35FJQxDexK#1d8e2ea6-d83b), and the [HTTP API](https://claude.ai/artifact/14swARMreaRy35FJQxDexK#d0bdaac2-80ba) with its limits and errors.

## Acknowledgment

We thank the entire team of the Diaspora Project for their helpful comments and feedback. This material is based upon work supported by the U.S. Department of Energy (DOE), Office of Science, Office of Advanced Scientific Computing Research, under Contract DE-AC02-06CH11357.

## License

This project is licensed under the [Apache License 2.0](https://github.com/globus-labs/diaspora-event-sdk/blob/main/LICENSE).
