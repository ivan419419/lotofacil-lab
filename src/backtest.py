"""Backtest histórico de uma matriz Lotofácil com premissas explícitas.

CSV esperado: concurso,data,dezenas,custo_aposta,moeda,premio_11,...,premio_15.
``dezenas`` usa 15 números separados por ponto e vírgula. Cada ``premio_N``
precisa ser o valor pago por bilhete vencedor daquela faixa (não o pool total).
O módulo não baixa nem valida a procedência dos dados; ROI histórico não é uma
previsão de lucro futuro ou recomendação de aposta.
"""

from __future__ import annotations

import csv
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Iterable

from src.fechamentos import (
    TAMANHO_JOGO,
    TOTAL_DEZENAS_LOTOFACIL,
    _validar_jogos,
    validar_dezenas_base,
)

FAIXAS = tuple(range(11, 16))
COLUNAS_OBRIGATORIAS = (
    "concurso",
    "data",
    "dezenas",
    "custo_aposta",
    "moeda",
    *(f"premio_{faixa}" for faixa in FAIXAS),
)


def _dinheiro(valor: str | None, nome: str, *, estritamente_positivo: bool = False) -> Decimal:
    if valor is None or not valor.strip():
        raise ValueError(f"Campo monetário ausente: {nome}.")
    try:
        quantia = Decimal(valor.strip())
    except InvalidOperation as exc:
        raise ValueError(f"Valor monetário inválido em {nome}: {valor!r}.") from exc
    if not quantia.is_finite() or quantia < 0:
        raise ValueError(f"{nome} deve ser um valor finito e não negativo.")
    if estritamente_positivo and quantia <= 0:
        raise ValueError(f"{nome} deve ser maior que zero.")
    return quantia


def _dezenas_sorteadas(valor: str | None, numero_linha: int) -> tuple[int, ...]:
    if valor is None:
        raise ValueError(f"Linha {numero_linha}: campo dezenas ausente.")
    try:
        numeros = [int(parte.strip()) for parte in valor.split(";") if parte.strip()]
    except ValueError as exc:
        raise ValueError(f"Linha {numero_linha}: dezenas inválidas.") from exc
    if len(numeros) != TAMANHO_JOGO or len(set(numeros)) != TAMANHO_JOGO:
        raise ValueError(f"Linha {numero_linha}: informe 15 dezenas distintas.")
    if any(n < 1 or n > TOTAL_DEZENAS_LOTOFACIL for n in numeros):
        raise ValueError(f"Linha {numero_linha}: dezenas devem estar entre 1 e 25.")
    return tuple(sorted(numeros))


