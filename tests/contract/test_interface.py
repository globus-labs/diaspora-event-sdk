"""The public names of the SDK, and their arguments."""

import inspect
import sys
from typing import Any

import globus_sdk
import kafka
import pytest

import diaspora_event_sdk
from diaspora_event_sdk.sdk import kafka_client
from diaspora_event_sdk.sdk.auth import globus_app
from tests.contract import interface


def _arguments(of: Any) -> dict[str, list[tuple[str, Any, Any]]]:
    """Returns the name, kind and default of each method's arguments."""
    return {
        name: [
            (p.name, p.kind, p.default)
            for p in inspect.signature(method).parameters.values()
        ]
        for name, method in vars(of).items()
        if inspect.isfunction(method)
        and (name == '__init__' or not name.startswith('_'))
    }


def test_client_has_these_methods() -> None:
    fixed = _arguments(interface.Client)
    found = _arguments(diaspora_event_sdk.Client)
    if sys.version_info < (3, 11):  # where a Protocol loses its __init__
        del fixed['__init__'], found['__init__']
    assert found == fixed


def test_client_satisfies_the_interface(
    alice: diaspora_event_sdk.Client,
) -> None:
    client: interface.Client = alice  # mypy checks the types
    assert client.namespace == 'ns-' + client.subject_openid[-12:]


def test_error(alice: diaspora_event_sdk.Client) -> None:
    with pytest.raises(diaspora_event_sdk.WebAPIError) as raised:
        alice.describe_topic('none')
    error: interface.WebAPIError = raised.value
    assert isinstance(error, globus_sdk.GlobusAPIError)
    assert (error.http_status, error.code) == (404, 'NOT_FOUND')
    assert error.message


def test_kafka_clients_are_those_of_kafka_python() -> None:
    producer = diaspora_event_sdk.KafkaProducer
    consumer = diaspora_event_sdk.KafkaConsumer
    assert issubclass(producer, kafka.KafkaProducer)
    assert issubclass(consumer, kafka.KafkaConsumer)


def test_paths_that_other_projects_import() -> None:
    assert kafka_client.KafkaProducer is diaspora_event_sdk.KafkaProducer
    assert kafka_client.KafkaConsumer is diaspora_event_sdk.KafkaConsumer
    assert globus_app.get_globus_app is diaspora_event_sdk.get_globus_app
