import http.client
import json
import os
from http.server import HTTPServer
from threading import Thread
from unittest.mock import patch

from api.telegram import (
    GITHUB_API_URL,
    MAX_BODY_BYTES,
    WORKFLOW_PAGE,
    _authorized_command,
    _dispatch_kaggle_workflow,
    _message_for,
    _telegram_reply,
    _valid_webhook_secret,
    handler,
)

WEBHOOK_SECRET = "a" * 32


class FakeResponse:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def read(self):
        return json.dumps(
            {
                "html_url": (
                    "https://github.com/ivan419419/lotofacil-lab/actions/runs/12345"
                )
            }
        ).encode()


def _message(update_id=55, chat_id=987, chat_type="private", text="/executar"):
    return {
        "update_id": update_id,
        "message": {
            "chat": {"id": chat_id, "type": chat_type},
            "text": text,
        },
    }


def _http_post(
    update=None,
    *,
    secret=WEBHOOK_SECRET,
    raw_body=None,
    environment=None,
):
    env = {
        "TELEGRAM_WEBHOOK_SECRET": WEBHOOK_SECRET,
        "TELEGRAM_ALLOWED_CHAT_ID": "987",
        "GITHUB_ACTIONS_TOKEN": "example-scoped-token",
    }
    for key, value in (environment or {}).items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value

    body = raw_body if raw_body is not None else json.dumps(update).encode()
    server = HTTPServer(("127.0.0.1", 0), handler)
    thread = Thread(target=server.serve_forever)
    headers = {"Content-Type": "application/json"}
    if secret is not None:
        headers["X-Telegram-Bot-Api-Secret-Token"] = secret

    with patch.dict(os.environ, env):
        thread.start()
        try:
            connection = http.client.HTTPConnection(
                "127.0.0.1", server.server_port, timeout=3
            )
            connection.request("POST", "/api/telegram", body=body, headers=headers)
            response = connection.getresponse()
            status = response.status
            response_body = response.read()
            connection.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

    return status, json.loads(response_body)


def test_accepts_only_the_configured_private_chat():
    assert _authorized_command(_message(), "987") == ("executar", "55")
    assert _authorized_command(_message(chat_id=988), "987") is None
    assert _authorized_command(_message(chat_type="group"), "987") is None


def test_rejects_bot_username_suffix_and_ignores_arguments():
    assert _authorized_command(
        _message(text="/status@lotofacil_bot agora"), "987"
    ) == ("ajuda", "55")
    assert _authorized_command(_message(text="texto livre"), "987") == (
        "ajuda",
        "55",
    )


def test_update_id_is_accepted_only_when_it_is_a_nonnegative_integer():
    assert _authorized_command(_message(update_id=0), "987") == ("executar", "0")
    for update_id in (None, True, "55", -1, 5.5):
        assert _authorized_command(_message(update_id=update_id), "987")[1] == ""


def test_safe_help_text_has_no_guarantee_or_fake_data():
    text = _message_for("ajuda")
    assert "/executar" in text
    assert "não inventa matriz" in text
    assert "nem promete prêmio" in text


def test_status_and_kaggle_commands_point_to_real_resources():
    assert WORKFLOW_PAGE in _message_for("status")
    assert "CPU" in _message_for("kaggle")
    assert "historico.csv" in _message_for("kaggle")


def test_telegram_webhook_response_uses_native_send_message_method():
    reply = _telegram_reply("987", "Solicitação recebida")
    assert reply["method"] == "sendMessage"
    assert reply["chat_id"] == "987"
    assert reply["text"] == "Solicitação recebida"


def test_telegram_secret_accepts_only_supported_ascii_characters_and_length():
    assert _valid_webhook_secret("abc_123-XYZ")
    assert not _valid_webhook_secret("")
    assert not _valid_webhook_secret("segredo com espaços")
    assert not _valid_webhook_secret("segredo-á")
    assert not _valid_webhook_secret("a" * 257)


