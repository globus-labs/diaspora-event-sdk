"""The SDK's fixed interface.

Haochen changes this file. Agents write the code behind it.
"""

from __future__ import annotations

from typing import Any, Literal, Protocol

import globus_sdk
from kafka.consumer import fetcher


class WebAPIError(Protocol):
    """A call that failed. It is a globus_sdk.GlobusAPIError.

    Attributes:
        http_status: The HTTP status.
        code: The code of the error, or None if no route has answered.
    """

    http_status: int
    code: str | None

    @property
    def message(self) -> str | None:
        """The sentence that explains the error."""


class Client(Protocol):
    """Calls the web service as the user who is signed in with Globus.

    Creating a Client signs the user in, and logout() signs them out.

    A topic or a group goes by its full name, such as
    'ns-456789abcdef.readings'. A name with no namespace is in the user's
    default one.
    """

    def __init__(
        self,
        *,
        app: globus_sdk.GlobusApp | None = None,
        authorizer: globus_sdk.authorizers.GlobusAuthorizer | None = None,
    ) -> None:
        """Signs in, by default as the user of get_globus_app()."""

    @property
    def namespace(self) -> str:
        """The user's default namespace."""

    @property
    def subject_openid(self) -> str:
        """The user's Globus identity ID."""

    def create_key(self) -> dict[str, Any]:
        """Returns a new access key, and the addresses of Kafka."""

    def list_namespaces(self) -> list[dict[str, str]]:
        """Returns the namespaces that the user may use."""

    def create_namespace(self, namespace: str) -> None:
        """Creates a namespace, unless it exists."""

    def delete_namespace(self, namespace: str) -> None:
        """Deletes an empty namespace."""

    def list_topics(self) -> list[dict[str, Any]]:
        """Returns the topics that the user may use."""

    def create_topic(
        self,
        topic: str,
        num_partitions: int | None = None,
        retention_ms: int | None = None,
        cleanup_policy: Literal['delete', 'compact'] | None = None,
    ) -> None:
        """Creates a topic, or changes its partitions and settings."""

    def describe_topic(self, topic: str) -> list[dict[str, int]]:
        """Returns the offsets and the number of records in each partition."""

    def delete_topic(self, topic: str) -> None:
        """Deletes a topic, with its records and permissions."""

    def reset_topic(self, topic: str) -> None:
        """Deletes a topic, and creates it with the default settings.

        If only the second step fails, call create_topic().
        """

    def share_namespace(
        self, namespace: str, user: str, access: Literal['read', 'write']
    ) -> None:
        """Lets another user use every topic in a namespace."""

    def unshare_namespace(self, namespace: str, user: str) -> None:
        """Ends a user's permission on a namespace."""

    def list_namespace_permissions(
        self, namespace: str
    ) -> list[dict[str, str]]:
        """Returns who a namespace is shared with."""

    def share_topic(
        self, topic: str, user: str, access: Literal['read', 'write']
    ) -> None:
        """Lets another user use a topic."""

    def unshare_topic(self, topic: str, user: str) -> None:
        """Ends a user's permission on a topic."""

    def list_topic_permissions(self, topic: str) -> list[dict[str, str]]:
        """Returns who a topic is shared with."""

    def produce(
        self,
        topic: str,
        value: Any,
        key: Any = None,
        headers: list[tuple[str, bytes]] | None = None,
        partition: int | None = None,
        timestamp_ms: int | None = None,
    ) -> dict[str, int]:
        """Writes a record, and returns its partition and offset."""

    def produce_batch(
        self, topic: str, records: list[dict[str, Any]]
    ) -> list[dict[str, int]]:
        """Writes records, each a dictionary of produce()'s arguments."""

    def read(
        self,
        topic: str,
        partition: int,
        offset: int | Literal['earliest', 'latest'] = 'earliest',
        timeout_ms: int = 0,
        value_format: Literal['json', 'string', 'binary'] = 'json',
        timestamp_ms: int | None = None,
    ) -> tuple[list[fetcher.ConsumerRecord], int]:
        """Returns records from one partition, and the offset to read next."""

    def committed(self, group_id: str, topic: str) -> dict[int, int]:
        """Returns the offset that a group committed in each partition."""

    def commit(
        self, group_id: str, topic: str, offsets: dict[int, int]
    ) -> None:
        """Commits a group's offset in each of these partitions."""

    def delete_user(self) -> None:
        """Deletes the user's topics and namespaces."""

    def logout(self) -> None:
        """Ends the Globus sign-in on this machine."""
