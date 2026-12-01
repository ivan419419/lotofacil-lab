"""Webhook mínimo do Telegram para a função Python da Vercel.

O endpoint aceita apenas comandos de um chat privado autorizado. ``/executar``
dispara um workflow fixo do GitHub Actions; ele não executa código arbitrário nem
roda análise dentro da função Vercel.
"""

from __future__ import annotations

import hmac
import json
import os
from http.server import BaseHTTPRequestHandler
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

OWNER = "ivan419419"
REPOSITORY = "lotofacil-lab"
BRANCH = "main"
WORKFLOW_FILE = "kaggle-run.yml"
WORKFLOW_PAGE = (
    f"https://github.com/{OWNER}/{REPOSITORY}/actions/workflows/{WORKFLOW_FILE}"
)
GITHUB_API_URL = (
    f"https://api.github.com/repos/{OWNER}/{REPOSITORY}/actions/workflows/"
    f"{WORKFLOW_FILE}/dispatches"
)
MAX_BODY_BYTES = 64 * 1024
REQUEST_TIMEOUT_SECONDS = 8


HELP_TEXT = (
    "Comandos disponíveis:\n"
    "/executar — solicita a análise configurada no Kaggle.\n"
    "/status — abre o histórico de envios no GitHub Actions.\n"
    "/kaggle — explica a execução e os arquivos de entrada.\n"
    "/github — abre o repositório.\n"
    "/ajuda — mostra esta lista.\n\n"
    "A execução usa apenas arquivos reais anexados ao dataset privado; "
    "não inventa matriz nem promete prêmio."
)


def _authorized_command(
    update: Any, allowed_chat_id: str
) -> tuple[str, str] | None:
    """Retorna comando e update_id só para a conversa privada autorizada."""
    if not isinstance(update, dict):
        return None
    message = update.get("message")
    if not isinstance(message, dict):
        return None
    chat = message.get("chat")
    if not isinstance(chat, dict) or chat.get("type") != "private":
        return None
    if str(chat.get("id", "")) != allowed_chat_id:
        return None
    raw_update_id = update.get("update_id")
    request_id = (
        str(raw_update_id)
        if type(raw_update_id) is int and raw_update_id >= 0
        else ""
    )

    text = message.get("text", "")
    if not isinstance(text, str) or not text.strip():
        return "ajuda", request_id
    command_token = text.strip().split(maxsplit=1)[0]
    if not command_token.startswith("/"):
        return "ajuda", request_id
    if "@" in command_token:
        return "ajuda", request_id
    command = command_token[1:].lower()
    return command, request_id


def _telegram_reply(chat_id: str, text: str) -> dict[str, Any]:
    """Monta uma resposta Bot API que o Telegram envia após o webhook 2xx."""
    return {
        "method": "sendMessage",
        "chat_id": chat_id,
        "text": text,
        "disable_web_page_preview": True,
    }


def _valid_webhook_secret(secret: str) -> bool:
    allowed_characters = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
    return 1 <= len(secret) <= 256 and all(
        character in allowed_characters for character in secret
    )


def _dispatch_kaggle_workflow(access_token: str, request_id: str) -> str:
    """Dispara somente o workflow fixo, sem receber comandos/código do usuário."""
    payload = {
        "ref": BRANCH,
        "inputs": {"request_id": request_id[:64]},
    }
    request = Request(
        GITHUB_API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
            "User-Agent": "lotofacil-lab-telegram-webhook",
            "X-GitHub-Api-Version": "2026-03-10",
        },
        method="POST",
    )
    with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
        if not 200 <= response.status < 300:
            raise RuntimeError("GitHub não aceitou a solicitação.")
        response_body = response.read()

    if response_body:
        try:
            result = json.loads(response_body)
        except json.JSONDecodeError:
            return WORKFLOW_PAGE
        run_url = result.get("html_url") if isinstance(result, dict) else None
        if isinstance(run_url, str) and run_url.startswith(
            f"https://github.com/{OWNER}/{REPOSITORY}/actions/runs/"
        ):
            return run_url
    return WORKFLOW_PAGE


