# Histórico canônico da Lotofácil

`historico.csv` é o conjunto versionado de resultados oficiais usados para análise descritiva. O esquema é `concurso;data;dezenas`: data em ISO (`AAAA-MM-DD`) e 15 dezenas distintas, ordenadas e com dois dígitos. Não inclui custo de aposta nem rateios/prêmios, que não são necessários para descrição estatística.

## Fonte e atribuição

A base inicial foi obtida no [CSV direto da ValueFinal](https://valorfinal.com.br/dados/loterias/lotofacil.csv), cuja [página de descrição](https://valorfinal.com.br/dados/loteria-lotofacil) declara a Caixa como fonte primária, atualização automática e licença [Creative Commons Atribuição 4.0 Internacional (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/deed.pt_BR). A ValueFinal é atribuída como fonte de distribuição; os concursos novos também são comparados com a [API oficial individual da Caixa](https://servicebus2.caixa.gov.br/portaldeloterias/api/lotofacil/{concurso}).

Na importação inicial de 02/12/2026, o CSV direto continha os concursos 1 a 3843 e passou por validação completa de continuidade, datas e dezenas. As pontas foram conferidas nas rotas individuais da Caixa: concurso 1 (29/09/2003) e concurso 3843 (01/12/2026). O SHA-256 do arquivo original baixado foi `7f61f452d961c818bd8d2ef05e83293b8e27018334c319a50857ec94a649ba8b`; a cópia local foi normalizada para este esquema canônico.

A página HTML da ValueFinal estava atrás do CSV (indicava 3829), então a atualização inicial usou o arquivo CSV direto e a validação do próprio conteúdo, não a data mostrada no HTML. Um repositório GitHub alternativo consultado estava atrás, até o concurso 3246, e foi descartado como feed atual.

## Validação e atualização

`python -m src.historico validar --arquivo data/historico.csv` verifica a sequência desde o concurso 1, sem lacunas, duplicatas ou regressões, e valida a data e as dezenas de cada linha.

`python -m src.historico atualizar --arquivo data/historico.csv` baixa novamente o CSV. O programa bloqueia regressões, conflitos com concursos já versionados e feeds que estejam atrás de um próximo concurso já disponível na rota oficial individual. Cada concurso novo do feed precisa coincidir em número, data e dezenas com a Caixa; o arquivo é gravado atomicamente só depois de todas as verificações. Em indisponibilidade, erro HTTP, sequência incompleta ou divergência, a atualização falha sem alterar a base.

A rota geral de “último concurso” da Caixa pode estar em cache e atrasada; por isso, a checagem usa o número exato de cada concurso, não apenas essa rota geral. Um runner pode ter acesso de rede diferente do ambiente de desenvolvimento. Se a Caixa bloquear a chamada, a execução diária não persistirá registros não verificados.

A fonte distribuída pode corrigir ou demorar a publicar um concurso. Correções retroativas são deliberadamente bloqueadas para revisão explícita; não são aplicadas silenciosamente. Até 02/12/2026, a cobertura validada é 1–3843. A workflow diária tem agendamento para 23h30 no horário de Brasília (02h30 UTC do dia seguinte); o GitHub pode atrasar a execução agendada.
