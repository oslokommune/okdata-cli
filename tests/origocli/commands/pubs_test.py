import time

import pytest

from conftest import set_argv
from okdata.cli.commands.pubs import pubs, wizards
from okdata.cli.commands.pubs.questions import (
    NoClientsError,
    q_client,
    q_client_attribute,
    q_uris,
)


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


@pytest.fixture
def idporten_client():
    return {
        "id": "1a7a504d-bb4c-239d-1469-61e220c3bcb6",
        "name": "Oslo kommune - Testing - test",
        "integration_type": "idporten",
        "frontchannel_logout_uri": "https://example.org/logout",
        "redirect_uris": ["https://example.org/callback", "https://example.org/old"],
        "post_logout_redirect_uris": ["https://example.org/"],
    }


@pytest.mark.parametrize(
    "attribute,remove,add,change,changes",
    [
        (
            "redirect_uris",
            ["https://example.org/old"],
            ["https://example.org/new"],
            "  - https://example.org/old\n  + https://example.org/new\n",
            {
                "redirect_uris": {
                    "add": ["https://example.org/new"],
                    "remove": ["https://example.org/old"],
                }
            },
        ),
        (
            "frontchannel_logout_uri",
            ["https://example.org/logout"],
            ["https://example.org/signout"],
            "  - https://example.org/logout\n  + https://example.org/signout\n",
            {"frontchannel_logout_uri": "https://example.org/signout"},
        ),
    ],
)
def test_edit_client(
    mocker, mock_print, idporten_client, attribute, remove, add, change, changes
):
    cmd = make_cmd(mocker, "edit-client")
    mocker.patch.object(pubs, "edit_client_wizard").return_value = {
        "org": "dig",
        "env": "test",
        "client": idporten_client,
        "attribute": attribute,
        "remove": remove,
        "add": add,
    }
    cmd.pubs_client.update_client.return_value = {
        "redirect_uris": ["https://example.org/callback", "https://example.org/new"],
        "post_logout_redirect_uris": ["https://example.org/"],
    }

    cmd.handler()

    pubs.confirm_to_continue.assert_called_once_with(
        "Will update {} for client 'Oslo kommune - Testing - test' [test], "
        "removing (-) and adding (+):\n\n{}".format(
            pubs.client_attributes[attribute], change
        )
    )
    cmd.pubs_client.update_client.assert_called_once_with(
        "dig", "test", "1a7a504d-bb4c-239d-1469-61e220c3bcb6", changes
    )
    assert printed(mock_print).endswith(
        "Done! The client now has:\n\n"
        "  Redirect URIs: https://example.org/callback, https://example.org/new\n"
        "  Post logout redirect URIs: https://example.org/\n"
        "  Frontchannel logout URI: <unset>"
    )


def test_edit_client_nothing_to_update(mocker, mock_print, idporten_client):
    cmd = make_cmd(mocker, "edit-client")
    mocker.patch.object(pubs, "edit_client_wizard").return_value = {
        "org": "dig",
        "env": "test",
        "client": idporten_client,
        "attribute": "redirect_uris",
        "remove": [],
        "add": [],
    }

    cmd.handler()

    assert printed(mock_print) == "Nothing to update."
    pubs.confirm_to_continue.assert_not_called()
    cmd.pubs_client.update_client.assert_not_called()


def test_edit_client_no_clients(mocker, mock_print):
    cmd = make_cmd(mocker, "edit-client")
    mocker.patch.object(pubs, "edit_client_wizard", side_effect=NoClientsError)

    cmd.handler()

    assert printed(mock_print) == "No ID-porten clients in the given environment."
    cmd.pubs_client.update_client.assert_not_called()


