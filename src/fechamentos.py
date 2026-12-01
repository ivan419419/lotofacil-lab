"""Geração e auditoria exaustiva de fechamentos 20-15 para a Lotofácil.

O programa avalia somente os cenários condicionais em que as 15 dezenas do
sorteio estão dentro das 20 dezenas informadas. Isso não garante premiação,
acerto mínimo no concurso real ou retorno financeiro.

Formato do arquivo JSON de entrada:
{
  "dezenas_base": [1, 2, ..., 20],
  "matriz_posicoes": [
    [0, 1, ..., 14],
    ...
  ]
}

Cada linha da matriz deve conter 15 posições distintas entre 0 e 19. As
posições se referem às dezenas-base em ordem crescente. A matriz real precisa
ser fornecida pelo usuário; este módulo não inventa nem presume uma matriz.

Uso:
    python3 src/fechamentos.py fechamento.json
    python3 src/fechamentos.py fechamento.json --alvo 12
    python3 -m src.fechamentos --dezenas 1 2 ... 20 --matriz matriz.json --exportar jogos.csv
"""

from __future__ import annotations

import argparse
import csv
import json
from itertools import combinations
from math import comb
from pathlib import Path
from typing import Any, Iterable

TAMANHO_BASE = 20
TAMANHO_JOGO = 15
TOTAL_DEZENAS_LOTOFACIL = 25
ALVO_PADRAO = 12


def _como_lista(valor: Any, nome: str) -> list[Any]:
    """Converte um iterável em lista e rejeita texto e valores não iteráveis."""
    if isinstance(valor, (str, bytes)):
        raise ValueError(f"{nome} deve ser uma lista de valores, não texto.")
    try:
        return list(valor)
    except TypeError as exc:
        raise ValueError(f"{nome} deve ser uma lista de valores.") from exc


def validar_dezenas_base(dezenas: Iterable[int]) -> tuple[int, ...]:
    """Valida 20 dezenas distintas da Lotofácil e devolve-as em ordem crescente."""
    valores = _como_lista(dezenas, "dezenas_base")
    if len(valores) != TAMANHO_BASE:
        raise ValueError("Informe exatamente 20 dezenas-base distintas.")
    if any(type(n) is not int for n in valores):
        raise ValueError("Cada dezena-base deve ser um número inteiro.")
    if any(n < 1 or n > TOTAL_DEZENAS_LOTOFACIL for n in valores):
        raise ValueError("As dezenas da Lotofácil devem estar entre 1 e 25.")
    if len(set(valores)) != TAMANHO_BASE:
        raise ValueError("As 20 dezenas-base não podem ter repetições.")
    return tuple(sorted(valores))


def gerar_jogos(
    dezenas_base: Iterable[int], matriz_posicoes: Iterable[Iterable[int]]
) -> list[list[int]]:
    """Converte linhas de 15 posições (0–19) em jogos de 15 dezenas.

    A ordem das posições corresponde às dezenas-base ordenadas em ordem
    crescente, não necessariamente à ordem em que foram digitadas.
    """
    base = validar_dezenas_base(dezenas_base)
    linhas = _como_lista(matriz_posicoes, "matriz_posicoes")
    if not linhas:
        raise ValueError(
            "A matriz está vazia. Informe as linhas reais; nenhuma matriz foi presumida."
        )

    jogos: list[list[int]] = []
    for numero_linha, linha in enumerate(linhas, start=1):
        posicoes = _como_lista(linha, f"matriz_posicoes[{numero_linha - 1}]")
        if len(posicoes) != TAMANHO_JOGO:
            raise ValueError(
                f"A linha {numero_linha} deve conter exatamente 15 posições."
            )
        if any(type(pos) is not int for pos in posicoes):
            raise ValueError(f"A linha {numero_linha} só pode conter índices inteiros.")
        if any(pos < 0 or pos >= TAMANHO_BASE for pos in posicoes):
            raise ValueError(
                f"As posições da linha {numero_linha} devem estar entre 0 e 19."
            )
        if len(set(posicoes)) != TAMANHO_JOGO:
            raise ValueError(f"A linha {numero_linha} contém posições repetidas.")
        jogos.append(sorted(base[pos] for pos in posicoes))
    return jogos


