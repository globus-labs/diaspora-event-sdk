"""The Client, which calls the web service of Octopus."""

from __future__ import annotations

import base64
import copy
import functools
import json
import os
from typing import Any, ClassVar, Literal

import globus_sdk
from globus_sdk.transport import default_retry_checks
from kafka.consumer import fetcher

from diaspora_event_sdk.sdk.auth import globus_app

_URL = 'https://diaspora-web-service.qpp943wkvr7b2.us-east-1.cs.amazonlightsail.com'
_SERVICE_ID = '2b9d2f5c-fa32-45b5-875b-b24cd343b917'  # in Globus
_SCOPE = f'https://auth.globus.org/scopes/{_SERVICE_ID}/action_all'


class WebAPIError(globus_sdk.GlobusAPIError):
    """A call that failed. It is a globus_sdk.GlobusAPIError.

    Attributes:
        http_status: The HTTP status.
        code: The code of the error, or None if no route has answered.
        message: The sentence that explains the error.
    """

    def __reduce__(self) -> tuple[Any, ...]:
        """Lets a worker process return the error, without the user's token."""
        response = copy.copy(self._underlying_response)
        response.request = response.request.copy()
        response.request.headers['Authorization'] = 'Bearer'
        return type(self), (response,)


class _ProgramAuthorizer(globus_sdk.ClientCredentialsAuthorizer):
    """Signs a program in with a client secret.

    Globus can also return tokens for services that nobody asked for. With
    more than one token, the authorizer of globus-sdk fails.
    """

    def _extract_token_data(
        self, res: globus_sdk.OAuthClientCredentialsResponse
    ) -> dict[str, Any]:
        return res.by_resource_server[_SERVICE_ID]


