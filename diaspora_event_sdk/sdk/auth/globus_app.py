"""Who Client() signs in as."""

import os
import pathlib
import threading
from collections.abc import Mapping

import globus_sdk
import globus_sdk.token_storage

_CLIENT_ID = 'c5d4fab4-7f0d-422e-b0c8-5c74329b52fe'  # the SDK's own


class _Storage(globus_sdk.token_storage.SQLiteTokenStorage):
    """Lets several threads renew their token at the same time.

    They share one connection to the database. Without the lock, one thread
    could end the transaction of another.
    """

    _lock = threading.Lock()

    def get_token_data_by_resource_server(
        self,
    ) -> dict[str, globus_sdk.token_storage.TokenStorageData]:
        with self._lock:
            return super().get_token_data_by_resource_server()

    def store_token_data_by_resource_server(
        self, tokens: Mapping[str, globus_sdk.token_storage.TokenStorageData]
    ) -> None:
        with self._lock:
            super().store_token_data_by_resource_server(tokens)


def get_globus_app() -> globus_sdk.GlobusApp:
    """Returns the app of globus-sdk that Client() signs in with.

    A person signs in through a link, once. The login is stored for later
    programs, in ~/.diaspora or in the folder that DIASPORA_USER_DIR names.

    A program signs itself in if DIASPORA_SDK_CLIENT_ID and
    DIASPORA_SDK_CLIENT_SECRET are set, to the ID and the secret of a Globus
    client. It is then a user of its own, and not the person who runs it.
    """
    name = 'diaspora-event-sdk'  # which the sign-in page of Globus shows
    client_secret = os.environ.get('DIASPORA_SDK_CLIENT_SECRET')
    if client_secret:
        return globus_sdk.ClientApp(
            name,
            client_id=os.environ['DIASPORA_SDK_CLIENT_ID'],
            client_secret=client_secret,
            config=globus_sdk.GlobusAppConfig(token_storage='memory'),
        )
    folder = pathlib.Path(
        os.environ.get('DIASPORA_USER_DIR') or pathlib.Path.home() / '.diaspora'
    )
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    storage = _Storage(
        folder / 'storage.db',
        namespace='user/production',  # as in older releases
        # A Kafka client renews its access key in a thread of its own.
        connect_params={'check_same_thread': False},
    )
    return globus_sdk.UserApp(
        name,
        client_id=_CLIENT_ID,
        config=globus_sdk.GlobusAppConfig(
            token_storage=storage, request_refresh_tokens=True
        ),
    )
