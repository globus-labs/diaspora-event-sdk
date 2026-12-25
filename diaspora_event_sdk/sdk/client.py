"""The Client, which calls the web service of Octopus."""

import base64
import os
from typing import Any, ClassVar, Literal

import globus_sdk
import globus_sdk.transport
from globus_sdk.transport import default_retry_checks
from kafka.consumer import fetcher

from diaspora_event_sdk.sdk.auth import globus_app

_URL = (
    'https://diaspora-web-service.qpp943wkvr7b2.us-east-1'
    '.cs.amazonlightsail.com'
)
_SERVICE_ID = '2b9d2f5c-fa32-45b5-875b-b24cd343b917'  # in Globus
_SCOPE = f'https://auth.globus.org/scopes/{_SERVICE_ID}/action_all'


class WebAPIError(globus_sdk.GlobusAPIError):
    """A call that the web service refused, or could not finish.

    Attributes:
        http_status: The HTTP status, such as 404.
        code: The code of the error, such as 'NOT_FOUND', or None if the reply
            does not come from Octopus.
        message: The sentence that explains the error.
    """

    message: str | None  # a property of the base class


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

    The first Client on a machine prints a link to sign in. Later ones find
    that sign-in, until logout() ends it.

        client = Client()
        client.create_topic('readings')
        client.produce('readings', {'t': 21.5})
        records, next_offset = client.read('readings', partition=0)

    A topic or a group goes by its full name, such as
    'ns-456789abcdef.readings'. A name with no namespace is in the user's
    default one, so 'readings' is enough there.

    A call that fails raises WebAPIError, and is not repeated. A failed
    produce() may have written its records.

    Attributes:
        namespace: The user's default namespace, such as 'ns-456789abcdef'.
        subject_openid: The user's Globus identity ID. Others need it to share
            a topic with this user.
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

        Args:
            app: An app of globus-sdk to sign in with.
            authorizer: An authorizer of globus-sdk to use in place of an app.
        """
        if not app and not authorizer:
            app = globus_app.get_globus_app()
        url = os.environ.get('DIASPORA_SDK_URL', _URL) + '/api/v4'
        if isinstance(app, globus_sdk.ClientApp) and not authorizer:
            # A program. Its ID as a Globus client is also its ID as a user.
            login = _ProgramAuthorizer(app._login_client, _SCOPE)
            super().__init__(base_url=url, authorizer=login)
            self.subject_openid = str(app.client_id)
        else:
            super().__init__(base_url=url, app=app, authorizer=authorizer)
            globus = globus_sdk.AuthClient(app=app, authorizer=authorizer)
            self.subject_openid = globus.userinfo()['sub']
        self.namespace = 'ns-' + self.subject_openid.replace('-', '')[-12:]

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

        Only a Kafka client from outside the SDK needs this. The key ends by
        itself after 15 minutes.

        Returns:
            A dictionary with access_key, secret_key, session_token, expires_at
            in seconds since 1970, and bootstrap_servers.
        """
        key: dict[str, Any] = self.post('/key').data
        return key

    def list_namespaces(self) -> list[dict[str, str]]:
        """Returns the namespaces that the user may use.

        Returns:
            The name and the access of each: 'read', 'write' or 'owner'.
        """
        found: list[dict[str, str]] = self.get('/namespaces')['namespaces']
        return found

    def create_namespace(self, namespace: str) -> None:
        """Creates a namespace, unless it exists.

        Args:
            namespace: 3 to 32 lowercase letters, digits or '-'.
        """
        self.put(f'/namespaces/{namespace}')

    def delete_namespace(self, namespace: str) -> None:
        """Deletes an empty namespace, with its permissions.

        The default namespace stays, and only loses its permissions.
        """
        self.delete(f'/namespaces/{namespace}')

    def list_topics(self) -> list[dict[str, Any]]:
        """Returns the topics that the user may use.

        Returns:
            The name, num_partitions and access of each. The access is 'read',
            'write' or 'owner'.
        """
        found: list[dict[str, Any]] = self.get('/topics')['topics']
        return found

    def create_topic(
        self, topic: str, num_partitions: int | None = None
    ) -> None:
        """Creates a topic, or adds partitions to it.

        Args:
            topic: The name of the topic.
            num_partitions: How many partitions it gets. Without a number, a new
                topic gets one, and an existing topic stays as it is. A topic
                cannot lose partitions.
        """
        self.put(
            f'/topics/{self._full_name(topic)}',
            data={'num_partitions': num_partitions},
        )

    def describe_topic(self, topic: str) -> list[dict[str, int]]:
        """Returns the offsets and the number of records in each partition.

        Returns:
            The partition, earliest, latest and num_records of each. The next
            record gets the offset latest.
        """
        reply = self.get(f'/topics/{self._full_name(topic)}')
        found: list[dict[str, int]] = reply['partitions']
        return found

    def delete_topic(self, topic: str) -> None:
        """Deletes a topic, with its records and permissions."""
        self.delete(f'/topics/{self._full_name(topic)}')

    def reset_topic(self, topic: str) -> None:
        """Deletes a topic, and creates it with the default settings.

        If only the second step fails, call create_topic(). Close the topic's
        Kafka clients first, or they may skip or lose new records.
        """
        self.delete_topic(topic)
        self.create_topic(topic)

    def share_namespace(
        self, namespace: str, user: str, access: Literal['read', 'write']
    ) -> None:
        """Lets another user use every topic in a namespace.

        Args:
            namespace: The name of the namespace.
            user: The Globus identity ID of the other user, which is their
                client.subject_openid.
            access: What they may do. 'write' includes 'read'.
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

        Returns:
            The user and the access of each permission.
        """
        reply = self.get(f'/namespaces/{namespace}/permissions')
        found: list[dict[str, str]] = reply['permissions']
        return found

    def share_topic(
        self, topic: str, user: str, access: Literal['read', 'write']
    ) -> None:
        """Lets another user use a topic.

        Args:
            topic: The name of the topic. The other user needs its full name.
            user: The Globus identity ID of the other user, which is their
                client.subject_openid.
            access: What they may do. 'write' includes 'read'.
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

        Returns:
            The user and the access of each permission.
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

        The arguments are those of kafka-python's KafkaProducer.send().

        Args:
            topic: The name of the topic.
            value: Bytes, or anything that JSON can hold. NaN is not JSON, so
                use None.
            key: Text, bytes, or anything else that JSON can hold. Records with
                the same key go to the same partition.
            headers: Names with values.
            partition: Where the record goes. By default the key decides.
            timestamp_ms: The time of the record in milliseconds since 1970, by
                default now. Kafka deletes records by this time.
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

        If one of them is not valid, none is written.

        Args:
            topic: The name of the topic.
            records: Up to 500, such as [{'value': 1}, {'value': 2}].

        Returns:
            The partition and offset of each record.
        """
        reply = self.post(
            f'/topics/{self._full_name(topic)}/records',
            data={'records': [_to_json(**r) for r in records]},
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
    ) -> tuple[list[fetcher.ConsumerRecord], int]:
        """Returns records from one partition, and the offset to read next.

        Args:
            topic: The name of the topic.
            partition: The number of the partition, from 0.
            offset: Where to start. A read from an offset that Kafka no longer
                has, or does not have yet, starts at the earliest one.
            timeout_ms: How long to wait if there is no record yet, up to
                10,000.
            value_format: How values come back: 'json' as Python values,
                'string' as text and 'binary' as bytes. A value that does not
                fit comes back as text, or as bytes if it is not text. So does
                every key.

        Returns:
            Up to 500 of kafka-python's ConsumerRecord, and the offset for the
            next call. Fields that HTTP does not carry are -1 or None.
        """
        topic = self._full_name(topic)
        reply = self.get(
            f'/topics/{topic}/partitions/{partition}/records',
            query_params={
                'offset': offset,
                'timeout_ms': timeout_ms,
                'value_format': value_format,
            },
        )
        records = [_to_record(topic, partition, r) for r in reply['records']]
        return records, reply['next_offset']

    def committed(self, group_id: str, topic: str) -> dict[int, int]:
        """Returns the offset that a group committed in each partition.

        A partition with no commit is not there.
        """
        reply = self.get(self._offsets_path(group_id, topic))
        return {o['partition']: o['offset'] for o in reply['offsets']}

    def commit(
        self, group_id: str, topic: str, offsets: dict[int, int]
    ) -> None:
        """Commits a group's offset in each of these partitions.

        Args:
            group_id: The name of the group.
            topic: The name of the topic.
            offsets: The offset to read next in each partition, such as {0: 42}.
        """
        body = [{'partition': p, 'offset': o} for p, o in offsets.items()]
        self.post(self._offsets_path(group_id, topic), data={'offsets': body})

    def _offsets_path(self, group_id: str, topic: str) -> str:
        group, topic = self._full_name(group_id), self._full_name(topic)
        return f'/consumer-groups/{group}/offsets/{topic}'

    def delete_user(self) -> None:
        """Deletes the user's topics and namespaces, with their permissions.

        The default namespace stays, empty and shared with nobody. So do the
        sign-in, and what other users share with this one.
        """
        for topic in self.list_topics():
            if topic['access'] == 'owner':
                self.delete_topic(topic['name'])
        for namespace in self.list_namespaces():
            if namespace['access'] == 'owner':
                self.delete_namespace(namespace['name'])

    def logout(self) -> None:
        """Ends the Globus sign-in on this machine.

        An open Kafka client goes on until its access key ends, for up to 15
        minutes. A sign-in with a client secret or an authorizer does not end
        here, but where it came from.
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
        'key': None if key is None else _to_data(key, text='string'),
        'headers': [
            {'name': n, 'value': base64.b64encode(v).decode()}
            for n, v in headers or []
        ],
        'partition': partition,
        'timestamp': timestamp_ms,
    }


def _to_data(data: Any, text: str = 'json') -> dict[str, Any]:
    """Returns a key or a value in JSON, with the type to use for a str."""
    if isinstance(data, bytes):
        return {'type': 'binary', 'data': base64.b64encode(data).decode()}
    return {'type': text if isinstance(data, str) else 'json', 'data': data}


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