def _validar_jogos(
    dezenas_base: tuple[int, ...], jogos: Iterable[Iterable[int]]
) -> tuple[tuple[int, ...], ...]:
    """Valida que cada jogo tem 15 dezenas únicas da base escolhida."""
    linhas = _como_lista(jogos, "jogos")
    if not linhas:
        raise ValueError("Informe pelo menos um jogo para auditar.")

    base_set = set(dezenas_base)
    jogos_validados: list[tuple[int, ...]] = []
    for numero_jogo, jogo in enumerate(linhas, start=1):
        dezenas = _como_lista(jogo, f"jogos[{numero_jogo - 1}]")
        if len(dezenas) != TAMANHO_JOGO:
            raise ValueError(f"O jogo {numero_jogo} deve conter exatamente 15 dezenas.")
        if any(type(n) is not int for n in dezenas):
            raise ValueError(f"O jogo {numero_jogo} só pode conter números inteiros.")
        if len(set(dezenas)) != TAMANHO_JOGO:
            raise ValueError(f"O jogo {numero_jogo} contém dezenas repetidas.")
        if not set(dezenas).issubset(base_set):
            raise ValueError(
                f"O jogo {numero_jogo} contém dezenas fora das 20 dezenas-base."
            )
        jogos_validados.append(tuple(sorted(dezenas)))
    return tuple(jogos_validados)


def auditar_fechamento(
    dezenas_base: Iterable[int],
    jogos: Iterable[Iterable[int]],
    alvo: int = ALVO_PADRAO,
) -> dict[str, Any]:
    """Testa todos os sorteios de 15 entre as 20 dezenas-base.

    O resultado é uma cobertura combinatória condicional ao universo de
    C(20, 15) cenários. Não é uma previsão nem uma garantia de prêmio.
    """
    base = validar_dezenas_base(dezenas_base)
    jogos_validados = _validar_jogos(base, jogos)
    if type(alvo) is not int or not 0 <= alvo <= TAMANHO_JOGO:
        raise ValueError("O alvo deve ser um inteiro entre 0 e 15.")

    indice = {dezena: posicao for posicao, dezena in enumerate(base)}
    mascaras_jogos = [
        sum(1 << indice[dezena] for dezena in jogo) for jogo in jogos_validados
    ]
    distribuicao = {acertos: 0 for acertos in range(TAMANHO_JOGO + 1)}

    for posicoes_sorteadas in combinations(range(TAMANHO_BASE), TAMANHO_JOGO):
        mascara_sorteio = sum(1 << posicao for posicao in posicoes_sorteadas)
        melhor_acerto = max(
            (mascara_sorteio & mascara_jogo).bit_count()
            for mascara_jogo in mascaras_jogos
        )
        distribuicao[melhor_acerto] += 1

    total_cenarios = comb(TAMANHO_BASE, TAMANHO_JOGO)
    cenarios_com_alvo = sum(
        quantidade
        for acertos, quantidade in distribuicao.items()
        if acertos >= alvo
    )
    pior_acerto = min(
        acertos for acertos, quantidade in distribuicao.items() if quantidade
    )

    return {
        "quantidade_de_jogos": len(jogos_validados),
        "cenarios_avaliados": total_cenarios,
        "pior_acerto_observado": pior_acerto,
        "alvo_de_acertos": alvo,
        "cenarios_com_alvo": cenarios_com_alvo,
        "percentual_de_cenarios_com_alvo": 100 * cenarios_com_alvo / total_cenarios,
        "cobertura_total_do_alvo_no_universo_testado": cenarios_com_alvo == total_cenarios,
        "distribuicao_do_melhor_acerto": distribuicao,
        "universo": "todos os sorteios de 15 dezenas dentro das 20 dezenas-base",
    }


def carregar_configuracao(caminho: str | Path) -> tuple[list[int], list[list[int]]]:
    """Lê JSON com dezenas_base e matriz_posicoes e constrói os jogos."""
    arquivo = Path(caminho)
    try:
        with arquivo.open("r", encoding="utf-8") as entrada:
            dados = json.load(entrada)
    except OSError as exc:
        raise ValueError(f"Não foi possível abrir {arquivo}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON inválido em {arquivo}: {exc}") from exc

    if not isinstance(dados, dict):
        raise ValueError("O arquivo JSON deve conter um objeto.")
    if "dezenas_base" not in dados or "matriz_posicoes" not in dados:
        raise ValueError(
            "O JSON precisa conter as chaves 'dezenas_base' e 'matriz_posicoes'."
        )
    base = list(validar_dezenas_base(dados["dezenas_base"]))
    jogos = gerar_jogos(base, dados["matriz_posicoes"])
    return base, jogos


