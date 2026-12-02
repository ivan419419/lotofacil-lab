import json
import math
from pathlib import Path

import pytest

from src.analise_descritiva import analisar_concursos, analisar_historico, salvar_analise
from src.historico import ler_historico

DATA_PATH = Path(__file__).parents[1] / "data" / "historico.csv"


@pytest.fixture(scope="module")
def concursos_reais():
    return ler_historico(DATA_PATH)


def test_frequencia_soma_e_paridade_sao_calculadas_dos_resultados(concursos_reais):
    primeiro, segundo = concursos_reais[:2]
    analise = analisar_concursos([primeiro, segundo])
    frequencias = {item["dezena"]: item["ocorrencias"] for item in analise["frequencia_dezenas"]}
    assert frequencias == {
        dezena: int(dezena in primeiro.dezenas) + int(dezena in segundo.dezenas)
        for dezena in range(1, 26)
    }

    soma_esperada = sum(primeiro.dezenas + segundo.dezenas)
    assert analise["somas"]["media"] == pytest.approx(soma_esperada / 2)
    assert analise["somas"]["minima"] == min(sum(primeiro.dezenas), sum(segundo.dezenas))
    assert analise["somas"]["maxima"] == max(sum(primeiro.dezenas), sum(segundo.dezenas))

    pares = sum(dezena % 2 == 0 for dezena in primeiro.dezenas)
    histograma_paridade = {
        item["pares"]: item["concursos"]
        for item in analise["paridade"]["distribuicao_pares_impares"]
    }
    assert histograma_paridade[pares] >= 1
    assert sum(histograma_paridade.values()) == 2


def test_repeticao_consecutiva_e_hipergeometrica_tem_formula_e_momentos_corretos(
    concursos_reais,
):
    primeiro, segundo = concursos_reais[:2]
    observada = len(set(primeiro.dezenas) & set(segundo.dezenas))
    analise = analisar_concursos([primeiro, segundo])
    repeticao = analise["repeticao_entre_concursos_consecutivos"]
    linha_observada = next(
        item for item in repeticao["distribuicao"] if item["dezenas_repetidas"] == observada
    )
    assert linha_observada["concursos_consecutivos_observados"] == 1
    assert repeticao["media_observada"] == observada
    assert repeticao["media_teorica"] == 9.0
    assert repeticao["variancia_teorica"] == 1.5
    assert repeticao["modelo_teorico"] == "Hypergeom(N=25, K=15, n=15)"

    probabilidades = [item["probabilidade_teorica"] for item in repeticao["distribuicao"]]
    assert math.fsum(probabilidades) == pytest.approx(1.0, abs=1e-7)
    media_teorica = math.fsum(
        item["dezenas_repetidas"] * item["probabilidade_teorica"]
        for item in repeticao["distribuicao"]
    )
    variancia_teorica = math.fsum(
        (item["dezenas_repetidas"] - media_teorica) ** 2
        * item["probabilidade_teorica"]
        for item in repeticao["distribuicao"]
    )
    assert media_teorica == pytest.approx(9.0, abs=1e-7)
    assert variancia_teorica == pytest.approx(1.5, abs=3e-7)


def test_atraso_zero_para_ultimo_resultado_e_nulo_se_nunca_observado(concursos_reais):
    primeiro = concursos_reais[0]
    analise = analisar_concursos([primeiro])
    atrasos = {item["dezena"]: item for item in analise["atrasos_por_dezena"]}
    for dezena in primeiro.dezenas:
        assert atrasos[dezena]["atraso_em_concursos"] == 0
        assert atrasos[dezena]["ultimo_concurso_observado"] == 1
    for dezena in set(range(1, 26)) - set(primeiro.dezenas):
        assert atrasos[dezena]["atraso_em_concursos"] is None
        assert atrasos[dezena]["ultimo_concurso_observado"] is None


def test_resumo_json_e_deterministico_e_cobre_a_base_completa(concursos_reais, tmp_path):
    primeiro = analisar_historico(DATA_PATH)
    segundo = analisar_concursos(concursos_reais)
    assert primeiro == segundo
    path = tmp_path / "analise.json"
    salvar_analise(primeiro, path)
    assert json.loads(path.read_text(encoding="utf-8")) == primeiro
    assert path.read_text(encoding="utf-8") == json.dumps(
        primeiro, ensure_ascii=False, indent=2, sort_keys=False
    ) + "\n"
    assert primeiro["cobertura"]["ultimo_concurso"] == 3843
    assert "não previsão" in primeiro["interpretacao"]


def test_gravacao_atomica_preserva_resumo_anterior_quando_substituicao_falha(tmp_path, monkeypatch):
    import src.analise_descritiva as modulo_analise

    path = tmp_path / "analise.json"
    path.write_text("resumo anterior\n", encoding="utf-8")

    def falhar_substituicao(origem, destino):
        raise OSError("falha simulada")

    monkeypatch.setattr(modulo_analise.os, "replace", falhar_substituicao)
    with pytest.raises(OSError, match="falha simulada"):
        salvar_analise({"resultado": "novo"}, path)

    assert path.read_text(encoding="utf-8") == "resumo anterior\n"
    assert list(tmp_path.iterdir()) == [path]