@pytest.mark.parametrize(
    "answers,remove,add",
    [
        # Nothing is changed.
        (
            {
                "attribute": "redirect_uris",
                "uris": ["https://example.org/callback", "https://example.org/old"],
            },
            [],
            [],
        ),
        (
            {
                "attribute": "frontchannel_logout_uri",
                "uri": "https://example.org/logout",
            },
            [],
            [],
        ),
        (
            {
                "attribute": "redirect_uris",
                "uris": ["https://example.org/new", "https://example.org/callback"],
            },
            ["https://example.org/old"],
            ["https://example.org/new"],
        ),
        (
            {
                "attribute": "post_logout_redirect_uris",
                "uris": ["https://example.org/", "https://example.org/bye"],
            },
            [],
            ["https://example.org/bye"],
        ),
        (
            {
                "attribute": "frontchannel_logout_uri",
                "uri": "https://example.org/signout",
            },
            ["https://example.org/logout"],
            ["https://example.org/signout"],
        ),
    ],
)
def test_edit_client_wizard(mocker, idporten_client, answers, remove, add):
    mocker.patch.object(
        wizards,
        "run_questionnaire",
        return_value={
            "org": "dig",
            "env": "test",
            "client": idporten_client,
            **answers,
        },
    )

    assert wizards.edit_client_wizard(mocker.Mock()) == {
        "org": "dig",
        "env": "test",
        "client": idporten_client,
        "attribute": answers["attribute"],
        "remove": remove,
        "add": add,
    }


@pytest.mark.parametrize(
    "answers,add",
    [
        (
            {"attribute": "redirect_uris", "uris": ["https://example.org/cb"]},
            ["https://example.org/cb"],
        ),
        (
            {
                "attribute": "frontchannel_logout_uri",
                "uri": "https://example.org/logout",
            },
            ["https://example.org/logout"],
        ),
    ],
)
def test_edit_client_wizard_unset_attribute(mocker, answers, add):
    client = {"id": "abc", "name": "Oslo kommune - Testing - test"}
    mocker.patch.object(
        wizards,
        "run_questionnaire",
        return_value={"org": "dig", "env": "test", "client": client, **answers},
    )
    result = wizards.edit_client_wizard(mocker.Mock())

    assert result["remove"] == []
    assert result["add"] == add


def test_q_uris_default(idporten_client):
    question = q_uris()
    answers = {"client": idporten_client, "attribute": "redirect_uris"}
    default = question["default"](answers)

    assert default == "https://example.org/callback, https://example.org/old"
    # The URIs must come out as they went in when the user leaves them alone.
    assert question["filter"](default) == idporten_client["redirect_uris"]
    assert question["default"]({"client": {}, "attribute": "redirect_uris"}) == ""


def test_q_client_attribute(idporten_client):
    client = {**idporten_client, "frontchannel_logout_uri": None}
    choices = q_client_attribute()["choices"]({"client": client})

    assert [(c.title, c.value) for c in choices] == [
        (
            "Redirect URIs: https://example.org/callback, https://example.org/old",
            "redirect_uris",
        ),
        (
            "Post logout redirect URIs: https://example.org/",
            "post_logout_redirect_uris",
        ),
        ("Frontchannel logout URI: <unset>", "frontchannel_logout_uri"),
    ]


def test_q_client_by_type(mocker):
    pubs_client = mocker.Mock()
    pubs_client.get_clients.return_value = [
        {"client_id": "a", "client_name": "A", "integration_type": "maskinporten"},
        {
            "client_id": "b",
            "client_name": "B",
            "integration_type": "idporten",
            "redirect_uris": ["https://example.org/callback"],
        },
    ]
    choices = q_client(pubs_client, client_type="idporten")["choices"]

    assert [c.value for c in choices({"org": "dig", "env": "test"})] == [
        {
            "id": "b",
            "name": "B",
            "client_id": "b",
            "client_name": "B",
            "integration_type": "idporten",
            "redirect_uris": ["https://example.org/callback"],
        }
    ]
    assert len(q_client(pubs_client)["choices"]({"org": "dig", "env": "test"})) == 2

    pubs_client.get_clients.return_value = pubs_client.get_clients.return_value[:1]
    with pytest.raises(NoClientsError):
        choices({"org": "dig", "env": "test"})
