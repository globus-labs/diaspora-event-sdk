"""The Python SDK of Octopus, the Diaspora project's event fabric."""

from diaspora_event_sdk.sdk.auth.globus_app import get_globus_app
from diaspora_event_sdk.sdk.client import Client, WebAPIError

__all__ = ['Client', 'WebAPIError', 'get_globus_app']