def _message_for(command: str) -> str:
    if command in {"start", "help", "ajuda"}:
        return HELP_TEXT
    if command == "github":
        return f"Código e histórico versionado: https://github.com/{OWNER}/{REPOSITORY}"
    if command == "status":
        return (
            f"Histórico de envios no GitHub Actions: {WORKFLOW_PAGE}\n"
            "O processamento do notebook continua no Kaggle; confira o status lá."
        )
    if command == "kaggle":
        return (
            "A análise roda no Kaggle por CPU, sem GPU por padrão. O dataset privado "
            "precisa conter historico.csv e fechamento.json reais. O notebook pode "
            "continuar depois que o workflow de envio terminar; acompanhe o status no "
            "Kaggle. O resultado é salvo "
            "no Kaggle; o envio ao Telegram só ocorre se os segredos opcionais do "
            "notebook estiverem configurados."
        )
    return HELP_TEXT


class handler(BaseHTTPRequestHandler):
    """Handler compatível com funções Python no diretório ``/api`` da Vercel."""

    def _respond(self, status: int, payload: dict[str, Any] | None = None) -> None:
        body = json.dumps(payload or {}).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802 - required by BaseHTTPRequestHandler
        self._respond(405, {"error": "POST only"})

    def do_POST(self) -> None:  # noqa: N802 - required by BaseHTTPRequestHandler
        webhook_secret = os.environ.get("TELEGRAM_WEBHOOK_SECRET", "")
        allowed_chat_id = os.environ.get("TELEGRAM_ALLOWED_CHAT_ID", "")
        if not _valid_webhook_secret(webhook_secret) or not allowed_chat_id:
            self._respond(503, {"error": "Webhook is not configured"})
            return

        received_secret = self.headers.get(
            "X-Telegram-Bot-Api-Secret-Token", ""
        )
        if not received_secret.isascii() or not hmac.compare_digest(
            received_secret, webhook_secret
        ):
            self._respond(403, {"error": "Forbidden"})
            return

        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._respond(400, {"error": "Invalid Content-Length"})
            return
        if content_length < 1:
            self._respond(400, {"error": "Empty body"})
            return
        if content_length > MAX_BODY_BYTES:
            self._respond(413, {"error": "Payload too large"})
            return

        try:
            update = json.loads(self.rfile.read(content_length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._respond(400, {"error": "Invalid JSON"})
            return

        command_and_id = _authorized_command(update, allowed_chat_id)
        if command_and_id is None:
            self._respond(200)
            return
        command, request_id = command_and_id
        chat_id = str(update["message"]["chat"]["id"])

        if command == "executar":
            if not request_id:
                reply = "Não iniciei a execução: a atualização não tem um ID válido."
                self._respond(200, _telegram_reply(chat_id, reply))
                return
            actions_token = os.environ.get("GITHUB_ACTIONS_TOKEN", "")
            if not actions_token:
                reply = (
                    "A execução ainda não está ativada. Configure o token GitHub "
                    "restrito a Actions: write nas variáveis seguras da Vercel."
                )
                self._respond(200, _telegram_reply(chat_id, reply))
                return
            try:
                run_url = _dispatch_kaggle_workflow(actions_token, request_id)
            except (HTTPError, URLError, TimeoutError, RuntimeError, OSError):
                reply = (
                    "Não consegui confirmar o disparo. Confira o histórico do GitHub "
                    "Actions e o status no Kaggle antes de repetir; não há garantia de "
                    "deduplicação."
                )
                self._respond(200, _telegram_reply(chat_id, reply))
                return
            reply = (
                "Solicitação encaminhada ao GitHub Actions. A página registra o envio; "
                "o notebook pode continuar executando no Kaggle após o workflow terminar. "
                f"Confira o status no Kaggle. Histórico de envios: {run_url}"
            )
            self._respond(200, _telegram_reply(chat_id, reply))
            return

        self._respond(200, _telegram_reply(chat_id, _message_for(command)))

    def log_message(self, format: str, *args: Any) -> None:
        """Não registrar corpos, cabeçalhos ou valores de ambiente do webhook."""
        return
