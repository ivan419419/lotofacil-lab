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

## Histórico, validação e análise descritiva

`data/historico.csv` é a base canônica versionada, sem campos financeiros, com concursos desde o 1. A proveniência, atribuição CC BY 4.0 e limitações da fonte estão em [`data/README.md`](data/README.md). A versão inicial cobre os concursos 1–3843 (último resultado de 01/12/2026).

`python -m src.historico validar` verifica a sequência, as datas e as 15 dezenas de cada linha. `python -m src.analise_descritiva` valida a base e grava `data/analise_descritiva.json` com frequência das 25 dezenas, paridade, distribuição de somas, atrasos, repetição entre concursos consecutivos e comparação hipergeométrica teórica. O resumo também é salvo no notebook antes de qualquer backtest.

A análise é descritiva e pode apoiar a calibração de filtros; não prevê concursos. Como os sorteios são independentes, frequências, atrasos, paridade, somas e repetições observadas não alteram a probabilidade individual de nenhum volante.

`.github/workflows/atualiza-historico.yml` tenta atualizar diariamente às 23h30 de Brasília (02h30 UTC). A rotina baixa o CSV direto, valida todo o histórico, verifica cada concurso novo na rota individual oficial da Caixa e confere se a Caixa já publicou algum concurso que o feed ainda não trouxe. Só depois dessas verificações grava a base e recalcula o JSON; sem concurso novo não cria commit nem alteração no resumo. Fonte indisponível, regressão, lacuna ou divergência bloqueia a gravação. Essa workflow usa apenas GitHub Actions para dados: não inicia Kaggle, backtest ou fechamento. A persistência exige que Actions possa gravar conteúdo no repositório e que as regras de branch permitam o commit automatizado.

## Integração Telegram, GitHub Actions e Kaggle

O comando privado `/executar` chega a `api/telegram.py` na Vercel, que valida o webhook e dispara `kaggle-run.yml`. O workflow submete o notebook privado em CPU, guarda o número exato da versão, aguarda a conclusão no Kaggle, baixa e valida `resultado-lotofacil.zip` e faz **um único envio** ao chat configurado. O token do bot fica somente no secret `TELEGRAM_BOT_TOKEN` do GitHub Actions; o notebook não envia mensagens e não precisa dos secrets do Telegram no Kaggle. A Vercel não roda o backtest nem recebe os arquivos.

O notebook clona o repositório, valida `data/historico.csv` desde o concurso 1 e salva a análise descritiva e as frequências em `/kaggle/working/lotofacil-lab-output` antes de qualquer backtest. O backtest só é executado se o dataset privado anexado incluir **ambos** `historico_financeiro.csv` e `fechamento.json` reais; sem esse par, o notebook preserva a análise e pula a etapa. A base canônica não contém custos nem prêmios. O ZIP e os arquivos originais continuam disponíveis na saída da versão do notebook no Kaggle, inclusive se o download ou o envio ao Telegram falhar. O ZIP enviado é limitado a 45 MiB.

A espera no Actions tem limite de 325 minutos (job de 340 minutos); se o Kaggle demorar mais, o job falha sem enviar, e deve-se consultar a versão no Kaggle. Uma falha de rede durante o envio pode deixar o resultado ambíguo: confira o chat e o histórico do Actions antes de repetir, para evitar mensagens duplicadas. O workflow não faz repetição automática de envio. A serialização do workflow não impede disparos externos ao GitHub, e não existe armazenamento persistente de idempotência para reentregas do webhook: confira o histórico antes de reenviar `/executar`.

Configuração:

1. Na Vercel, use `TELEGRAM_WEBHOOK_SECRET`, `TELEGRAM_ALLOWED_CHAT_ID` e `GITHUB_ACTIONS_TOKEN` conforme `.env.example`. O token GitHub deve ter escopo limitado a este repositório e `Actions: write`. Não é necessário colocar o token do bot na Vercel.
2. Em Settings → Secrets and variables → Actions do GitHub, configure `KAGGLE_API_TOKEN` e `TELEGRAM_BOT_TOKEN` como **secrets**; `KAGGLE_KERNEL_ID` e `TELEGRAM_CHAT_ID` como **variables**. `KAGGLE_DATASET_ID` é opcional. A credencial Kaggle precisa permitir submeter, consultar o status e baixar a saída do notebook privado.
3. No Kaggle, mantenha o dataset privado e anexe `historico_financeiro.csv` e `fechamento.json` somente quando quiser executar o backtest opcional. Não é necessário alterar os secrets do Kaggle. A saída por versão também pode ser acessada via [Kaggle CLI](https://github.com/Kaggle/kaggle-cli/blob/main/docs/kernels.md).
4. O webhook deve apontar para `https://<seu-projeto>.vercel.app/api/telegram`, com o mesmo segredo de `TELEGRAM_WEBHOOK_SECRET` como `secret_token` do [Telegram setWebhook](https://core.telegram.org/bots/api#setwebhook).

A análise é descritiva, não prevê concursos e não altera a probabilidade individual de um volante. A rotina diária do histórico permanece separada e não inicia o Kaggle.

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

`src/backtest.py` recebe a base, os bilhetes e um CSV financeiro histórico. `data/historico.csv` é somente descritivo, não tem dados financeiros e não pode ser usado diretamente no backtest. Quando a etapa opcional do notebook for desejada, o arquivo separado `historico_financeiro.csv` precisa ter estas colunas:

```text
concurso,data,dezenas,custo_aposta,moeda,premio_11,premio_12,premio_13,premio_14,premio_15
```

`dezenas` contém os 15 números separados por `;`; `data` usa `AAAA-MM-DD`. `custo_aposta` é o custo histórico de **um bilhete simples**. Cada `premio_N` precisa ser o valor recebido por **um bilhete vencedor** naquela faixa, e não o rateio total da faixa. Os valores devem estar todos na mesma moeda, com decimais em notação aceita por `Decimal` (por exemplo `3.50`). O módulo de backtest não busca nem valida os campos financeiros; registre a fonte desses valores. A ingestão e validação do CSV canônico sem valores financeiros está descrita na seção anterior.

A soma de prêmios é o número de bilhetes vencedores da matriz em cada faixa multiplicado pelo prêmio informado por bilhete. A frequência da condição informa quantos concursos tiveram todas as 15 dezenas no conjunto-base dividido pelo total de concursos válidos. Sorteios fora da base contam como condição falsa, mas seus acertos e pagamentos ainda são simulados com os números informados.

O ROI reportado é **histórico e condicionado ao CSV** (`saldo líquido / investimento`), não uma previsão, recomendação de aposta ou promessa de retorno. O módulo não presume preço atual, prêmio futuro nem a matriz ausente.

## Backup

O ZIP anterior foi preservado sem alteração em `backups/2026-12-01-before-next-improvements.zip`.