def carregar_matriz_posicoes(caminho: str | Path) -> list[list[int]]:
    """Lê uma matriz explícita em JSON, como array ou chave matriz_posicoes."""
    arquivo = Path(caminho)
    try:
        with arquivo.open("r", encoding="utf-8") as entrada:
            dados = json.load(entrada)
    except OSError as exc:
        raise ValueError(f"Não foi possível abrir {arquivo}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"JSON inválido em {arquivo}: {exc}") from exc
    if isinstance(dados, dict):
        if "matriz_posicoes" not in dados:
            raise ValueError("O JSON da matriz precisa conter 'matriz_posicoes'.")
        dados = dados["matriz_posicoes"]
    return _como_lista(dados, "matriz_posicoes")


def exportar_jogos_csv(jogos: Iterable[Iterable[int]], caminho: str | Path) -> None:
    """Exporta jogos já fornecidos/gerados a partir da matriz para CSV."""
    linhas = _como_lista(jogos, "jogos")
    if not linhas:
        raise ValueError("Não há jogos para exportar.")
    with Path(caminho).open("w", encoding="utf-8", newline="") as saida:
        escritor = csv.writer(saida)
        escritor.writerow(["jogo", *[f"dezena_{i:02d}" for i in range(1, 16)]])
        for numero, jogo in enumerate(linhas, start=1):
            dezenas = _como_lista(jogo, f"jogos[{numero - 1}]")
            if (
                len(dezenas) != TAMANHO_JOGO
                or any(type(n) is not int for n in dezenas)
                or any(n < 1 or n > TOTAL_DEZENAS_LOTOFACIL for n in dezenas)
                or len(set(dezenas)) != TAMANHO_JOGO
            ):
                raise ValueError(f"O jogo {numero} precisa conter 15 dezenas inteiras.")
            escritor.writerow([numero, *dezenas])


def _imprimir_relatorio(resultado: dict[str, Any], jogos: list[list[int]]) -> None:
    print("--- JOGOS GERADOS ---")
    for numero, jogo in enumerate(jogos, start=1):
        texto = " ".join(f"{dezena:02d}" for dezena in jogo)
        print(f"Jogo {numero:02d}: {texto}")

    print("\n--- AUDITORIA COMBINATÓRIA EXAUSTIVA ---")
    print(f"Jogos avaliados: {resultado['quantidade_de_jogos']}")
    print(f"Cenários avaliados: {resultado['cenarios_avaliados']:,}".replace(",", "."))
    print(f"Pior acerto observado: {resultado['pior_acerto_observado']} pontos")
    print(
        f"Cenários com {resultado['alvo_de_acertos']} ou mais: "
        f"{resultado['cenarios_com_alvo']:,} / {resultado['cenarios_avaliados']:,} "
        f"({resultado['percentual_de_cenarios_com_alvo']:.2f}%)".replace(",", ".")
    )
    status = "SIM" if resultado["cobertura_total_do_alvo_no_universo_testado"] else "NÃO"
    print(f"Cobertura de todos os cenários para o alvo: {status}")
    print("Distribuição do melhor acerto:")
    for acertos, quantidade in resultado["distribuicao_do_melhor_acerto"].items():
        if quantidade:
            print(f"  {acertos} pontos: {quantidade:,}".replace(",", "."))
    print(
        "\nLimite importante: a auditoria só cobre sorteios formados pelas 20 dezenas-base. "
        "Não garante prêmio, resultado em um concurso real ou retorno financeiro."
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Audita os cenários a partir de uma matriz explícita em JSON; não inventa jogos."
        )
    )
    parser.add_argument(
        "configuracao",
        nargs="?",
        help="JSON completo com dezenas_base e matriz_posicoes (modo alternativo)",
    )
    parser.add_argument(
        "--dezenas",
        nargs=TAMANHO_BASE,
        type=int,
        metavar="N",
        help="20 dezenas-base (use junto com --matriz)",
    )
    parser.add_argument(
        "--matriz",
        help="arquivo JSON com matriz_posicoes explícita; obrigatório com --dezenas",
    )
    parser.add_argument(
        "--alvo",
        type=int,
        default=ALVO_PADRAO,
        help="pontuação mínima a auditar (padrão: 12)",
    )
    parser.add_argument(
        "--exportar", metavar="CSV", help="exporta os jogos para um arquivo CSV"
    )
    args = parser.parse_args(argv)

    try:
        if args.configuracao:
            if args.dezenas is not None or args.matriz:
                parser.error("Use o JSON completo ou --dezenas com --matriz, não ambos.")
            base, jogos = carregar_configuracao(args.configuracao)
        else:
            if args.dezenas is None or not args.matriz:
                parser.error(
                    "Informe CONFIGURACAO ou use --dezenas com --matriz explícita."
                )
            base = list(validar_dezenas_base(args.dezenas))
            matriz = carregar_matriz_posicoes(args.matriz)
            jogos = gerar_jogos(base, matriz)
        resultado = auditar_fechamento(base, jogos, alvo=args.alvo)
        if args.exportar:
            exportar_jogos_csv(jogos, args.exportar)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))

    _imprimir_relatorio(resultado, jogos)
    if args.exportar:
        print(f"\nCSV exportado: {args.exportar}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