class Client(globus_sdk.BaseClient):
    """Calls the web service as the user who is signed in with Globus.

    Creating a Client signs the user in, and logout() signs them out.

        client = Client()
        client.create_topic('readings')
        client.produce('readings', {'t': 21.5})
        records, next_offset = client.read('readings', partition=0)

    A topic or a group goes by its full name, such as
    'ns-456789abcdef.readings'. A name with no namespace is in the user's
    default one.

    Make it in the process that uses it, since it does not survive a fork.

    A call that fails raises WebAPIError, globus_sdk.NetworkError if there was
    no answer, or globus_sdk.AuthAPIError if Globus no longer accepts the
    sign-in. All are globus_sdk.GlobusError. A call is not repeated, and a
    failed produce() may have written its records.
    """

    resource_server = _SERVICE_ID
    default_scope_requirements: ClassVar = [globus_sdk.Scope(_SCOPE)]
    error_class = WebAPIError

    def __init__(
        self,
        *,
        app: globus_sdk.GlobusApp | None = None,
        authorizer: globus_sdk.authorizers.GlobusAuthorizer | None = None,
    ) -> None:
        """Signs in, by default as the user of get_globus_app().

        An app or an authorizer of globus-sdk signs in another way. With a
        token for Octopus alone, use full names, since only a token for Globus
        can tell who the user is.
        """
        if not app and not authorizer:
            app = globus_app.get_globus_app()
        if isinstance(app, globus_sdk.ClientApp) and not authorizer:
            # A program. Its ID as a Globus client is also its ID as a user.
            self.subject_openid = str(app.client_id)
            authorizer = _ProgramAuthorizer(app._login_client, _SCOPE)
            app = None
        url = os.environ.get('DIASPORA_SDK_URL', _URL).rstrip('/')
        super().__init__(
            base_url=f'{url}/api/v4', app=app, authorizer=authorizer
        )
        self._globus = globus_sdk.AuthClient(app=app, authorizer=authorizer)
        if app:
            app.login()  # does nothing if a login is stored

    @property
    def namespace(self) -> str:
        """The user's default namespace."""
        return f'ns-{self.subject_openid[-12:]}'

    @functools.cached_property
    def subject_openid(self) -> str:
        """The user's Globus identity ID."""
        return str(self._globus.userinfo()['sub'])

    def _register_standard_retry_checks(
        self, retry_config: globus_sdk.transport.RetryConfig
    ) -> None:
        # Only the renewal of an expired token. The other checks of globus-sdk
        # repeat a request after an error, and could write a record twice.
        retry_config.checks.register_check(
            default_retry_checks.check_expired_authorization
        )

    def _full_name(self, name: str) -> str:
        return name if '.' in name else f'{self.namespace}.{name}'

    def create_key(self) -> dict[str, Any]:
        """Returns a new access key, and the addresses of Kafka.

        They are access_key, secret_key, session_token, expires_at in seconds
        since 1970, and bootstrap_servers. Only a Kafka client from outside the
        SDK needs them. The key ends by itself after 15 minutes.
        """
        key: dict[str, Any] = self.post('/key').data
        return key

    def list_namespaces(self) -> list[dict[str, str]]:
        """Returns the namespaces that the user may use.

        Each has a name and an access: 'read', 'write' or 'owner'.
        """
        found: list[dict[str, str]] = self.get('/namespaces')['namespaces']
        return found

    def create_namespace(self, namespace: str) -> None:
        """Creates a namespace, unless it exists.

        Its name has 3 to 32 lowercase letters, digits or '-'.
        """
        self.put(f'/namespaces/{namespace}')

    def delete_namespace(self, namespace: str) -> None:
        """Deletes an empty namespace.

        The default one stays, and only loses its permissions.
        """
        self.delete(f'/namespaces/{namespace}')

    def list_topics(self) -> list[dict[str, Any]]:
        """Returns the topics that the user may use.

        Each has a name, num_partitions, and an access like a namespace.
        """
        found: list[dict[str, Any]] = self.get('/topics')['topics']
        return found

    def create_topic(
        self,
        topic: str,
        num_partitions: int | None = None,
        retention_ms: int | None = None,
        cleanup_policy: Literal['delete', 'compact'] | None = None,
    ) -> None:
        """Creates a topic, or changes its partitions and settings.

        What is None stays as it is, or gets its default in a new topic.

        Args:
            topic: The topic to create or change.
            num_partitions: 1 by default. A topic cannot lose partitions.
            retention_ms: How long Kafka keeps a record at least, from an hour
                to 30 days. The default is 7 days, or 604_800_000.
            cleanup_policy: 'delete' deletes old records, and is the default.
                'compact' keeps only the last record of each key, for good. It
                also deletes the records without a key, and refuses new ones.
        """
        settings = {
            'num_partitions': num_partitions,
            'retention_ms': retention_ms,
            'cleanup_policy': cleanup_policy,
        }
        self.put(
            f'/topics/{self._full_name(topic)}',
            # An older service refuses a name that it does not know.
            data={k: v for k, v in settings.items() if v is not None},
        )

    def describe_topic(self, topic: str) -> list[dict[str, int]]:
        """Returns the offsets and the number of records in each partition.

        They are partition, earliest, latest and num_records. The next record
        gets the offset latest. num_records also counts records that compaction
        has deleted.
        """
        reply = self.get(f'/topics/{self._full_name(topic)}')
        found: list[dict[str, int]] = reply['partitions']
        return found

    def delete_topic(self, topic: str) -> None:
        """Deletes a topic, with its records and permissions.

        Close the topic's Kafka clients first, or they may use a full CPU core.
        """
        self.delete(f'/topics/{self._full_name(topic)}')

    def reset_topic(self, topic: str) -> None:
        """Deletes a topic, and creates it with the default settings.

        It then has one partition, and no permissions. If only the second step
        fails, call create_topic(). Close the topic's Kafka clients first, or
        they may skip or lose new records.
        """
        self.delete_topic(topic)
        self.create_topic(topic)

    def share_namespace(
        self, namespace: str, user: str, access: Literal['read', 'write']
    ) -> None:
        """Lets another user use every topic in a namespace.

        The user is a Globus identity ID, which is their client.subject_openid.
        With 'write' they can also read.
        """
        self.put(
            f'/namespaces/{namespace}/permissions/{user}',
            data={'access': access},
        )

    def unshare_namespace(self, namespace: str, user: str) -> None:
        """Ends a user's permission on a namespace."""
        self.delete(f'/namespaces/{namespace}/permissions/{user}')

    def list_namespace_permissions(
        self, namespace: str
    ) -> list[dict[str, str]]:
        """Returns who a namespace is shared with.

        Each permission has a user and an access.
        """
        reply = self.get(f'/namespaces/{namespace}/permissions')
        found: list[dict[str, str]] = reply['permissions']
        return found

    def share_topic(
        self, topic: str, user: str, access: Literal['read', 'write']
    ) -> None:
        """Lets another user use a topic.

        The arguments are like those of share_namespace(). The other user needs
        the full name of the topic.
        """
        self.put(
            f'/topics/{self._full_name(topic)}/permissions/{user}',
            data={'access': access},
        )

    def unshare_topic(self, topic: str, user: str) -> None:
        """Ends a user's permission on a topic."""
        self.delete(f'/topics/{self._full_name(topic)}/permissions/{user}')

    def list_topic_permissions(self, topic: str) -> list[dict[str, str]]:
        """Returns who a topic is shared with.

        Each permission has a user and an access.
        """
        reply = self.get(f'/topics/{self._full_name(topic)}/permissions')
        found: list[dict[str, str]] = reply['permissions']
        return found

    def produce(
        self,
        topic: str,
        value: Any,
        key: Any = None,
        headers: list[tuple[str, bytes]] | None = None,
        partition: int | None = None,
        timestamp_ms: int | None = None,
    ) -> dict[str, int]:
        """Writes a record, and returns its partition and offset.

        The arguments are those of kafka-python's KafkaProducer.send(). A value
        or a key is bytes, or anything that JSON can hold, which excludes NaN.
        A key that is a str is written as text, and not as JSON.

        Kafka keeps a record for at least the retention_ms of its topic, counted
        from its timestamp, which is now by default. Put the time of older data
        into the value.
        """
        record = {
            'value': value,
            'key': key,
            'headers': headers,
            'partition': partition,
            'timestamp_ms': timestamp_ms,
        }
        return self.produce_batch(topic, [record])[0]

    def produce_batch(
        self, topic: str, records: list[dict[str, Any]]
    ) -> list[dict[str, int]]:
        """Writes records, each a dictionary of produce()'s arguments.

        Takes up to 500, and returns the partition and offset of each. If one
        is not valid, none is written. Only a compacted topic may keep others
        when it refuses a record without a key.
        """
        body = {'records': [_to_json(**r) for r in records]}
        reply = self.post(
            f'/topics/{self._full_name(topic)}/records',
            # globus-sdk would report NaN as an error of the network.
            data=json.dumps(body, allow_nan=False),
            headers={'Content-Type': 'application/json'},
        )
        places: list[dict[str, int]] = reply['offsets']
        return places

    def read(
        self,
        topic: str,
        partition: int,
        offset: int | Literal['earliest', 'latest'] = 'earliest',
        timeout_ms: int = 0,
        value_format: Literal['json', 'string', 'binary'] = 'json',
        timestamp_ms: int | None = None,
    ) -> tuple[list[fetcher.ConsumerRecord], int]:
        """Returns records from one partition, and the offset to read next.

        There are up to 500 records, of kafka-python's type. Fields that HTTP
        does not carry are -1 or None. A key is text, or bytes if it is not
        text.

        Args:
            topic: The topic to read.
            partition: The partition to read.
            offset: Where to start. An offset that has expired, or is past the
                end, starts at the earliest record.
            timeout_ms: How long to wait for a first record, up to 10,000.
            value_format: Whether values are JSON, text or bytes. A value that
                does not fit comes back like a key.
            timestamp_ms: Starts at the first record of this time or later, or
                else at the end. It counts only if offset is not a number.
        """
        topic = self._full_name(topic)
        reply = self.get(
            f'/topics/{topic}/partitions/{partition}/records',
            query_params={
                'offset': offset,
                'timeout_ms': timeout_ms,
                'value_format': value_format,
                'timestamp': timestamp_ms,
            },
        )
        records = [_to_record(topic, partition, r) for r in reply['records']]
        return records, reply['next_offset']

    def committed(self, group_id: str, topic: str) -> dict[int, int]:
        """Returns the offset that a group committed in each partition.

        A partition without a commit is not in it.
        """
        reply = self.get(self._offsets_path(group_id, topic))
        return {o['partition']: o['offset'] for o in reply['offsets']}

    def commit(
        self, group_id: str, topic: str, offsets: dict[int, int]
    ) -> None:
        """Commits a group's offset in each of these partitions.

        It is the offset to read next, such as {0: 42} for partition 0.
        """
        body = [{'partition': p, 'offset': o} for p, o in offsets.items()]
        self.post(self._offsets_path(group_id, topic), data={'offsets': body})

    def _offsets_path(self, group_id: str, topic: str) -> str:
        group, topic = self._full_name(group_id), self._full_name(topic)
        return f'/consumer-groups/{group}/offsets/{topic}'

    def delete_user(self) -> None:
        """Deletes the user's topics and namespaces.

        The default namespace stays, empty and shared with nobody.
        """
        for topic in self.list_topics():
            if topic['access'] == 'owner':
                self.delete_topic(topic['name'])
        for namespace in self.list_namespaces():
            if namespace['access'] == 'owner':
                self.delete_namespace(namespace['name'])

    def logout(self) -> None:
        """Ends the Globus sign-in on this machine.

        If Globus no longer accepts it, such as after 6 months without use,
        every call fails. Then call logout(), and Client() to sign in again.

        An open Kafka client goes on for up to 15 minutes. A sign-in with a
        client secret or an authorizer does not end here, but where it came
        from.
        """
        if self._app:
            self._app.logout()


