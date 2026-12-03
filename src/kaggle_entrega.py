"""Submete uma versão do notebook e entrega sua saída, sem registrar credenciais."""

import json
import os
import re
import secrets
import sys
import time
import zipfile
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

MAX_DOCUMENT_BYTES = 45 * 1024 * 1024
WAIT_SECONDS = 325 * 60
POLL_SECONDS = 30
KERNEL_REF_PATTERN = re.compile(r"^[A-Za-z0-9_-]+/[A-Za-z0-9_-]+$")


class DeliveryError(Exception):
    """Falha controlada sem informações sensíveis."""


def validate_config(kernel_id: str, kaggle_token: str, bot_token: str, chat_id: str) -> None:
    if not KERNEL_REF_PATTERN.fullmatch(kernel_id):
        raise DeliveryError("Configure KAGGLE_KERNEL_ID como usuario/notebook.")
    if not kaggle_token or not bot_token:
        raise DeliveryError("Configure os secrets KAGGLE_API_TOKEN e TELEGRAM_BOT_TOKEN.")
    if not re.fullmatch(r"-?\d+", chat_id):
        raise DeliveryError("Configure TELEGRAM_CHAT_ID como ID numérico do chat.")


def submit(api, kernel_id: str, notebook_dir: str) -> str:
    result = api.kernels_push(notebook_dir)
    if result is None or result.error or not result.version_number:
        raise DeliveryError("O Kaggle não confirmou a criação de uma versão do notebook.")
    if any(
        (result.invalid_dataset_sources, result.invalid_kernel_sources,
         result.invalid_competition_sources, result.invalid_model_sources)
    ):
        raise DeliveryError("O Kaggle rejeitou uma ou mais fontes configuradas para o notebook.")
    version_ref = f"{kernel_id}/{result.version_number}"
    print(f"Versão submetida: {version_ref}", flush=True)
    return version_ref


def wait_for_completion(api, version_ref: str, timeout: int = WAIT_SECONDS) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        response = api.kernels_status(version_ref)
        state = response.status.name
        print(f"Kaggle: {state}", flush=True)
        if state == "COMPLETE":
            return
        if state not in {"QUEUED", "RUNNING", "NEW_SCRIPT"}:
            raise DeliveryError(f"A execução Kaggle terminou ou foi cancelada: {state}.")
        time.sleep(min(POLL_SECONDS, max(0, deadline - time.monotonic())))
    raise DeliveryError("Tempo de espera esgotado; verifique a versão e a saída no Kaggle.")


def download_result(api, version_ref: str, destination: Path) -> Path:
    destination.mkdir(parents=True, exist_ok=True)
    api.kernels_output(
        version_ref, str(destination), file_pattern=r"(^|/)resultado-lotofacil\.zip$",
        force=True, quiet=True,
    )
    matches = list(destination.rglob("resultado-lotofacil.zip"))
    if len(matches) != 1 or not matches[0].is_file():
        raise DeliveryError("Não foi encontrado exatamente um ZIP de resultado na saída do Kaggle.")
    result = matches[0]
    if result.stat().st_size > MAX_DOCUMENT_BYTES:
        raise DeliveryError("ZIP excede 45 MiB; baixe a saída diretamente do Kaggle.")
    if not zipfile.is_zipfile(result):
        raise DeliveryError("A saída baixada não é um ZIP válido.")
    with zipfile.ZipFile(result) as archive:
        if archive.testzip() is not None:
            raise DeliveryError("O ZIP baixado está corrompido.")
        if not {"analise_descritiva.json", "frequencias_dezenas.csv"} <= set(archive.namelist()):
            raise DeliveryError("O ZIP não contém os arquivos esperados da análise descritiva.")
    return result


def send_document(bot_token: str, chat_id: str, document: Path) -> None:
    boundary = "lotofacil" + secrets.token_hex(16)
    body = b"".join([
        f"--{boundary}\r\n".encode(),
        b'Content-Disposition: form-data; name="chat_id"\r\n\r\n',
        chat_id.encode(), b"\r\n",
        f"--{boundary}\r\n".encode(),
        b'Content-Disposition: form-data; name="document"; filename="resultado-lotofacil.zip"\r\n',
        b"Content-Type: application/zip\r\n\r\n", document.read_bytes(), b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ])
    request = Request(
        f"https://api.telegram.org/bot{bot_token}/sendDocument",
        data=body, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    try:
        with urlopen(request, timeout=60) as response:
            result = json.load(response)
        if not result.get("ok"):
            raise DeliveryError("Telegram não confirmou o envio.")
    except HTTPError as exc:
        raise DeliveryError(f"Telegram recusou o envio (HTTP {exc.code}).") from None
    except Exception:
        raise DeliveryError(
            "O envio ao Telegram não foi confirmado; confira o chat antes de repetir."
        ) from None
    print("Telegram confirmou o envio do ZIP.", flush=True)


def main() -> int:
    kernel_id = os.environ.get("KAGGLE_KERNEL_ID", "").strip()
    kaggle_token = os.environ.get("KAGGLE_API_TOKEN", "").strip()
    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    try:
        validate_config(kernel_id, kaggle_token, bot_token, chat_id)
        from kaggle.api.kaggle_api_extended import KaggleApi

        api = KaggleApi()
        api.authenticate()
        version_ref = submit(api, kernel_id, "notebooks/kaggle-run")
        wait_for_completion(api, version_ref)
        document = download_result(api, version_ref, Path("kaggle-output"))
        send_document(bot_token, chat_id, document)
    except Exception as exc:
        # Never print third-party exceptions: URLs or exception details may contain tokens.
        if isinstance(exc, DeliveryError):
            print(f"Falha: {exc}", file=sys.stderr)
        else:
            print(
                f"Falha na integração ({type(exc).__name__}); consulte a saída no Kaggle.",
                file=sys.stderr,
            )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
