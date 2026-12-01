# Lotofácil Lab

Ferramentas em Python para auditar coberturas combinatórias, experimentar uma heurística gulosa e calcular resultados históricos a partir de dados fornecidos pelo usuário.

> **Limite essencial:** a auditoria de 15.504 cenários considera somente sorteios cujas 15 dezenas estejam dentro das 20 dezenas-base escolhidas. Isso não prova que um concurso futuro satisfará essa condição, não garante prêmio no sorteio real e não representa expectativa de lucro.

## Estado da matriz

A matriz real de 10 jogos não foi fornecida. O repositório não inventa nem inclui uma `MATRIZ_20_10`, e os testes não afirmam que exista uma garantia de 12 pontos. A auditoria e a CLI exigem que a matriz seja informada explicitamente em JSON.

## Instalação e qualidade

Requer Python 3.11 ou superior.

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
python -m ruff check .
```

O GitHub Actions executa pytest e Ruff em cada push e pull request direcionado à branch `main`.

## Auditoria e exportação CSV

Crie um JSON com `dezenas_base` (20 dezenas distintas de 1 a 25) e `matriz_posicoes` (uma ou mais linhas; cada linha contém 15 índices distintos de 0 a 19). Os índices correspondem à base ordenada em ordem crescente. Por exemplo, a forma do arquivo é:

```json
{
  "dezenas_base": ["substitua pelos 20 números escolhidos"],
  "matriz_posicoes": ["substitua por cada linha real de 15 índices"]
}
```

O trecho acima é apenas um esqueleto documental e **não é JSON executável nem uma matriz**; substitua os valores por uma configuração real antes de rodar.

```bash
python -m src.fechamentos fechamento.json --alvo 12 --exportar jogos.csv
```

Também é possível digitar a base diretamente e apontar um JSON de matriz, que pode ser um array de linhas ou um objeto com a chave `matriz_posicoes`:

```bash
python -m src.fechamentos --dezenas 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 --matriz matriz.json --alvo 12 --exportar jogos.csv
```

Nesse modo, `matriz.json` precisa conter as linhas reais de 15 índices. Sem uma matriz explícita, a CLI encerra com erro; não cria nem presume jogos.

O programa rejeita matriz vazia, linhas incompletas e posições duplicadas. O CSV tem um bilhete por linha. A auditoria usa máscaras de bits e `int.bit_count()` para contar acertos nos 15.504 cenários condicionais.

## Gerador dinâmico guloso

`src.gerador_dinamico.py` oferece `gerar_cobertura_gulosa(base, alvo, max_jogos=25, ...)`. O método é uma heurística gulosa de cobertura, não uma busca por quantidade mínima ótima de jogos. A resposta informa quantidade de cenários cobertos, descobertos, tamanho do conjunto de candidatos e motivo de parada; `cobertura_completa` só é `true` quando nenhum cenário enumerado ficou descoberto.

Por padrão, bases que geram até 2.000 cenários usam o conjunto completo de candidatos; acima desse tamanho, são avaliados os primeiros 128 candidatos em ordem lexicográfica. O universo de cenários é limitado a 100.000 por padrão. Portanto, a execução para 21 dezenas é limitada e pode terminar com cobertura parcial; amplie limites com cuidado. Um resultado completo prova cobertura apenas para a base/alvo testados, não lucro nem desempenho futuro.

## Backtest histórico

`src/backtest.py` recebe a base, os bilhetes e um CSV histórico. O CSV precisa ter estas colunas:

```text
concurso,data,dezenas,custo_aposta,moeda,premio_11,premio_12,premio_13,premio_14,premio_15
```

`dezenas` contém os 15 números separados por `;`; `data` usa `AAAA-MM-DD`. `custo_aposta` é o custo histórico de **um bilhete simples**. Cada `premio_N` precisa ser o valor recebido por **um bilhete vencedor** naquela faixa, e não o rateio total da faixa. Os valores devem estar todos na mesma moeda, com decimais em notação aceita por `Decimal` (por exemplo `3.50`). Não há busca, conferência ou preenchimento automático de dados da Caixa; registre as fontes dos dados no seu processo externo.

A soma de prêmios é o número de bilhetes vencedores da matriz em cada faixa multiplicado pelo prêmio informado por bilhete. A frequência da condição informa quantos concursos tiveram todas as 15 dezenas no conjunto-base dividido pelo total de concursos válidos. Sorteios fora da base contam como condição falsa, mas seus acertos e pagamentos ainda são simulados com os números informados.

O ROI reportado é **histórico e condicionado ao CSV** (`saldo líquido / investimento`), não uma previsão, recomendação de aposta ou promessa de retorno. O módulo não presume preço atual, prêmio futuro nem a matriz ausente.

## Backup

O ZIP anterior foi preservado sem alteração em `backups/2026-12-01-before-next-improvements.zip`.