def _to_json(
    value: Any,
    key: Any = None,
    headers: list[tuple[str, bytes]] | None = None,
    partition: int | None = None,
    timestamp_ms: int | None = None,
) -> dict[str, Any]:
    """Returns a record in the JSON of the web service."""
    return {
        'value': _to_data(value),
        'key': None if key is None else _to_data(key, str_type='string'),
        'headers': [
            {'name': n, 'value': base64.b64encode(v).decode()}
            for n, v in headers or []
        ],
        'partition': partition,
        'timestamp': timestamp_ms,
    }


def _to_data(data: Any, str_type: str = 'json') -> dict[str, Any]:
    """Returns a key or a value in JSON. A str gets the type str_type."""
    if isinstance(data, bytes):
        return {'type': 'binary', 'data': base64.b64encode(data).decode()}
    return {'type': str_type if isinstance(data, str) else 'json', 'data': data}


def _to_record(
    topic: str, partition: int, record: dict[str, Any]
) -> fetcher.ConsumerRecord:
    """Returns a record of the web service as one of kafka-python."""
    return fetcher.ConsumerRecord(
        topic=topic,
        partition=partition,
        leader_epoch=-1,
        offset=record['offset'],
        timestamp=record['timestamp'],
        timestamp_type=None,
        key=_from_data(record['key']),
        value=_from_data(record['value']),
        headers=[
            (h['name'], base64.b64decode(h['value'])) for h in record['headers']
        ],
        checksum=None,
        serialized_key_size=-1,
        serialized_value_size=-1,
        serialized_header_size=-1,
    )


def _from_data(data: dict[str, Any] | None) -> Any:
    if data is None:
        return None
    if data['type'] == 'binary':
        return base64.b64decode(data['data'])
    return data['data']
