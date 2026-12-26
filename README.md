# Diaspora Event SDK

[![PyPI](https://img.shields.io/pypi/v/diaspora-event-sdk)](https://pypi.org/project/diaspora-event-sdk/)
[![Tests](https://github.com/globus-labs/diaspora-event-sdk/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/globus-labs/diaspora-event-sdk/actions/workflows/tests.yml)

Octopus carries records, such as the readings of an instrument or the state of a job, between scientific programs. One program writes them to a topic in the cloud, and others read them from anywhere, at once or days later. Octopus is part of the [Diaspora project](https://diaspora-project.github.io/), and stores the records in Apache Kafka.

This package is the Python SDK of Octopus. It offers:

- **Kafka clients that are already signed in.** `KafkaProducer` and `KafkaConsumer` are [kafka-python](https://kafka-python.readthedocs.io/)'s own classes.
- **Records over HTTPS.** The `Client` writes and reads them where a firewall blocks Kafka.
- **Topics and namespaces**, which you create, reset and delete from your program.
- **Permissions.** Share a topic or a namespace with another user, to read or to write.
- **Sign-in with Globus**, for people, for programs of their own, and for workers on other machines.

## First program

Install the SDK, with Python 3.10 or later:

```bash
pip install -U "diaspora-event-sdk>=0.6"
```

Then create a topic, write a record and read it:

```python
from diaspora_event_sdk import Client

client = Client()  # The first time, it prints a link to sign in with Globus.
client.create_topic('readings')
client.produce('readings', {'celsius': 21.5})

records, next_offset = client.read('readings', partition=0)
print(records[0].value)  # {'celsius': 21.5}
```

Releases before 0.6 no longer work. The [changelog](https://github.com/globus-labs/diaspora-event-sdk/blob/main/CHANGELOG.md) says what to change in your program.

## Learn more

- Run the tutorials, which are notebooks: [watch an instrument](https://github.com/globus-labs/diaspora-event-sdk/blob/main/tutorials/1_watch_an_instrument.ipynb) with Kafka clients, [share the work between workers](https://github.com/globus-labs/diaspora-event-sdk/blob/main/tutorials/2_share_the_work.ipynb), and [follow a job](https://github.com/globus-labs/diaspora-event-sdk/blob/main/tutorials/3_follow_a_job.ipynb) over HTTPS.
- Look up methods and sign-in in the chapter [SDK](https://claude.ai/artifact/14swARMreaRy35FJQxDexK#1d8e2ea6-d83b) of the Octopus Documentation, and names, limits and errors in the chapter [HTTP API](https://claude.ai/artifact/14swARMreaRy35FJQxDexK#d0bdaac2-80ba).

## Acknowledgment

We thank the entire team of the Diaspora Project for their helpful comments and feedback. This material is based upon work supported by the U.S. Department of Energy (DOE), Office of Science, Office of Advanced Scientific Computing Research, under Contract DE-AC02-06CH11357.

## License

This project is licensed under the [Apache License 2.0](https://github.com/globus-labs/diaspora-event-sdk/blob/main/LICENSE).
