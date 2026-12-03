import json
import zipfile
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from src import kaggle_entrega as entrega


def make_zip(path, valid=True):
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("analise_descritiva.json", "{}")
        if valid:
            archive.writestr("frequencias_dezenas.csv", "dezena;ocorrencias\n")


def push_response(version=7, error="", invalid_dataset_sources=None):
    return SimpleNamespace(
        error=error,
        version_number=version,
        invalid_dataset_sources=invalid_dataset_sources or [],
        invalid_kernel_sources=[],
        invalid_competition_sources=[],
        invalid_model_sources=[],
    )


def test_configuration_must_be_complete_before_submission():
    entrega.validate_config("owner/notebook", "kaggle", "bot", "503238592")
    for args in [
        ("owner/notebook", "kaggle", "", "503238592"),
        ("owner/notebook", "", "bot", "503238592"),
        ("owner/notebook", "kaggle", "bot", ""),
        ("owner/notebook/7", "kaggle", "bot", "503238592"),
    ]:
        with pytest.raises(entrega.DeliveryError):
            entrega.validate_config(*args)


def test_submit_returns_exact_version_and_fails_on_invalid_response():
    api = Mock()
    api.kernels_push.return_value = push_response()
    assert entrega.submit(api, "owner/notebook", "notebooks/kaggle-run") == "owner/notebook/7"
    api.kernels_push.assert_called_once_with("notebooks/kaggle-run")
    for response in [push_response(version=0), push_response(error="bad"),
                     push_response(invalid_dataset_sources=["x"])]:
        api.kernels_push.return_value = response
        with pytest.raises(entrega.DeliveryError):
            entrega.submit(api, "owner/notebook", "notebooks/kaggle-run")


def test_wait_uses_version_and_stops_on_failure(monkeypatch):
    monkeypatch.setattr(entrega.time, "sleep", lambda _: None)
    api = Mock()
    api.kernels_status.side_effect = [
        SimpleNamespace(status=SimpleNamespace(name=state))
        for state in ("QUEUED", "RUNNING", "COMPLETE")
    ]
    entrega.wait_for_completion(api, "owner/notebook/7")
    assert api.kernels_status.call_count == 3
    assert all(call.args == ("owner/notebook/7",) for call in api.kernels_status.call_args_list)
    api.kernels_status.side_effect = None
    api.kernels_status.return_value = SimpleNamespace(status=SimpleNamespace(name="ERROR"))
    with pytest.raises(entrega.DeliveryError, match="ERROR"):
        entrega.wait_for_completion(api, "owner/notebook/7")


def test_download_accepts_valid_versioned_zip_and_rejects_missing_files(tmp_path):
    api = Mock()
    destination = tmp_path / "outputs"
    target = destination / "lotofacil-lab-output/resultado-lotofacil.zip"
    make_zip(target)
    assert entrega.download_result(api, "owner/notebook/7", destination) == target
    assert api.kernels_output.call_args.args[0] == "owner/notebook/7"
    make_zip(target, valid=False)
    with pytest.raises(entrega.DeliveryError, match="arquivos esperados"):
        entrega.download_result(api, "owner/notebook/7", destination)
    target.unlink()
    with pytest.raises(entrega.DeliveryError, match="exatamente um ZIP"):
        entrega.download_result(api, "owner/notebook/7", destination)


def test_send_document_once_and_no_retry_after_ambiguous_error(tmp_path, monkeypatch):
    target = tmp_path / "resultado-lotofacil.zip"
    make_zip(target)
    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def read(self):
            return json.dumps({"ok": True}).encode()

    urlopen = Mock(return_value=Response())
    monkeypatch.setattr(entrega, "urlopen", urlopen)
    entrega.send_document("fake-token", "503238592", target)
    urlopen.assert_called_once()
    request = urlopen.call_args.args[0]
    assert request.full_url.endswith("/sendDocument")
    assert b"503238592" in request.data
    assert b"resultado-lotofacil.zip" in request.data
    urlopen.reset_mock()
    urlopen.side_effect = TimeoutError("https://example/fake-token")
    with pytest.raises(entrega.DeliveryError, match="confira o chat") as error:
        entrega.send_document("fake-token", "503238592", target)
    assert "fake-token" not in str(error.value)
    urlopen.assert_called_once()


def test_notebook_has_no_telegram_sending_code():
    notebook_path = (entrega.Path(__file__).parents[1] /
                     "notebooks/kaggle-run/lotofacil_backtest.ipynb")
    notebook = json.loads(notebook_path.read_text(encoding="utf-8"))
    code = "\n".join("".join(cell["source"]) for cell in notebook["cells"]
                     if cell["cell_type"] == "code")
    assert "sendDocument" not in code
    assert "UserSecretsClient" not in code
    assert "resultado-lotofacil.zip" in code