def test_http_rejects_wrong_secret_without_dispatching():
    with patch("api.telegram._dispatch_kaggle_workflow") as dispatch:
        status, payload = _http_post(_message(), secret="wrong-secret")

    assert status == 403
    assert payload == {"error": "Forbidden"}
    dispatch.assert_not_called()


def test_http_rejects_unconfigured_webhook():
    status, payload = _http_post(
        _message(), environment={"TELEGRAM_WEBHOOK_SECRET": ""}
    )

    assert status == 503
    assert payload == {"error": "Webhook is not configured"}


def test_http_ignores_other_chats_without_dispatching():
    with patch("api.telegram._dispatch_kaggle_workflow") as dispatch:
        status, payload = _http_post(_message(chat_id=988))

    assert status == 200
    assert payload == {}
    dispatch.assert_not_called()


def test_http_does_not_execute_commands_addressed_to_another_bot():
    with patch("api.telegram._dispatch_kaggle_workflow") as dispatch:
        status, payload = _http_post(_message(text="/executar@another_bot"))

    assert status == 200
    assert payload["method"] == "sendMessage"
    assert "/executar" in payload["text"]
    dispatch.assert_not_called()


def test_http_rejects_missing_or_invalid_update_id_without_dispatching():
    for update_id in (None, True, "55", -1):
        update = _message(update_id=update_id)
        with patch("api.telegram._dispatch_kaggle_workflow") as dispatch:
            status, payload = _http_post(update)

        assert status == 200
        assert payload["method"] == "sendMessage"
        assert "ID válido" in payload["text"]
        dispatch.assert_not_called()


def test_http_dispatches_authorized_valid_update_once():
    with patch(
        "api.telegram._dispatch_kaggle_workflow",
        return_value="https://github.com/ivan419419/lotofacil-lab/actions/runs/12345",
    ) as dispatch:
        status, payload = _http_post(_message())

    assert status == 200
    assert payload["method"] == "sendMessage"
    assert payload["chat_id"] == "987"
    assert "Solicitação encaminhada" in payload["text"]
    assert "pode continuar executando no Kaggle" in payload["text"]
    dispatch.assert_called_once_with("example-scoped-token", "55")


def test_http_dispatch_failure_warns_to_check_history_before_retry():
    with patch(
        "api.telegram._dispatch_kaggle_workflow", side_effect=TimeoutError
    ) as dispatch:
        status, payload = _http_post(_message())

    assert status == 200
    assert "histórico do GitHub Actions" in payload["text"]
    assert "status no Kaggle" in payload["text"]
    assert "não há garantia de deduplicação" in payload["text"]
    dispatch.assert_called_once()


def test_http_rejects_oversized_body_before_parsing():
    status, payload = _http_post(raw_body=b" " * (MAX_BODY_BYTES + 1))

    assert status == 413
    assert payload == {"error": "Payload too large"}


def test_dispatch_posts_only_fixed_workflow_and_technical_request_id():
    with patch("api.telegram.urlopen", return_value=FakeResponse()) as mocked:
        run_url = _dispatch_kaggle_workflow("example-scoped-token", "55")

    request = mocked.call_args.args[0]
    assert request.full_url == GITHUB_API_URL
    assert json.loads(request.data) == {
        "ref": "main",
        "inputs": {"request_id": "55"},
    }
    assert request.get_header("Authorization") == "Bearer example-scoped-token"
    assert run_url.endswith("/actions/runs/12345")


def test_dispatch_rejects_urls_outside_the_fixed_repository():
    class ExternalUrlResponse(FakeResponse):
        def read(self):
            return json.dumps({"html_url": "https://example.org/run"}).encode()

    with patch("api.telegram.urlopen", return_value=ExternalUrlResponse()):
        run_url = _dispatch_kaggle_workflow("example-token", "55")

    assert run_url == WORKFLOW_PAGE
