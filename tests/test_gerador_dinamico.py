import unittest
from itertools import combinations

from src.gerador_dinamico import gerar_cobertura_gulosa


class GeradorDinamicoTests(unittest.TestCase):
    def test_base_de_15_tem_uma_cobertura_exata(self):
        resultado = gerar_cobertura_gulosa(range(1, 16), alvo=15, max_jogos=1)
        self.assertTrue(resultado["cobertura_completa"])
        self.assertEqual(resultado["total_cenarios"], 1)
        self.assertEqual(resultado["jogos"], [list(range(1, 16))])

    def test_limite_de_jogos_reporta_cobertura_parcial(self):
        resultado = gerar_cobertura_gulosa(
            range(1, 17), alvo=15, max_jogos=2, limite_candidatos=None
        )
        self.assertFalse(resultado["cobertura_completa"])
        self.assertEqual(resultado["cenarios_cobertos"], 2)
        self.assertEqual(resultado["total_cenarios"], 16)
        self.assertEqual(resultado["motivo_parada"], "limite_de_jogos_atingido")

    def test_limite_de_candidatos_e_reportado_e_a_cobertura_e_verificavel(self):
        base = tuple(range(1, 18))
        resultado = gerar_cobertura_gulosa(
            base, alvo=14, max_jogos=3, limite_candidatos=4
        )
        self.assertEqual(resultado["candidatos_considerados"], 4)
        self.assertFalse(resultado["pool_de_candidatos_completo"])
        cenarios = list(combinations(base, 15))
        cobertos = sum(
            any(len(set(jogo) & set(cenario)) >= 14 for jogo in resultado["jogos"])
            for cenario in cenarios
        )
        self.assertEqual(resultado["cenarios_cobertos"], cobertos)

    def test_base_de_21_e_limite_de_cenarios_sao_explicitos(self):
        resultado = gerar_cobertura_gulosa(
            range(1, 22), alvo=9, max_jogos=1, limite_candidatos=2
        )
        self.assertEqual(resultado["total_cenarios"], 54264)
        self.assertTrue(resultado["cobertura_completa"])
        with self.assertRaisesRegex(ValueError, "acima do limite"):
            gerar_cobertura_gulosa(
                range(1, 22), alvo=12, max_jogos=1, limite_cenarios=100
            )

    def test_rejeita_parametros_invalidos(self):
        with self.assertRaisesRegex(ValueError, "pelo menos 15"):
            gerar_cobertura_gulosa(range(1, 15), alvo=12)
        with self.assertRaisesRegex(ValueError, "repetidas"):
            gerar_cobertura_gulosa([*range(1, 16), 1], alvo=12)
        with self.assertRaisesRegex(ValueError, "inteiro entre 1 e 15"):
            gerar_cobertura_gulosa(range(1, 16), alvo=0)
        with self.assertRaisesRegex(ValueError, "max_jogos"):
            gerar_cobertura_gulosa(range(1, 16), alvo=12, max_jogos=0)


if __name__ == "__main__":
    unittest.main()
