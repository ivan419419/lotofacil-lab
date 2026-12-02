import csv
from dataclasses import replace
from pathlib import Path
from urllib.error import HTTPError

import pytest

import src.historico as historico
from src.historico import (
    Concurso,
    ErroFonte,
    ErroHistorico,
    atualizar_historico,
    gravar_historico,
    ler_historico,
    parsear_resposta_caixa,
    serializar_historico,
    validar_sequencia,
)

DATA_PATH = Path(__file__).parents[1] / "data" / "historico.csv"


@pytest.fixture(scope="module")
def concursos_reais():
    return ler_historico(DATA_PATH)


def resposta_caixa(concurso: Concurso) -> dict[str, object]:
    return {
        "numero": concurso.numero,
        "dataApuracao": concurso.data.strftime("%d/%m/%Y"),
        "listaDezenas": [f"{dezena:02d}" for dezena in concurso.dezenas],
    }


def preparar_arquivo(path: Path, concursos: list[Concurso]) -> bytes:
    gravar_historico(path, concursos)
    return path.read_bytes()


def test_base_versionada_cobre_concursos_desde_o_primeiro(concursos_reais):
    assert concursos_reais[0].numero == 1
    assert concursos_reais[-1].numero == len(concursos_reais)
    assert concursos_reais[0].data.isoformat() == "2003-09-29"
    assert concursos_reais[-1].numero == 3843
    assert concursos_reais[-1].data.isoformat() == "2026-12-01"


def test_rejeita_lacuna_duplicata_e_regressao(concursos_reais):
    primeiro, segundo, terceiro = concursos_reais[:3]
    with pytest.raises(ErroHistorico, match="esperado concurso 2"):
        validar_sequencia([primeiro, terceiro])
    with pytest.raises(ErroHistorico, match="esperado concurso 2"):
        validar_sequencia([primeiro, primeiro])
    with pytest.raises(ErroHistorico, match="esperado concurso 1"):
        validar_sequencia([segundo, primeiro])


def test_rejeita_datas_retroativas(concursos_reais):
    primeiro, segundo = concursos_reais[:2]
    regressivo = replace(segundo, data=primeiro.data.replace(year=2002))
    with pytest.raises(ErroHistorico, match="data retrocede"):
        validar_sequencia([primeiro, regressivo])


def test_rejeita_resultado_com_dezenas_invalidas(concursos_reais):
    primeiro = concursos_reais[0]
    duplicada = replace(primeiro, dezenas=primeiro.dezenas[:-1] + (primeiro.dezenas[0],))
    with pytest.raises(ErroHistorico, match="dezenas duplicadas"):
        validar_sequencia([duplicada])


def test_serializacao_e_leitura_sao_estaveis(concursos_reais, tmp_path):
    path = tmp_path / "historico.csv"
    prefixo = concursos_reais[:3]
    gravar_historico(path, prefixo)
    assert ler_historico(path) == prefixo
    assert path.read_text(encoding="utf-8").startswith("concurso;data;dezenas\n")
    assert serializar_historico(prefixo).endswith("\n")


def test_resposta_caixa_confere_numero_data_e_dezenas(concursos_reais):
    segundo = concursos_reais[1]
    assert parsear_resposta_caixa(resposta_caixa(segundo), 2) == segundo
    with pytest.raises(ErroFonte, match="respondeu concurso"):
        parsear_resposta_caixa(resposta_caixa(segundo), 3)
    payload_invalido = resposta_caixa(segundo)
    payload_invalido["listaDezenas"] = ["01"] * 15
    with pytest.raises(ErroFonte, match="distintas"):
        parsear_resposta_caixa(payload_invalido, 2)


def test_atualizacao_adiciona_somente_concurso_confirmado(concursos_reais, tmp_path):
    path = tmp_path / "historico.csv"
    prefixo = concursos_reais[:2]
    preparar_arquivo(path, prefixo)
    feed = serializar_historico(concursos_reais[:3])

    def consulta(numero):
        if numero == 3:
            return resposta_caixa(concursos_reais[2])
        return None

    resultado = atualizar_historico(path, carregar_feed=lambda: feed, consultar_caixa=consulta)
    assert resultado.concursos_adicionados == 1
    assert resultado.concurso_final == 3
    assert ler_historico(path) == concursos_reais[:3]


