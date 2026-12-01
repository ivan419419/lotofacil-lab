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

## Integrações preparadas (ainda não ativadas)

O fluxo proposto separa controle e processamento: o comando privado `/executar` no Telegram chega a `api/telegram.py` na Vercel; a função valida o segredo do webhook, o chat autorizado e o `update_id`, e dispara somente o workflow fixo `kaggle-run.yml` via GitHub Actions; o workflow usa o Kaggle CLI para submeter o notebook privado em CPU. A Vercel não roda o backtest nem recebe arquivos da análise. A resposta do webhook usa o mecanismo de resposta da Bot API do Telegram, sem guardar o token do bot na Vercel. Como a função espera a resposta da API do GitHub antes de confirmar o recebimento, a ponte é leve, mas não há garantia de latência abaixo de 1 segundo; a chamada externa tem timeout de 8 segundos.

O workflow não grava entradas ou resultados no repositório. O notebook procura exatamente um `historico.csv` e um `fechamento.json` num dataset Kaggle privado anexado, executa o backtest existente e grava JSON, CSV e ZIP em `/kaggle/working`. Se os segredos opcionais `TELEGRAM_BOT_TOKEN` e `TELEGRAM_CHAT_ID` forem configurados no cofre do notebook Kaggle, o ZIP será enviado ao chat autorizado; o envio é limitado a 45 MiB para ficar abaixo do limite de upload do Bot API na nuvem. Se faltar algum arquivo ou a matriz real, o notebook falha em vez de inventar dados.

**Envio não significa conclusão.** O [Kaggle CLI](https://github.com/Kaggle/kaggle-cli/blob/main/docs/kernels.md) envia a versão do notebook, solicita a execução e retorna após o envio; não fica esperando o backtest remoto terminar. Assim, sucesso do job do GitHub Actions confirma a submissão, não a conclusão da análise. O `timeout-minutes: 15` limita apenas esse job de envio; o processamento segue sujeito aos limites de sessão do Kaggle. Acompanhe a execução na página do notebook ou com `kaggle kernels status <usuario/notebook>`.

O `update_id` do Telegram aparece como identificador técnico no histórico do workflow, mas não existe armazenamento persistente de idempotência nesta arquitetura. Portanto, não há garantia de “executar exatamente uma vez”: se uma resposta ou disparo ficar ambíguo, confira o histórico do GitHub Actions e o status no Kaggle antes de repetir `/executar`; ainda pode haver uma execução duplicada em caso de reentrega.

Para ativar no futuro, configure os valores somente nos painéis privados dos serviços:

1. Na Vercel, importe este repositório e configure `TELEGRAM_WEBHOOK_SECRET`, `TELEGRAM_ALLOWED_CHAT_ID` e `GITHUB_ACTIONS_TOKEN` conforme `.env.example`. O token do GitHub deve ser de escopo fino, limitado a este repositório e com apenas `Actions: write`; essa é a permissão documentada para o endpoint de workflow dispatch do [GitHub REST API](https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event). Não é necessário colocar o token do bot na Vercel.
2. Em Settings → Secrets and variables → Actions do GitHub, configure `KAGGLE_API_TOKEN` como secret e `KAGGLE_KERNEL_ID` e `KAGGLE_DATASET_ID` como variables. A credencial do Kaggle fica no GitHub Actions, não na função Vercel. Se usar OAuth com escopos configuráveis, limite o acesso às permissões de kernel estritamente necessárias (`kernels.update` e `kernels.execute`); não use uma credencial de acesso amplo.
3. No Kaggle, crie um dataset privado com seus próprios `historico.csv` e `fechamento.json`, anexe-o ao notebook e mantenha o notebook privado. Em Add-ons → Secrets, configure `TELEGRAM_BOT_TOKEN` e `TELEGRAM_CHAT_ID` somente se quiser receber o ZIP no Telegram. O [Kaggle CLI](https://github.com/Kaggle/kaggle-cli/blob/main/docs/kernels.md) documenta `kernels push` e `kernels status`, além do acesso a segredos pelo `UserSecretsClient`.
4. Depois da implantação da Vercel, configure o webhook do bot para `https://<seu-projeto>.vercel.app/api/telegram`, usando o mesmo segredo configurado em `TELEGRAM_WEBHOOK_SECRET` como `secret_token` do [Telegram setWebhook](https://core.telegram.org/bots/api#setwebhook). Isso não foi feito nesta preparação.

**Limites e frequência.** Você informou que seu painel mostra 30 horas semanais de GPU disponíveis e pretende executar aproximadamente uma vez por mês. A [documentação do Kaggle sobre uso de GPU](https://www.kaggle.com/docs/efficient-gpu-usage) diz que a cota gratuita padrão é de até 30 horas por semana (às vezes maior conforme a demanda) e que se renova semanalmente; a frequência mensal dá intervalo para essa renovação, mas não conte horas não usadas como saldo acumulável. A documentação de [Notebooks do Kaggle](https://www.kaggle.com/docs/notebooks) informa sessões de até 12 horas em CPU/GPU, até 9 horas em TPU e até 20 GB de saída persistida em `/kaggle/working`. Ela não declara CPU ilimitada. Este projeto usa Python/combinações, não precisa de GPU; o workflow já a deixa desativada.

A função da Vercel é apenas um roteador leve. Os limites oficiais atuais de [Vercel Functions](https://vercel.com/docs/functions/limitations) listam até 300 segundos e 2 GB de memória no plano Hobby, enquanto o runtime tem `/tmp` temporário de até 500 MB, que não persiste entre instâncias ([filesystem do runtime](https://vercel.com/docs/functions/runtimes)). Telegram transporta comandos e resultados pequenos; nenhum desses serviços cria um pool ilimitado e combinado de processamento ou armazenamento. As quotas e condições podem mudar. A execução continua pendente até a configuração e ativação pelos painéis — nenhum token, webhook, notebook remoto ou recurso de serviço foi criado ou ativado por este commit.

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
