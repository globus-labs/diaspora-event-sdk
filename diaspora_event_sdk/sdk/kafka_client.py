"""kafka-python's clients, signed in to Octopus."""

import base64
import json
import time
import urllib.parse
from collections.abc import Callable
from typing import Any

import globus_sdk
import kafka
import kafka.serializer.json
from kafka.net.sasl import msk, oauth

from diaspora_event_sdk.sdk import client

_REGION = 'us-east-1'
_HOST = f'kafka.{_REGION}.amazonaws.com'

# kafka-python signs in again when 5% to 15% of the 15 minutes are left. The
# key of that sign-in has to be a new one.
_RENEW_SECONDS = 300


class _TokenProvider(oauth.AbstractTokenProvider):
    """Signs a Kafka client in, with an access key that it keeps renewing."""

    def __init__(self, create_key: Callable[[], dict[str, Any]]) -> None:
        self._create_key = create_key
        self.key = create_key()

    def token(self) -> str:
        """Returns a token for one sign-in. kafka-python asks for each."""
        if self.key['expires_at'] - time.time() < _RENEW_SECONDS:
            try:
                self.key = self._create_key()
            except globus_sdk.GlobusError:
                if self.key['expires_at'] <= time.time():
                    time.sleep(1)  # since kafka-python asks again at once
                    raise
        return _msk_token(self.key)


def _msk_token(key: dict[str, Any]) -> str:
    """Returns a token for Amazon MSK: a signed URL, in base64."""
    signer = msk.AwsMskIamClient(
        _HOST,
        key['access_key'],
        key['secret_key'],
        _REGION,
        key['session_token'],
    )
    signed = json.loads(signer.first_message())
    names = [
        'Action',
        'X-Amz-Algorithm',
        'X-Amz-Credential',
        'X-Amz-Date',
        'X-Amz-Expires',
        'X-Amz-Security-Token',
        'X-Amz-SignedHeaders',
        'X-Amz-Signature',
    ]
    query = urllib.parse.urlencode({n: signed[n.lower()] for n in names})
    url = f'https://{_HOST}/?{query}&User-Agent=diaspora-event-sdk'
    return base64.urlsafe_b64encode(url.encode()).decode().rstrip('=')


def _sign_in_config() -> dict[str, Any]:
    """Returns the arguments that sign a client of kafka-python in."""
    service = client.Client()
    provider = _TokenProvider(service.create_key)
    # kafka-python waits for each new key. A consumer that is silent for 45
    # seconds loses its place in the group, and globus-sdk would wait for 60.
    service.transport.http_timeout = 10
    return {
        'bootstrap_servers': provider.key['bootstrap_servers'],
        'security_protocol': 'SASL_SSL',
        'sasl_mechanism': 'OAUTHBEARER',
        'sasl_oauth_token_provider': provider,
    }


class KafkaProducer(kafka.KafkaProducer):
    """kafka-python's KafkaProducer, signed in as the user of Client().

    It takes the same arguments, and has the same methods. Values are written
    as JSON, unless you pass a value_serializer. With value_serializer=None,
    they are bytes. Topics go by their full names:

        with KafkaProducer() as producer:
            producer.send('ns-456789abcdef.readings', {'t': 21.5})

    Make it in the process that uses it, since it does not survive a fork.
    """

    # Without it, a failed sign-in also prints an AttributeError. kafka-python
    # closes the producer even then, and close() reads its config.
    config = kafka.KafkaProducer.DEFAULT_CONFIG

    def __init__(self, **configs: Any) -> None:
        defaults = _sign_in_config()
        defaults['value_serializer'] = kafka.serializer.json.JsonSerializer()
        super().__init__(**defaults | configs)  # type: ignore[no-untyped-call]


class KafkaConsumer(kafka.KafkaConsumer):
    """kafka-python's KafkaConsumer, signed in as the user of Client().

    It takes the same arguments, and has the same methods. Topics and groups go
    by their full names:

        with KafkaConsumer(
            'ns-456789abcdef.readings',
            group_id='ns-456789abcdef.workers',
            auto_offset_reset='earliest',
        ) as consumer:
            for record in consumer:
                print(json.loads(record.value))

    Make it in the process that uses it, since it does not survive a fork.
    """

    def __init__(self, *topics: str, **configs: Any) -> None:
        super().__init__(*topics, **_sign_in_config() | configs)  # type: ignore[no-untyped-call]
