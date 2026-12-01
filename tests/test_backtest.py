import csv
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from src.backtest import executar_backtest

CAMPOS = [
    "concurso",
    "data",
    "dezenas",
    "custo_aposta",
    "moeda",
    "premio_11",
    "premio_12",
    "premio_13",
    "premio_14",
    "premio_15",
]
BASE = list(range(1, 21))
JOGO = list(range(1, 16))


def escrever_csv(caminho: Path, linhas: list[dict[str, str]]) -> None:
    with caminho.open("w", encoding="utf-8", newline="") as arquivo:
        escritor = csv.DictWriter(arquivo, fieldnames=CAMPOS)
        escritor.writeheader()
        escritor.writerows(linhas)


def linha(concurso: str, dezenas: str, **alteracoes: str) -> dict[str, str]:
    dados = {
        "concurso": concurso,
        "data": "2026-11-01",
        "dezenas": dezenas,
        "custo_aposta": "3.50",
        "moeda": "BRL",
        "premio_11": "10.00",
        "premio_12": "20.00",
        "premio_13": "30.00",
        "premio_14": "40.00",
        "premio_15": "50.00",
    }
    dados.update(alteracoes)
    return dados


class BacktestTests(unittest.TestCase):
    def test_calcula_investimento_pagamento_roi_e_frequencia(self):
        sorteio_15 = ";".join(map(str, range(1, 16)))
        sorteio_14 = ";".join([*map(str, range(1, 15)), "21"])
        with tempfile.TemporaryDirectory() as diretorio:
            caminho = Path(diretorio) / "historico.csv"
            escrever_csv(caminho, [linha("100", sorteio_15), linha("101", sorteio_14)])
            resultado = executar_backtest(caminho, BASE, [JOGO, JOGO])

        self.assertEqual(resultado["concursos_avaliados"], 2)
        self.assertEqual(resultado["concursos_com_sorteio_na_base"], 1)
        self.assertEqual(resultado["frequencia_condicao_na_base"], Decimal("0.5"))
        self.assertEqual(resultado["investimento_total"], Decimal("14.00"))
        self.assertEqual(resultado["premio_total"], Decimal("180.00"))
        self.assertEqual(resultado["saldo_liquido_total"], Decimal("166.00"))
        self.assertEqual(resultado["roi_total"], Decimal("166.00") / Decimal("14.00"))
        self.assertEqual(
            resultado["resultados_por_concurso"][0]["pagamento_por_faixa"][15],
            Decimal("100.00"),
        )
        self.assertEqual(
            resultado["resultados_por_concurso"][1]["ganhadores_por_faixa"][14], 2
        )

    def test_rejeita_csv_sem_colunas_de_premios(self):
        with tempfile.TemporaryDirectory() as diretorio:
            caminho = Path(diretorio) / "incompleto.csv"
            caminho.write_text("concurso,data\n1,2026-11-01\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Colunas obrigatórias ausentes"):
                executar_backtest(caminho, BASE, [JOGO])

    def test_rejeita_custo_zero_e_concurso_duplicado(self):
        sorteio = ";".join(map(str, range(1, 16)))
        with tempfile.TemporaryDirectory() as diretorio:
            caminho = Path(diretorio) / "historico.csv"
            escrever_csv(caminho, [linha("100", sorteio, custo_aposta="0")])
            with self.assertRaisesRegex(ValueError, "maior que zero"):
                executar_backtest(caminho, BASE, [JOGO])
            escrever_csv(caminho, [linha("100", sorteio), linha("100", sorteio)])
            with self.assertRaisesRegex(ValueError, "concurso repetido"):
                executar_backtest(caminho, BASE, [JOGO])

    def test_rejeita_moedas_mistas(self):
        sorteio = ";".join(map(str, range(1, 16)))
        with tempfile.TemporaryDirectory() as diretorio:
            caminho = Path(diretorio) / "historico.csv"
            escrever_csv(
                caminho,
                [linha("100", sorteio), linha("101", sorteio, moeda="USD")],
            )
            with self.assertRaisesRegex(ValueError, "mistura moedas"):
                executar_backtest(caminho, BASE, [JOGO])


if __name__ == "__main__":
    unittest.main()
