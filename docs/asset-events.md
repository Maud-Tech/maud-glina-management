# Processamento de eventos de ativos

## Contrato do MVP

O MVP aplica automaticamente somente rendas brutas simples em dinheiro: `DIVIDEND`, `INTEREST`,
`COUPON`, `INTEREST_ON_EQUITY`, `PREMIUM` e `FUND_DISTRIBUTION`. Não altera quantidade, data ou
custo dos lotes do ativo de origem.

- **C (`event_date`)**: último dia COM. A titularidade vem do fechamento corrente mais recente
  até C, por apólice, conta, ativo e lote.
- **R (`recognition_date`)**: reconhecimento econômico. Sem data explícita, é o próximo útil de
  processamento após C.
- **L prevista (`expected_settlement_date`)**: agenda, sem criar caixa.
- **L efetiva (`effective_settlement_date`)**: confirmação do crédito. `SETTLED` exige essa data.
- **Valor (`gross_amount_per_unit`)**: PU bruto positivo. Percentual e `amount_paid` legados não
  são somados nem convertidos sem base inequívoca.
- **Legado (`settlement_date`)**: para registros antigos, funciona como L efetiva se o status é
  `SETTLED`; nos demais status, como L prevista. Novos cadastros usam os campos explícitos.

`EXPECTED` não altera valores e bloqueia a publicação quando chega a R ainda material e sem
resolução. `UNSETTLED` reconhece e carrega o direito, com aviso depois da L prevista. `SETTLED`
reconstrói o direito em R e só o transforma em caixa em L efetiva, inclusive quando o cadastro já
está liquidado antes do reprocessamento.

## Ordem dentro do fechamento

1. Carrega os lotes, obrigações e direitos do fechamento anterior.
2. Aplica as boletas do dia.
3. Busca a revisão vigente de todos os eventos, sem depender da posição atual.
4. Em R, recupera a posição histórica em C, valida PU bruto, moeda, conta e preço exato de R e
   reconhece o direito por conta com memória por lote.
5. Em L efetiva, baixa exatamente o direito reconhecido e credita o `CashAsset` da conta.
6. Soma ativos, caixa, obrigações e direitos uma vez, apropria custos e calcula PL, cotas e cota.
7. Persiste fechamento, lotes, direitos e efeitos na mesma transação diária.

O total é truncado para a precisão monetária. Cada lote é truncado e o resíduo vai para o último
lote da mesma conta em ordem estável. Não há compensação entre contas. Reconhecimento e liquidação
possuem unicidade persistente por fechamento, evento econômico, conta e etapa.

## Correção, cancelamento e reprocessamento

Uma correção é um novo `AssetEvent` com o mesmo `economic_id`, versão seguinte, `supersedes` e
motivo. Um cancelamento é a revisão vigente com status `CANCELED`, data e motivo. Se já existe
efeito processado, o fechamento acusa `asset_event_reprocessing_required`: a operação deve
reprocessar desde R (ou desde a primeira data alterada). A cauda de `DailyClosing` é removida por
`CASCADE`, levando apenas direitos e efeitos derivados; eventos de origem, preços e boletas ficam.

Uma confirmação normal pode atualizar o mesmo evento de `UNSETTLED` para `SETTLED`, informando L
efetiva antes de processar essa data. Ela baixa o direito existente sem criar um segundo direito.
Cancelamento posterior a caixa externo não é automatizado neste MVP: exige estorno vinculado ou
resolução operacional.

## Diagnósticos e limites

Erros bloqueantes ficam em `ProcessingRun.error_code/error_message`, fora da transação revertida.
Avisos de atraso ficam no fechamento. Amortização é bloqueada por
`asset_event_amortization_unsupported`; vencimento e resgate sem boleta vinculada, por
`asset_event_linked_ticket_missing`; demais tipos não suportados, por
`asset_event_type_unsupported`.

Não há integração de extrato bancário para executar EV17. Também ficam fora: imposto, pagamento
parcial, reinvestimento, frações, conversão cambial de evento, amortização de principal e eventos
societários que alterem quantidade.

## Cobertura EV01–EV22

| EV | Cobertura automatizada |
|---|---|
| EV01–EV02 | Série R/I/L, direito, caixa, PL, cotas, contas e seis tipos simples. |
| EV03 | PU prevalece sobre percentual; percentual sem PU bloqueia. A base de principal ainda não existe. |
| EV04–EV06 | Venda total, ausência de exposição e transferência após C preservando beneficiário. |
| EV07 | Separação por conta é exercitada; isolamento entre apólices decorre do filtro do fechamento. |
| EV08–EV09 | R=L e eventos irmãos com liquidações independentes. |
| EV10–EV11 | `EXPECTED` bloqueante, `UNSETTLED` atrasado e confirmação posterior. |
| EV12–EV14 | Revisão substitui derivados, cancelamento e reprocessamento repetido da série. |
| EV15–EV16 | Preço exato em R e rateio 0,33 + 0,33 + 0,34 sem cruzar contas. |
| EV17 | Não executado: não existe crédito bancário importado/vínculo financeiro no projeto. |
| EV18 | Falha injetada na liquidação prova rollback diário; retry gera um crédito. Unicidade é constraint. |
| EV19 | Moeda, PU ausente, histórico/zero e tipos sem suporte possuem diagnósticos distintos. |
| EV20 | Bloqueio seguro de amortização, pois não há política de principal remanescente. |
| EV21 | Vencimento/resgate sem vínculo bloqueiam; a boleta vinculada continua sendo a única via existente. |
| EV22 | Calendário e sequência são cobertos pela suíte de processamento; apólice sem evento é regressão. |