def executar_backtest(
    caminho_csv: str | Path,
    dezenas_base: Iterable[int],
    jogos: Iterable[Iterable[int]],
) -> dict[str, Any]:
    """Calcula retorno histórico de bilhetes para os concursos do CSV.

    Cada jogo é tratado como um bilhete simples comprado em cada concurso.
    Pagamentos são ``vencedores_da_matriz_na_faixa * premio_por_bilhete``.
    A frequência da condição usa todos os concursos válidos no CSV como
    denominador; concursos com dezenas fora da base contam como condição falsa,
    mas continuam sendo simulados para as faixas efetivamente acertadas.
    """
    base = validar_dezenas_base(dezenas_base)
    jogos_validados = _validar_jogos(base, jogos)
    arquivo = Path(caminho_csv)

    try:
        entrada = arquivo.open("r", encoding="utf-8-sig", newline="")
    except OSError as exc:
        raise ValueError(f"Não foi possível abrir {arquivo}: {exc}") from exc

    resultados: list[dict[str, Any]] = []
    concursos_vistos: set[str] = set()
    moeda_global: str | None = None
    conjunto_base = set(base)
    jogos_como_conjuntos = [set(jogo) for jogo in jogos_validados]
    with entrada:
        leitor = csv.DictReader(entrada)
        if leitor.fieldnames is None:
            raise ValueError("O CSV está vazio ou não tem cabeçalho.")
        if len(leitor.fieldnames) != len(set(leitor.fieldnames)):
            raise ValueError("O CSV contém nomes de coluna duplicados.")
        faltantes = set(COLUNAS_OBRIGATORIAS) - set(leitor.fieldnames)
        if faltantes:
            raise ValueError(
                "Colunas obrigatórias ausentes: " + ", ".join(sorted(faltantes))
            )

        for numero_linha, linha in enumerate(leitor, start=2):
            concurso = (linha.get("concurso") or "").strip()
            if not concurso:
                raise ValueError(f"Linha {numero_linha}: concurso vazio.")
            if concurso in concursos_vistos:
                raise ValueError(f"Linha {numero_linha}: concurso repetido ({concurso}).")
            concursos_vistos.add(concurso)

            data_texto = (linha.get("data") or "").strip()
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", data_texto):
                raise ValueError(
                    f"Linha {numero_linha}: data deve usar o formato AAAA-MM-DD."
                )
            try:
                data_concurso = date.fromisoformat(data_texto)
            except ValueError as exc:
                raise ValueError(
                    f"Linha {numero_linha}: data deve usar o formato AAAA-MM-DD."
                ) from exc

            sorteio = _dezenas_sorteadas(linha.get("dezenas"), numero_linha)
            custo = _dinheiro(
                linha.get("custo_aposta"),
                f"custo_aposta na linha {numero_linha}",
                estritamente_positivo=True,
            )
            moeda = (linha.get("moeda") or "").strip().upper()
            if not re.fullmatch(r"[A-Z]{3}", moeda):
                raise ValueError(f"Linha {numero_linha}: moeda deve ser código ISO de 3 letras.")
            if moeda_global is not None and moeda != moeda_global:
                raise ValueError("O CSV mistura moedas; converta os valores antes do backtest.")
            moeda_global = moeda
            premios = {
                faixa: _dinheiro(
                    linha.get(f"premio_{faixa}"), f"premio_{faixa} na linha {numero_linha}"
                )
                for faixa in FAIXAS
            }

            ganhadores = {faixa: 0 for faixa in FAIXAS}
            conjunto_sorteio = set(sorteio)
            for jogo in jogos_como_conjuntos:
                acertos = len(jogo & conjunto_sorteio)
                if acertos in ganhadores:
                    ganhadores[acertos] += 1

            investimento = custo * len(jogos_validados)
            pagamentos = {faixa: premios[faixa] * ganhadores[faixa] for faixa in FAIXAS}
            premio_total = sum(pagamentos.values(), start=Decimal("0"))
            saldo = premio_total - investimento
            roi = saldo / investimento
            resultados.append(
                {
                    "concurso": concurso,
                    "data": data_concurso.isoformat(),
                    "quantidade_de_bilhetes": len(jogos_validados),
                    "investimento": investimento,
                    "premio_total": premio_total,
                    "saldo_liquido": saldo,
                    "roi": roi,
                    "sorteio_dentro_da_base": conjunto_sorteio.issubset(conjunto_base),
                    "ganhadores_por_faixa": ganhadores,
                    "pagamento_por_faixa": pagamentos,
                }
            )

    if not resultados:
        raise ValueError("O CSV não contém concursos para simular.")

    total_investido = sum((r["investimento"] for r in resultados), start=Decimal("0"))
    total_premios = sum((r["premio_total"] for r in resultados), start=Decimal("0"))
    saldo_total = total_premios - total_investido
    concursos_na_base = sum(r["sorteio_dentro_da_base"] for r in resultados)
    return {
        "moeda": moeda_global,
        "concursos_avaliados": len(resultados),
        "concursos_com_sorteio_na_base": concursos_na_base,
        "frequencia_condicao_na_base": Decimal(concursos_na_base) / Decimal(len(resultados)),
        "investimento_total": total_investido,
        "premio_total": total_premios,
        "saldo_liquido_total": saldo_total,
        "roi_total": saldo_total / total_investido,
        "resultados_por_concurso": resultados,
        "observacao": (
            "Resultado histórico baseado nos valores do CSV; não é previsão. "
            "Premiações devem ser valores por bilhete vencedor, não pools totais."
        ),
    }
