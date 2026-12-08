import json
import sys

import pytest
from okdata.sdk import SDK
from okdata.sdk.exceptions import ApiAuthenticateError
from requests.exceptions import ConnectTimeout, ReadTimeout
from requests.models import Request, Response

from okdata.cli.__main__ import get_command_class, main
from okdata.cli.command import _format_error_message
from okdata.cli.commands.pubs import PubsCommand

bad_request_response_body = {
    "message": "Validation error",
    "errors": ["wtf you trying to do?"],
}
timeout_url = "https://example.org/clients"


def test_get_command_class():
    cmd = get_command_class(["okdata", "pubs"])
    assert cmd is PubsCommand

    cmd = get_command_class(["okdata", "pubs", "list-clients"])
    assert cmd is PubsCommand

    cmd = get_command_class(["okdata", "pubs", "list-clients", "--format=json"])
    assert cmd is PubsCommand


def test_main_http_error(raise_http_error, capsys):
    sys.argv = ["okdata", "pubs", "list-clients"]
    main()
    expected_output = _format_error_message(
        bad_request_response_body["message"], bad_request_response_body["errors"]
    )
    assert capsys.readouterr().out.strip("\n") == expected_output.strip("\n")


def test_main_auth_error(auth_failed, capsys):
    sys.argv = ["okdata", "pubs", "list-clients"]
    main()
    captured = capsys.readouterr().out.strip("\n")
    assert "An error occurred (ApiAuthenticateError)" in captured


def test_main_connect_timeout(raise_timeout, capsys):
    raise_timeout(ConnectTimeout)
    sys.argv = ["okdata", "pubs", "create-client"]
    main()
    captured = capsys.readouterr().out
    assert f"Connection to '{timeout_url}' timed out" in captured
    assert "Please try again" in captured


def test_main_read_timeout(raise_timeout, capsys):
    raise_timeout(ReadTimeout)
    sys.argv = ["okdata", "pubs", "create-client"]
    main()
    captured = capsys.readouterr().out
    assert f"The request to '{timeout_url}' timed out" in captured
    assert "Please try again" not in captured


@pytest.fixture()
def raise_timeout(monkeypatch):
    def _raise_timeout(exception_class):
        def timeout(self):
            raise exception_class(request=Request("POST", timeout_url))

        monkeypatch.setattr(PubsCommand, "create_client", timeout)

    # Never log in for real.
    monkeypatch.setattr(SDK, "login", lambda self: None)
    return _raise_timeout


@pytest.fixture()
def raise_http_error(monkeypatch):
    def bad_request(self):
        bad_request_response = Response()
        bad_request_response.status_code = 400
        bad_request_response._content = bytes(
            f"{json.dumps(bad_request_response_body)}", "utf-8"
        )
        bad_request_response.raise_for_status()

    monkeypatch.setattr(PubsCommand, "list_clients", bad_request)


@pytest.fixture()
def auth_failed(monkeypatch):
    def auth_error(self):
        raise ApiAuthenticateError

    monkeypatch.setattr(SDK, "login", auth_error)
