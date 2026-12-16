# positions: posições diárias por conta

Responsável pelo processamento econômico diário e por guardar o único fechamento corrente, as
obrigações pendentes e o estoque de ativos e caixa de cada conta da apólice.

Não faz: posição de clientes, impostos, câmbio ou cadastro de ativos. Calcula os custos
contratados em `accounts`, mas não cadastra suas regras.

Depende de `accounts` para a conta e de `assets` para o ativo. Fica acima de `accounts` nas
camadas. Vários custodiantes não exigem campo adicional: cada conta já possui seu custodiante.

## Invariantes
- `ClosedPosition` representa um lote numa data e numa conta específica.
- A mesma posição em contas diferentes nunca é consolidada na tabela.
- A identidade lógica é conta + data da posição + ativo + data e preço de abertura.
- Quantidade, preços, imposto e fator usam 12 casas decimais; `float` nunca entra.
- Caixa usa um `CashAsset` e preço atual 1, sem tipo especial de posição.
- `DailyClosing` é único por apólice e data; um dia concluído é `FINAL`.
- Processamento em período confirma cada útil numa transação própria; a primeira falha interrompe
  os dias seguintes sem desfazer os anteriores.
- A tela unificada enfileira até 100 apólices; o Worker consome uma execução por segundo e uma
  falha não impede as solicitações das outras apólices.
- Reprocessar exige início, alvo útil e motivo. A cauda desde o início é removida, os úteis
  anteriores ao alvo são reconstruídos e o alvo fica aberto para editar suas boletas. Se o alvo
  for o primeiro dia, não há fechamento anterior. Depois da edição, o processamento normal fecha.
- Lotes são consumidos por FIFO; uma venda parcial reduz o lote existente.
- Preço antigo pode ser carregado com aviso, mas cotização exige preço exato.
- Ativos, caixa, obrigações e custos estrangeiros são convertidos pela cotação direta, inversa ou,
  na ausência delas, cruzada exclusivamente via BRL. Preço corrente das posições fica na
  moeda-base (ADR 0020).
- Primeiro aporte usa cota 100; os seguintes e os resgates usam a cota de D-1.
- Processar pelo menu de Processamento fecha o dia e abre o próximo útil somente depois que o
  cálculo econômico termina; uma falha preserva o dia aberto e mostra sua causa real.
- Retorno do período compara a última cota até o fim solicitado com a cota imediatamente anterior
  ao início solicitado. Se o período começa no primeiro fechamento, a base é a cota inicial 100.
- O extrato mostra efeitos reconhecidos no processamento (operação, cotização e liquidação), não
  apenas a data de liquidação; abertura e fechamento vêm da série corrente de `DailyClosing`.
- Cada custo usa D−1: apólice sobre o PL e conta sobre o patrimônio da própria conta. A primeira
  data não apropria. Linear e exponencial usam a base de dias contratada, sempre com `Decimal`.
- Custo estrangeiro converte a base para a moeda contratada, guarda apropriação e obrigação nessa
  moeda e converte a despesa de volta para afetar o PL.
- `DailyCostAccrual` reduz PL e cota sem caixa. No último útil do mês, o acumulado vira um
  `CostPayable` associado à conta pagadora, sem segunda despesa (ADR 0018).
- Reprocessar substitui custos e obrigações não pagas; qualquer pagamento na competência bloqueia
  a reconstrução com `paid_cost_period_locked`.
- O pagamento integral nasce de uma única boleta interna, baixa caixa e obrigação no mesmo dia e
  não gera uma segunda despesa. Reprocessar o dia de pagamento zera e reaplica sua baixa uma vez.
- Renda simples de ativo determina titularidade pelo fechamento da Data COM. Em R reconhece um
  `ClosedAssetEventRight`; em L efetiva baixa o direito e credita o `CashAsset` da mesma conta.
  Venda ou transferência posterior à Data COM não muda o beneficiário nem consome seus lotes.
- `EXPECTED` não afeta valores e bloqueia quando chega a R sem resolução. `UNSETTLED` carrega o
  recebível e avisa atraso. `SETTLED` exige L efetiva. Correção ou cancelamento após R exige
  reprocessamento desde o primeiro efeito afetado.
- Direitos e efeitos de eventos são derivados do fechamento corrente: a remoção da cauda no
  reprocessamento apaga somente os derivados e os reconstrói pela revisão vigente.

## Fachada
- `close_and_process_day(actor, policy)`: fecha e processa o dia aberto, como o menu de
  Processamento (mesma slice); devolve situação e erro da execução.
- `daily_closing(policy, data)`: o fechamento corrente do dia (PL, cotas, cota e avisos).

## Slices
- `list_policy_positions`: consulta os lotes de uma apólice em uma data exata, sem consolidação.
  A API canônica é `GET /products/{product_code}/positions`: inclui fechamento, totais, conta,
  custodiante, valor de mercado e obrigações; `/policies/...` é compatibilidade temporária.
- `preview_daily_processing`: lista apólices numa fila paginada e, no detalhe, confere o dia aberto,
  os efeitos das boletas e os preços necessários.
- `process_daily_range`: processa vários úteis ou reconstrói um intervalo inclusivo, com
  atomicidade por dia, cursor coerente e causa real da primeira falha; também reconhece e liquida
  eventos simples de ativos.
- `enqueue_processing_batch`: configura a data inicial ou enfileira processamento/reprocessamento
  para várias apólices, validando cada uma independentemente.
- `close_and_process_day`: fecha o único dia aberto, calcula o fechamento e abre o próximo útil.
- `view_product_metrics`: consulta PL, quantidade de cotas, cota e retorno num período.
- `view_policy_holdings`: consulta a fotografia por conta e lote, separando ativos investidos,
  caixa, valores a receber e valores a pagar.
- `view_policy_statement`: consulta os efeitos econômicos processados num período.
- `schedule_cost_payment`: agenda o pagamento integral de uma obrigação pela conta pagadora.
- `get_available_position`: soma os lotes do último fechamento para informar o saldo na boleta de
  venda, sem expor os lotes ao módulo de transações.

## Telas
- `/processing/`: fila unificada com seleção múltipla, último fechamento, dia aberto, dias
  pendentes, progresso e erro; abrir uma linha mostra a conferência real do dia corrente e somente
  as 10 execuções mais recentes daquela apólice.
- `/analysis/metrics/`: série de PL, cotas, cota e retorno por apólice e período.
- `/analysis/positions/`: posição processada por apólice, data, conta, custodiante e lote.
- `/analysis/statement/`: extrato econômico por período, conta e tipo de movimento.
- `/costs/`: obrigações mensais e agendamento do pagamento integral.

## domain/
- `business_calendar.py`: dias úteis e feriados do calendário BR ANBIMA, padrão inicial.
- `asset_events.py`: rateio monetário puro por lote, com truncamento e resíduo determinístico.

## Worker
- `jobs.py`: consome a execução `QUEUED` mais antiga; o agendamento fica em `maud/jobs/schedule.py`.
