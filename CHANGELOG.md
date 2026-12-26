# Changelog

## 0.7.0

Most programs need no change. If yours catches errors from `KafkaConsumer.poll()`, read the last point.

- **Read from a point in time.** `read()` takes `timestamp_ms`, in milliseconds since 1970, and starts at the first record of that time or later. Then go on with the offset that it returns:

  ```python
  an_hour_ago = int((time.time() - 3600) * 1000)
  records, offset = client.read('readings', 0, timestamp_ms=an_hour_ago)
  while records:
      print([record.value for record in records])
      records, offset = client.read('readings', 0, offset)
  ```

- **Choose how long a topic keeps its records.** `create_topic('readings', retention_ms=86_400_000)` keeps them for at least a day. You can choose from an hour to 30 days. The default is still 7 days.
- **Keep only the last record of each key.** `create_topic('states', cleanup_policy='compact')` keeps it for good. Kafka deletes the older ones after about a day, and only while the topic gets new records. Until then, you still read them. Such a topic refuses records without a key. If you compact an existing topic, its records without a key are deleted too.
- **The Kafka clients recover from an outage of the web service.** Since 0.6.0, a `KafkaProducer` or `KafkaConsumer` could stop working for good if the service was away when its access key ended. During an outage, `poll()` of a consumer in a group can now raise `kafka.errors.KafkaConnectionError`, in place of an error of globus-sdk. Catch it, and call `poll()` again. If your sign-in has ended, `poll()` still raises `WebAPIError` or `globus_sdk.AuthAPIError`.

## 0.6.2

Most programs need no change. If yours runs on a slow or unreliable network, read the first point.

- **`KafkaProducer` writes records of 1 kB about four times as fast** with the default settings, near AWS and far away. It sends up to 128 kB at a time to a partition, in place of 16 kB. A single record still goes out at once. The size is a compromise, because kafka-python gives up a batch as a whole if the network is away for too long:
  - `KafkaProducer(batch_size=1024 * 1024)` is faster still, if your program writes many MB per second over a steady network. But if the network is slow, or away for more than a minute, you can lose most of the records that wait.
  - `KafkaProducer(batch_size=16384)`, the old size, loses the fewest records then. Use it also if you upload less than 2 Mbit/s and write to 10 or more partitions. Otherwise, records can fail, and so can every later one until you create a new producer.
