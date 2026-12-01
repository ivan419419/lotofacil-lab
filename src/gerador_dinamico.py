"""Gerador guloso de coberturas combinatórias para jogos de 15 dezenas.

O algoritmo é uma heurística greedy, não uma busca por solução ótima. Para bases
maiores que 18 dezenas, o conjunto de candidatos padrão é limitado; nesse caso,
uma cobertura completa é verificada, mas não garantida. O número de cenários
avaliados também é limitado para manter o uso de recursos previsível.
"""

from __future__ import annotations

from itertools import combinations, islice
from math import comb
from typing import Iterable, TypedDict

TAMANHO_JOGO = 15
TOTAL_DEZENAS = 25
LIMITE_CENARIOS_PADRAO = 100_000
LIMITE_CANDIDATOS_PADRAO = 128
LIMITE_CANDIDATOS_COMPLETO = 2_000


class ResultadoGreedy(TypedDict):
    jogos: list[list[int]]
    alvo: int
    cenarios_cobertos: int
    total_cenarios: int
    cenarios_descobertos: int
    cobertura_completa: bool
    candidatos_considerados: int
    total_candidatos: int
    pool_de_candidatos_completo: bool
    motivo_parada: str


def _validar_base(dezenas: Iterable[int]) -> tuple[int, ...]:
    if isinstance(dezenas, (str, bytes)):
        raise ValueError("A base deve ser uma lista de dezenas, não texto.")
    try:
        base = list(dezenas)
    except TypeError as exc:
        raise ValueError("A base deve ser iterável.") from exc
    if len(base) < TAMANHO_JOGO:
        raise ValueError("A base precisa ter pelo menos 15 dezenas.")
    if any(type(n) is not int for n in base):
        raise ValueError("Cada dezena da base deve ser um inteiro.")
    if any(n < 1 or n > TOTAL_DEZENAS for n in base):
        raise ValueError("As dezenas devem estar entre 1 e 25.")
    if len(set(base)) != len(base):
        raise ValueError("A base não pode conter dezenas repetidas.")
    return tuple(sorted(base))


def gerar_cobertura_gulosa(
    dezenas_base: Iterable[int],
    alvo: int,
    max_jogos: int = 25,
    limite_candidatos: int | None = None,
    limite_cenarios: int = LIMITE_CENARIOS_PADRAO,
) -> ResultadoGreedy:
    """Gera uma cobertura aproximada por greedy set cover.

    ``alvo`` é o número mínimo de acertos de um dos jogos para considerar um
    cenário coberto. São enumeradas todas as combinações de 15 dezenas da base
    como cenários. Se o total de cenários ultrapassar ``limite_cenarios``, a
    função falha antes de alocar o universo. Para universos com mais de 2.000
    candidatos, o padrão testa apenas os primeiros 128 candidatos em ordem
    lexicográfica; passe ``limite_candidatos`` explicitamente para outro limite.

    A saída informa se todos os cenários foram cobertos e se o conjunto de
    candidatos foi truncado. Greedy não prova que a quantidade de jogos é mínima.
    """
    base = _validar_base(dezenas_base)
    if type(alvo) is not int or not 1 <= alvo <= TAMANHO_JOGO:
        raise ValueError("O alvo deve ser um inteiro entre 1 e 15.")
    if type(max_jogos) is not int or max_jogos < 1:
        raise ValueError("max_jogos deve ser um inteiro positivo.")
    if type(limite_cenarios) is not int or limite_cenarios < 1:
        raise ValueError("limite_cenarios deve ser um inteiro positivo.")

    total = comb(len(base), TAMANHO_JOGO)
    if total > limite_cenarios:
        raise ValueError(
            f"A base gera {total} cenários, acima do limite de {limite_cenarios}."
        )

    if limite_candidatos is not None and (
        type(limite_candidatos) is not int or limite_candidatos < 1
    ):
        raise ValueError("limite_candidatos deve ser um inteiro positivo ou None.")
    if limite_candidatos is None:
        limite_efetivo = (
            total if total <= LIMITE_CANDIDATOS_COMPLETO else LIMITE_CANDIDATOS_PADRAO
        )
    else:
        limite_efetivo = limite_candidatos

    cenarios = list(combinations(base, TAMANHO_JOGO))
    mascaras_cenarios = [
        sum(1 << (dezena - 1) for dezena in cenario) for cenario in cenarios
    ]
    candidatos = list(islice(combinations(base, TAMANHO_JOGO), limite_efetivo))
    mascaras_candidatos = [
        sum(1 << (dezena - 1) for dezena in candidato) for candidato in candidatos
    ]

    nao_cobertos = set(range(total))
    escolhidos: list[int] = []
    usados: set[int] = set()
    while nao_cobertos and len(escolhidos) < max_jogos:
        melhor_indice: int | None = None
        melhor_cobertura: list[int] = []
        for indice, mascara_jogo in enumerate(mascaras_candidatos):
            if indice in usados:
                continue
            cobertos = [
                cenario_indice
                for cenario_indice in nao_cobertos
                if (mascara_jogo & mascaras_cenarios[cenario_indice]).bit_count() >= alvo
            ]
            if len(cobertos) > len(melhor_cobertura):
                melhor_indice = indice
                melhor_cobertura = cobertos

        if melhor_indice is None or not melhor_cobertura:
            break
        escolhidos.append(melhor_indice)
        usados.add(melhor_indice)
        nao_cobertos.difference_update(melhor_cobertura)

    completa = not nao_cobertos
    if completa:
        motivo = "todos_os_cenarios_cobertos"
    elif len(escolhidos) >= max_jogos:
        motivo = "limite_de_jogos_atingido"
    else:
        motivo = "nenhum_candidato_cobre_cenarios_restantes"

    return {
        "jogos": [list(candidatos[i]) for i in escolhidos],
        "alvo": alvo,
        "cenarios_cobertos": total - len(nao_cobertos),
        "total_cenarios": total,
        "cenarios_descobertos": len(nao_cobertos),
        "cobertura_completa": completa,
        "candidatos_considerados": len(candidatos),
        "total_candidatos": total,
        "pool_de_candidatos_completo": len(candidatos) == total,
        "motivo_parada": motivo,
    }