@pytest.mark.parametrize("numero", [3.9, 3.0, True, "2", None])
def test_resposta_caixa_rejeita_numero_que_nao_seja_inteiro_json(concursos_reais, numero):
    payload = resposta_caixa(concursos_reais[1])
    payload["numero"] = numero
    with pytest.raises(ErroFonte, match="inteiro JSON"):
        parsear_resposta_caixa(payload, 2)


def test_resposta_caixa_rejeita_numero_ausente(concursos_reais):
    payload = resposta_caixa(concursos_reais[1])
    del payload["numero"]
    with pytest.raises(ErroFonte, match="incompleta"):
        parsear_resposta_caixa(payload, 2)


def test_atualizacao_sem_novos_e_idempotente(concursos_reais, tmp_path):
    path = tmp_path / "historico.csv"
    prefixo = concursos_reais[:2]
    original = preparar_arquivo(path, prefixo)
    feed = serializar_historico(prefixo)
    resultado = atualizar_historico(
        path,
        carregar_feed=lambda: feed,
        consultar_caixa=lambda numero: None,
    )
    assert resultado.concursos_adicionados == 0
    assert path.read_bytes() == original


def test_conflito_oficial_ou_feed_atrasado_nao_altera_arquivo(concursos_reais, tmp_path):
    path = tmp_path / "historico.csv"
    prefixo = concursos_reais[:2]
    original = preparar_arquivo(path, prefixo)
    feed_com_novo = serializar_historico(concursos_reais[:3])
    payload = resposta_caixa(concursos_reais[2])
    payload["dataApuracao"] = "02/12/2026"
    with pytest.raises(ErroFonte, match="Divergência"):
        atualizar_historico(
            path,
            carregar_feed=lambda: feed_com_novo,
            consultar_caixa=lambda numero: payload if numero == 3 else None,
        )
    assert path.read_bytes() == original

    with pytest.raises(ErroHistorico, match="Feed desatualizado"):
        atualizar_historico(
            path,
            carregar_feed=lambda: serializar_historico(concursos_reais[:1]),
            consultar_caixa=lambda numero: None,
        )
    assert path.read_bytes() == original


def test_feed_sem_novos_mas_caixa_avanca_bloqueia_atualizacao(concursos_reais, tmp_path):
    path = tmp_path / "historico.csv"
    prefixo = concursos_reais[:2]
    original = preparar_arquivo(path, prefixo)

    def consulta(numero):
        if numero == 3:
            return resposta_caixa(concursos_reais[2])
        return None

    with pytest.raises(ErroFonte, match="feed possivelmente desatualizado"):
        atualizar_historico(
            path,
            carregar_feed=lambda: serializar_historico(prefixo),
            consultar_caixa=consulta,
        )
    assert path.read_bytes() == original


def test_http_404_significa_sem_proximo_concurso_e_403_bloqueia(monkeypatch):
    def http_error(code):
        return HTTPError("https://servicebus2.caixa.gov.br/", code, "erro", {}, None)

    def falhar_com(code):
        def request(*args, **kwargs):
            raise http_error(code)

        return request

    monkeypatch.setattr(historico, "urlopen", falhar_com(404))
    assert historico.buscar_concurso_caixa(3844) is None

    monkeypatch.setattr(historico, "urlopen", falhar_com(403))
    with pytest.raises(ErroFonte, match="HTTP 403"):
        historico.buscar_concurso_caixa(3844)


def test_cabecalho_com_colunas_extras_e_rejeitado():
    texto = "concurso;data;dezenas;premio\n"
    with pytest.raises(ErroHistorico, match="Cabeçalho inesperado"):
        historico.parsear_csv(texto)


def test_colunas_canonicas_nao_incluem_premios(concursos_reais):
    with DATA_PATH.open(encoding="utf-8") as arquivo:
        leitor = csv.DictReader(arquivo, delimiter=";")
        assert tuple(leitor.fieldnames) == ("concurso", "data", "dezenas")
    assert concursos_reais
