"""Who a program signs in as."""

import os

import globus_sdk
import pytest

import diaspora_event_sdk


def test_client_secret_signs_a_program_in() -> None:
    client = diaspora_event_sdk.Client()
    assert client.subject_openid == os.environ['DIASPORA_SDK_CLIENT_ID']
    client.create_topic('readings')
    client.logout()


def test_app_from_globus_sdk() -> None:
    app = diaspora_event_sdk.get_globus_app()
    client = diaspora_event_sdk.Client(app=app)
    assert client.subject_openid == app.client_id


def test_app_and_authorizer_exclude_each_other() -> None:
    with pytest.raises(globus_sdk.GlobusSDKUsageError):
        diaspora_event_sdk.Client(
            app=diaspora_event_sdk.get_globus_app(),
            authorizer=globus_sdk.AccessTokenAuthorizer('token'),
        )


def test_token_that_has_expired() -> None:
    expired = globus_sdk.AccessTokenAuthorizer('expired')
    with pytest.raises(globus_sdk.GlobusAPIError) as error:
        diaspora_event_sdk.Client(authorizer=expired).list_topics()
    assert error.value.http_status == 401
