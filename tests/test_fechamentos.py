import csv
import json
import tempfile
import unittest
from pathlib import Path

from src.fechamentos import (
    auditar_fechamento,
    gerar_jogos,
    main,
    validar_dezenas_base,
)


class FechamentosTests(unittest.TestCase):
    def setUp(self):
        self.base = list(range(1, 21))

    def test_posicoes_sao_aplicadas_a_base_ordenada(self):
        base_desordenada = list(reversed(self.base))
        posicoes = [list(range(15))]
        self.assertEqual(gerar_jogos(base_desordenada, posicoes), [list(range(1, 16))])

    def test_rejeita_base_com_dezena_repetida(self):
        base_repetida = self.base[:-1] + [self.base[0]]
        with self.assertRaisesRegex(ValueError, "repetições"):
            validar_dezenas_base(base_repetida)

    def test_rejeita_matriz_vazia_ou_linha_invalida(self):
        with self.assertRaisesRegex(ValueError, "matriz está vazia"):
            gerar_jogos(self.base, [])
        with self.assertRaisesRegex(ValueError, "exatamente 15 posições"):
            gerar_jogos(self.base, [list(range(14))])

    def test_audita_todos_os_cenarios_e_contagem_conhecida(self):
        # Um único jogo fixo de 15 dezenas tem distribuição hipergeométrica
        # conhecida; serve como referência independente para a exaustão.
        jogo = [list(range(1, 16))]
        resultado = auditar_fechamento(self.base, jogo, alvo=12)

        esperada = {acertos: 0 for acertos in range(16)}
        esperada.update({10: 3003, 11: 6825, 12: 4550, 13: 1050, 14: 75, 15: 1})
        self.assertEqual(resultado["cenarios_avaliados"], 15504)
        self.assertEqual(resultado["pior_acerto_observado"], 10)
        self.assertEqual(resultado["cenarios_com_alvo"], 5676)
        self.assertFalse(resultado["cobertura_total_do_alvo_no_universo_testado"])
        self.assertEqual(resultado["distribuicao_do_melhor_acerto"], esperada)

    def test_rejeita_jogo_com_dezena_fora_da_base(self):
        jogo = list(range(1, 15)) + [21]
        with self.assertRaisesRegex(ValueError, "fora das 20"):
            auditar_fechamento(self.base, [jogo])

    def test_cli_exporta_csv_a_partir_de_matriz_explicita(self):
        with tempfile.TemporaryDirectory() as diretorio:
            pasta = Path(diretorio)
            configuracao = pasta / "fechamento.json"
            exportacao = pasta / "jogos.csv"
            configuracao.write_text(
                json.dumps(
                    {
                        "dezenas_base": self.base,
                        "matriz_posicoes": [list(range(15))],
                    }
                ),
                encoding="utf-8",
            )

            self.assertEqual(
                main([str(configuracao), "--exportar", str(exportacao)]), 0
            )
            with exportacao.open(encoding="utf-8", newline="") as arquivo:
                linhas = list(csv.reader(arquivo))

        self.assertEqual(len(linhas), 2)
        self.assertEqual(linhas[0][0], "jogo")
        self.assertEqual(linhas[1][0], "1")
        self.assertEqual(linhas[1][1:], [str(n) for n in range(1, 16)])

    def test_cli_recebe_dezenas_no_terminal_com_matriz_separada(self):
        with tempfile.TemporaryDirectory() as diretorio:
            pasta = Path(diretorio)
            matriz = pasta / "matriz.json"
            exportacao = pasta / "jogos.csv"
            matriz.write_text(json.dumps([list(range(15))]), encoding="utf-8")
            argumentos = [
                "--dezenas",
                *map(str, self.base),
                "--matriz",
                str(matriz),
                "--exportar",
                str(exportacao),
            ]

            self.assertEqual(main(argumentos), 0)
            with exportacao.open(encoding="utf-8", newline="") as arquivo:
                linhas = list(csv.reader(arquivo))

        self.assertEqual(len(linhas), 2)
        self.assertEqual(linhas[1][1:], [str(n) for n in range(1, 16)])


if __name__ == "__main__":
    unittest.main()
