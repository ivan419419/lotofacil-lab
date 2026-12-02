"""Análise descritiva reproduzível do histórico validado da Lotofácil.

As métricas descrevem resultados observados e podem calibrar filtros. Não são
previsores: concursos são tratados como extrações independentes.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from collections import Counter
from math import comb
from pathlib import Path
from statistics import fmean, median, pvariance
from typing import Any, Sequence

from src.historico import Concurso, ErroHistorico, ler_historico, validar_sequencia

TOTAL_DEZENAS = 25
DEZENAS_POR_CONCURSO = 15
SUPORTE_INTERSECAO = range(5, 16)


def _arredondar(valor: float | None) -> float | None:
    return round(valor, 8) if valor is not None else None


def analisar_concursos(concursos: Sequence[Concurso]) -> dict[str, Any]:
    """Calcula um resumo descritivo completo sobre concursos já validados."""
    registros = list(concursos)
    validar_sequencia(registros)
    total = len(registros)

    contagem_dezenas = Counter(dezena for concurso in registros for dezena in concurso.dezenas)
    frequencias = [
        {
            "dezena": dezena,
            "ocorrencias": contagem_dezenas[dezena],
            "proporcao_dos_concursos": _arredondar(contagem_dezenas[dezena] / total),
            "esperado_sob_sorteio_uniforme": _arredondar(
                total * DEZENAS_POR_CONCURSO / TOTAL_DEZENAS
            ),
        }
        for dezena in range(1, TOTAL_DEZENAS + 1)
    ]

    pares_por_concurso = [
        sum(dezena % 2 == 0 for dezena in concurso.dezenas) for concurso in registros
    ]
    histograma_paridade = Counter(pares_por_concurso)
    distribuicao_paridade = [
        {
            "pares": quantidade_pares,
            "impares": DEZENAS_POR_CONCURSO - quantidade_pares,
            "concursos": histograma_paridade[quantidade_pares],
        }
        for quantidade_pares in range(DEZENAS_POR_CONCURSO + 1)
    ]

    somas = [sum(concurso.dezenas) for concurso in registros]
    histograma_somas = Counter(somas)

    intersecoes = [
        len(set(anterior.dezenas).intersection(atual.dezenas))
        for anterior, atual in zip(registros, registros[1:])
    ]
    histograma_intersecoes = Counter(intersecoes)
    quantidade_transicoes = len(intersecoes)
    total_subconjuntos = comb(TOTAL_DEZENAS, DEZENAS_POR_CONCURSO)
    distribuicao_hipergeometrica = []
    for quantidade_repetida in SUPORTE_INTERSECAO:
        probabilidade = (
            comb(DEZENAS_POR_CONCURSO, quantidade_repetida)
            * comb(TOTAL_DEZENAS - DEZENAS_POR_CONCURSO, DEZENAS_POR_CONCURSO - quantidade_repetida)
            / total_subconjuntos
        )
        observada = (
            histograma_intersecoes[quantidade_repetida] / quantidade_transicoes
            if quantidade_transicoes
            else None
        )
        distribuicao_hipergeometrica.append(
            {
                "dezenas_repetidas": quantidade_repetida,
                "concursos_consecutivos_observados": histograma_intersecoes[quantidade_repetida],
                "proporcao_observada": _arredondar(observada),
                "probabilidade_teorica": _arredondar(probabilidade),
                "contagem_esperada_teorica": _arredondar(
                    probabilidade * quantidade_transicoes
                ),
            }
        )

    ultima_ocorrencia: dict[int, tuple[int, int]] = {}
    for indice, concurso in enumerate(registros):
        for dezena in concurso.dezenas:
            ultima_ocorrencia[dezena] = (indice, concurso.numero)
    indice_mais_recente = total - 1
    atrasos = []
    for dezena in range(1, TOTAL_DEZENAS + 1):
        ocorrencia = ultima_ocorrencia.get(dezena)
        atrasos.append(
            {
                "dezena": dezena,
                "atraso_em_concursos": (
                    indice_mais_recente - ocorrencia[0] if ocorrencia is not None else None
                ),
                "ultimo_concurso_observado": ocorrencia[1] if ocorrencia is not None else None,
            }
        )

    variancia_repeticao = pvariance(intersecoes) if intersecoes else None
    return {
        "cobertura": {
            "primeiro_concurso": registros[0].numero,
            "data_primeiro_concurso": registros[0].data.isoformat(),
            "ultimo_concurso": registros[-1].numero,
            "data_ultimo_concurso": registros[-1].data.isoformat(),
            "concursos_analisados": total,
        },
        "frequencia_dezenas": frequencias,
        "paridade": {
            "distribuicao_pares_impares": distribuicao_paridade,
            "media_de_pares_por_concurso": _arredondar(fmean(pares_por_concurso)),
        },
        "somas": {
            "minima": min(somas),
            "maxima": max(somas),
            "media": _arredondar(fmean(somas)),
            "mediana": _arredondar(median(somas)),
            "variancia_populacional": _arredondar(pvariance(somas)),
            "histograma": {
                str(valor): histograma_somas[valor] for valor in sorted(histograma_somas)
            },
        },
        "repeticao_entre_concursos_consecutivos": {
            "transicoes_observadas": quantidade_transicoes,
            "distribuicao": distribuicao_hipergeometrica,
            "media_observada": _arredondar(fmean(intersecoes) if intersecoes else None),
            "variancia_populacional_observada": _arredondar(variancia_repeticao),
            "media_teorica": 9.0,
            "variancia_teorica": 1.5,
            "modelo_teorico": "Hypergeom(N=25, K=15, n=15)",
            "formula": "P(R=k)=C(15,k)C(10,15-k)/C(25,15), para k=5..15",
        },
        "atrasos_por_dezena": atrasos,
        "interpretacao": (
            "Resumo descritivo do histórico para calibração de filtros, não previsão. "
            "Em sorteios independentes, frequências, paridade, somas, repetições e atrasos "
            "observados não alteram a probabilidade individual de qualquer volante "
            "no próximo concurso."
        ),
    }


def analisar_historico(caminho: str | Path) -> dict[str, Any]:
    """Valida o CSV canônico e retorna suas métricas descritivas."""
    return analisar_concursos(ler_historico(caminho))


def salvar_analise(analise: dict[str, Any], caminho: str | Path) -> None:
    """Persiste o resumo JSON de forma determinística."""
    arquivo = Path(caminho)
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    conteudo = json.dumps(analise, ensure_ascii=False, indent=2, sort_keys=False) + "\n"
    temporario: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="",
            dir=arquivo.parent,
            prefix=f".{arquivo.name}.",
            suffix=".tmp",
            delete=False,
        ) as destino:
            temporario = destino.name
            destino.write(conteudo)
            destino.flush()
            os.fsync(destino.fileno())
        os.replace(temporario, arquivo)
        temporario = None
    finally:
        if temporario is not None and os.path.exists(temporario):
            os.unlink(temporario)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("historico", nargs="?", default="data/historico.csv")
    parser.add_argument("--saida", default="data/analise_descritiva.json")
    argumentos = parser.parse_args(argv)
    try:
        analise = analisar_historico(argumentos.historico)
        salvar_analise(analise, argumentos.saida)
        cobertura = analise["cobertura"]
        print(
            f"Análise descritiva salva em {argumentos.saida}: "
            f"{cobertura['concursos_analisados']} concursos, "
            f"1..{cobertura['ultimo_concurso']}."
        )
        print(analise["interpretacao"])
        return 0
    except (ErroHistorico, OSError, ValueError) as exc:
        print(f"ERRO: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