- **`KafkaProducer` and `KafkaConsumer` take a `client`,** and sign in as its user. A worker that only has a [token](https://claude.ai/artifact/14swARMreaRy35FJQxDexK#1d8e2ea6-d83b) can now use them:

  ```python
  client = Client(authorizer=globus_sdk.AccessTokenAuthorizer(token))
  producer = KafkaProducer(client=client)
  ```

- **The SDK installs the package for `zstd`.** With `KafkaProducer(compression_type='zstd')`, JSON records take about a quarter of the space, and a program far from AWS writes twice as fast. By default, records are still not compressed. A `KafkaConsumer` of an older SDK cannot read records compressed with `zstd`, and fails with an `UnsupportedCodecError`. So first upgrade every program that reads them. `Client.read()` needs no upgrade.

## 0.6.1

The SDK now also runs on Python 3.9. Nothing in your program has to change.

## 0.6.0

Every SDK before 0.6.0 stops working on the day of this release, because the web service of Octopus changes with it. Upgrade first, on every machine that uses Octopus:

```bash
pip install -U "diaspora-event-sdk>=0.6"
```

If pip fails, use Python 3.9 or later, and remove a pin such as `kafka-python<3`. Without `>=0.6`, pip may install an old SDK instead.

Your topics and their records stay. So does your Globus sign-in, unless it comes from SDK 0.4.6 or older. In that case, run `Client()` once in a terminal, and sign in again. Then find the names from your code in the tables. A program that only uses `KafkaConsumer` often needs no change.

This release also adds namespaces of your own, topics with several partitions, and permissions for other users. The [Octopus Documentation](https://claude.ai/artifact/14swARMreaRy35FJQxDexK#d0bdaac2-80ba) describes them. The new [tutorials](https://github.com/globus-labs/diaspora-event-sdk/tree/main/tutorials) replace the notebooks that came inside the package.

### Installation and imports

| In your code today | Write instead |
| --- | --- |
| `diaspora-event-sdk[kafka-python]` | `diaspora-event-sdk`. It always installs kafka-python. |
| kafka-python 2 | kafka-python 3.0.13 or later. Its [release notes](https://github.com/dpkp/kafka-python/releases/tag/3.0.0) list what changed. |
| `diaspora_event_sdk.sdk.web_client`, `diaspora_event_sdk.sdk.rest_consumer` | `from diaspora_event_sdk import Client, WebAPIError` |
| `DEFAULT_CLIENT_ID` | Delete it. |

### Client

| In your code today | Write instead |
| --- | --- |
| `result['status']`, `result['message']` | `try` and `except WebAPIError as error`, with `error.code` and `error.message`. A refused call now raises. It used to return the status `failure`. |
| `error.error_code`, such as `40403` | `error.code`, such as `'NOT_FOUND'` |
| `create_user()` | Delete it. A user needs no set-up. |
| `register_topic(topic)`, `unregister_topic(topic)`, from SDK 0.4.1 and older | `create_topic(topic)`, `delete_topic(topic)`, which also deletes the records. Kafka clients need the full name, `f'{client.namespace}.{topic}'`. |
| `create_topic(topic)['topics']`, `list_topics()['topics']` | `list_topics()`, which returns a list. `create_topic()` returns nothing. |
| `recreate_topic(topic)` | `reset_topic(topic)` |
| `delete_topic(topic)`, for a topic that may not exist | The same, and catch the `WebAPIError` with the code `NOT_FOUND`. It used to succeed. |
| `list_namespaces()['namespaces']` | `list_topics()`, which gives full names. `list_namespaces()` now returns the name and access of each namespace. |
| `Client(environment)`, `get_globus_app(environment)`, `DIASPORA_SDK_ENVIRONMENT`, `DIASPORA_SCOPE` | Delete them. To use another web service, set `DIASPORA_SDK_URL` to its address. |
| `DIASPORA_SDK_CLIENT_ID` without a secret | Delete it. It now counts only together with `DIASPORA_SDK_CLIENT_SECRET`. |
| `client.web_client` | `client`. It is now a `globus_sdk.BaseClient` itself. |
| `client.web_service_address` | `client.base_url`, which ends in `/api/v4` |
| `client.app`, `client.DIASPORA_RESOURCE_SERVER` | To get a token, see [Workers that get a token](https://claude.ai/artifact/14swARMreaRy35FJQxDexK#1d8e2ea6-d83b). |

The SDK no longer repeats a request that failed. If a write fails, look whether the records are there before you write them again.

### Kafka clients and access keys

| In your code today | Write instead |
| --- | --- |
| `KafkaProducer(topic)` | `KafkaProducer()`. Only `send()` names the topic. |
| `except RuntimeError` around a Kafka client | `except globus_sdk.GlobusError` for the sign-in, and `except kafka.errors.KafkaError` for Kafka |
| `NoBrokersAvailable` | `kafka.errors.KafkaTimeoutError` |
| `kafka_available` | Delete it. kafka-python is always there. |
| `reliable_client_creation()`, `block_until_ready()` | Delete them. A new access key works at once. |
| `generate_auth_token()`, `MSKTokenProvider`, `get_diaspora_config()` | `KafkaProducer()` and `KafkaConsumer()`, which sign in by themselves |
| `OCTOPUS_AWS_ACCESS_KEY_ID`, `OCTOPUS_AWS_SECRET_ACCESS_KEY`, `OCTOPUS_BOOTSTRAP_SERVERS` | The reply of `create_key()`. The SDK no longer sets these variables. |
| `create_key()['endpoint']` | `create_key()['bootstrap_servers']` |
| `create_key()['create_date']`, `create_key()['fresh']` | Delete them. Each call returns a new key, and `expires_at` says when it ends. |
| `delete_key()` | Delete it. A key ends by itself after 15 minutes. |

- **A Kafka library other than the SDK's** now needs `session_token` next to `access_key` and `secret_key`, and a new key before `expires_at`. The keys of older releases are deleted, so do not keep a saved one.
- **A worker that gets an access key** from another machine can use it for only 15 minutes. Send it [a token](https://claude.ai/artifact/14swARMreaRy35FJQxDexK#1d8e2ea6-d83b) instead.

### Write records over HTTP

| In your code today | Write instead |
| --- | --- |
| `produce(topic, value, namespace=ns)` | `produce(f'{ns}.{topic}', value)`. The same holds for `produce_batch()`. |
| `timestamp=when` | `timestamp_ms=int(when.timestamp() * 1000)` |
| `headers={'unit': 'C'}` | `headers=[('unit', b'C')]` |
| `value_type='STRING'` | `text.encode()` as the value. Bytes are written as they are. |
| `key_type='JSON'`, for a `str` | `json.dumps(key).encode()` as the key |
| Any other `value_type` or `key_type` | Delete it. The Python type decides, as it did without these arguments. |
| `reply['partition_id']`, `reply['topic_name']`, `reply['timestamp']` | `reply['partition']`. The reply holds only `partition` and `offset`. |
| `'id'` in a record of `produce_batch()` | Delete it. The reply has the order of the records. |
| `reply['successes']`, `reply['failures']` | The reply itself, a list. If one record is not valid, the call raises, and none is written. |
| A record over 1 MB, or a batch over 4 MiB | `KafkaProducer(max_request_size=8_000_000)` for a large record, and smaller batches |
| HTTP requests to `/api/v2` or `/api/v3` | The routes under `/api/v4`, in the chapter [HTTP API](https://claude.ai/artifact/14swARMreaRy35FJQxDexK#d0bdaac2-80ba) of the Octopus Documentation |

### Read records over HTTP

`Client.read()`, `committed()` and `commit()` replace `RESTConsumer`. A program like this one:

```python
with RESTConsumer(
    'my-group', format='json', auto_offset_reset='earliest'
) as consumer:
    consumer.subscribe(['my-topic'])
    for record in consumer.fetch(timeout_ms=5000):
        print(record['offset'], record['value'])
    consumer.commit()
```

becomes:

```python
client = Client()
offsets = client.committed('my-http-group', 'my-topic')
if not offsets:  # the first run goes on where RESTConsumer stopped
    offsets = client.committed('my-group', 'my-topic')
records, offsets[0] = client.read(
    'my-topic',
    partition=0,
    offset=offsets.get(0, 'earliest'),
    timeout_ms=5000,
)
for record in records:
    print(record.offset, record.value)
client.commit('my-http-group', 'my-topic', offsets)
```

Run this program for the first time within 7 days after `RESTConsumer` last ran. Kafka then deletes the offsets of its group, even if you keep committing them over HTTP, and a program without offsets reads the whole topic again. That is also why the new program commits under a name of its own.

| In your code today | Write instead |
| --- | --- |
| `record['value']` | `record.value`. A record is a `ConsumerRecord` of kafka-python, and its headers are pairs of a name and bytes. |
| `format='binary'`, or no `format` | `value_format='binary'`. The default is now `'json'`. A key is text, or bytes if it is not text. |
| `commit({('my-topic', 0): 41})`, the last offset that you read | `commit('my-http-group', 'my-topic', {0: 42})`, the next offset to read |
| `seek()`, `seek_to_beginning()`, `seek_to_end()` | The argument `offset` of `read()`: a number, `'earliest'` or `'latest'` |
| `auto_offset_reset='latest'`, or no `auto_offset_reset` | `offset='latest'`. The default is now `'earliest'`. |
| `auto_commit_enable=True` | `commit()` after each read |
| `fetch(timeout_ms=30000)` | `timeout_ms=10000`, which is the longest wait. Without it, `read()` does not wait. |
| `subscribe()`, `assign()`, `close()`, `CommitLostError` | Delete them. The service keeps no consumer that could be lost. |
| A group's name with a dot, such as `lab.workers` | A name without a dot. The part before a dot is now the namespace. |

Two programs that read as one group now both get every record. Until now, one of them waited. To divide the work, give each program its own partitions.
