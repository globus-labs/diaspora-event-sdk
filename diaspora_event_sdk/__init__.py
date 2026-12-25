"""The Python SDK of Octopus, the Diaspora project's event fabric."""

from diaspora_event_sdk.sdk.auth.globus_app import get_globus_app
from diaspora_event_sdk.sdk.client import Client, WebAPIError
from diaspora_event_sdk.sdk.kafka_client import KafkaConsumer, KafkaProducer
from diaspora_event_sdk.version import __version__

__all__ = [
    'Client',
    'KafkaConsumer',
    'KafkaProducer',
    'WebAPIError',
    '__version__',
    'get_globus_app',
]
