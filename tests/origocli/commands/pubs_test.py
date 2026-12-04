import time

import pytest

from conftest import set_argv
from okdata.cli.commands.pubs import pubs


@pytest.fixture
def oslo_time(monkeypatch):
    monkeypatch.setenv("TZ", "Europe/Oslo")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


def make_cmd(mocker, *args):
    set_argv("pubs", *args)
    cmd = pubs.PubsCommand()
    mocker.patch.object(cmd, "pubs_client")
    mocker.patch.object(cmd, "providers_client")
    mocker.patch.object(cmd, "scopes_client")
    mocker.patch.object(pubs, "create_client_wizard")
    mocker.patch.object(pubs, "confirm_to_continue")
    pubs.create_client_wizard.return_value = {
        "team_id": "e38a9617-4f1d-4f1c-898c-ead94eb54184",
        "client_type_id": "maskinporten",
        "provider_id": "freg",
        "integration": "testing",
        "scopes": ["folkeregister:deling/offentligmedhjemmel"],
        "org": "dig",
        "env": "test",
    }
    return cmd


def printed(mock_print):
    return "\n".join(call.args[0] for call in mock_print.call_args_list)


@pytest.mark.parametrize("extra", [{}, {"keys_allowed_from": None}])
def test_create_client(mocker, mock_print, extra):
    cmd = make_cmd(mocker, "create-client")
    cmd.pubs_client.create_maskinporten_client.return_value = {
        "client_name": "DIG - okdata-team1-freg-testing - test",
        **extra,
    }

    cmd.handler()

    out = printed(mock_print)
    assert "Created a new client 'DIG - okdata-team1-freg-testing - test'" in out
    assert "You may now go ahead and create a key" in out
    assert "pre-approved" not in out


def test_create_client_without_pre_approval(mocker, mock_print, oslo_time):
    cmd = make_cmd(mocker, "create-client")
    cmd.pubs_client.create_maskinporten_client.return_value = {
        "client_name": "DIG - okdata-team1-freg-testing - test",
        "keys_allowed_from": "2026-11-25T09:00:00+00:00",
    }

    cmd.handler()

    out = printed(mock_print)
    assert "Created a new client 'DIG - okdata-team1-freg-testing - test'" in out
    assert "keys can't be created for it\nuntil 2026-11-25 10:00." in out
    assert "You may now go ahead and create a key" not in out
