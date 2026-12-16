# transactions: boletas da apólice

Responsável por: movimentos de ativos e caixa das apólices, incluindo compra, venda,
transferência, aporte e resgate, e pela única linha de estado corrente do processamento.

Não faz: posição diária, fechamento econômico, custos, clientes ou negociação secundária de cotas.

Depende de `products` para a apólice, `accounts` para as contas e `assets` para os ativos.
`positions` poderá consumir as pernas pela fachada `api.py`.

## Invariantes
- Toda boleta pertence a uma apólice; todas as contas de suas pernas pertencem a ela.
- Caixa é um `CashAsset`, nunca ativo nulo.
- Compra e venda têm uma perna de ativo e uma de caixa; transferência tem o mesmo ativo em contas
  diferentes e quantidades opostas.
- Na compra e na venda, as pernas de ativo e caixa usam obrigatoriamente a mesma conta. Somente a
  transferência possui conta de origem e conta de destino distintas.
- Aporte e resgate são tipos da boleta: uma perna de caixa; `policy_share_quantity` pode chegar
  preenchida por compatibilidade, mas o processamento recalcula e substitui o valor pela cota de D-1.
- Fundo aberto usa `quotation_date`. A aplicação pode aguardar quantidade e o resgate pode aguardar
  o financeiro; a perna marca a quantidade como `INFORMED` ou `CALCULATED`.
- Uma única `PolicyProcessingState` por apólice segue `OPEN X → CLOSED X → OPEN X+1`.
- Boleta só é criada ou editada com processamento aberto e data igual ou posterior ao dia corrente.
- Boletas são editadas diretamente nesta fase; não há tabela de revisão.
- Escritas externas são idempotentes e publicam evento no outbox.
- Liquidações do Shareholder são preservadas numa inbox por `operation_id`; falta de conta, caixa
  ou janela aberta deixa o movimento pendente, nunca descartado. Uma nova entrega reavalia a
  pendência e só responde `BOOKED` depois de criar a boleta.
- Cada apólice tem no máximo uma conta padrão por moeda para aportes e resgates automáticos.
- `COST_PAYMENT` é boleta interna de uma perna de caixa, criada somente pela fachada para quitar
  uma obrigação; não aparece nem pode ser criada no formulário manual de boletas.

## Fachada
- `ticket_effects_on`: boletas com efeito exato de operação, cotização ou liquidação em uma data;
  nunca devolve cumulativamente os dias anteriores.
- `ticket_effects_between`: os mesmos efeitos num intervalo inclusivo, usados pelo extrato e pelas
  métricas sem expor os models de boletas.
- `replace_calculated_values`: substitui somente quantidades calculadas e cotas da apólice.
- `lock_processing_policy` e `advance_processing_day`: serializam o escritor econômico e avançam
  o único cursor operacional após um fechamento normal.
- `initialize_processing_day`: abre o primeiro dia por uma tela de módulo superior.
- `capital_movement_account_id` e `set_capital_movement_account`: lê e configura a conta padrão de
  aportes e resgates (mesma slice da tela; usada pelo cadastro básico do ambiente).
- `create_ticket` (com `LegData`), `ticket_locators` e `capital_movement_ticket_count`: registra
  boleta pela mesma slice da tela e consulta o que já existe (roteiro de teste do `onboarding`).
- `create_cost_payment_ticket`: cria idempotentemente a boleta interna de pagamento de custo.

## Slices
- `create_ticket`: registra boleta e pernas.
- `update_ticket`: edita diretamente uma boleta ainda aberta.
- `list_tickets`: lista e filtra boletas.
- `get_ticket`: consulta uma boleta com suas pernas.
- `change_processing_state`: abre ou fecha o dia corrente da apólice.
- `receive_capital_movement`: recebe aporte ou resgate liquidado do Shareholder e cria a boleta de caixa, ou preserva a pendência com a causa real.
- `set_capital_movement_account`: configura a conta padrão por apólice e moeda.
- `create_cost_payment_ticket`: registra a perna negativa de caixa da obrigação mensal.

## Telas
- `/transactions/`: seleciona a apólice, mostra o dia corrente e filtra as boletas; a conta padrão
  de aportes e resgates é configurada na tela de Contas. O filtro de ativo busca por nome, código,
  ticker ou identificador e aceita múltiplas escolhas. Não abre, fecha nem processa dias: apenas
  informa o calendário e aponta para o menu de Processamento.
- `/transactions/new/` e o detalhe da boleta: criam, consultam e editam pelo mesmo handler da API;
  dia fechado ou ausência da permissão de alteração deixa o formulário somente para leitura. O
  formulário adapta datas e valores ao ativo, calcula o terceiro valor entre quantidade, PU e
  financeiro e mantém aporte/resgate fora da criação manual.

## domain/
- `ticket.py`: tipos, formatos e validações puras de boletas e transições do processamento.
