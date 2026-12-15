# 0016: reprocessamento substitui o resultado diário

Status: aceito (14/12/2026)

## Contexto
O fechamento diário precisa ser corrigido quando uma boleta, uma quantidade calculada ou um preço
muda. Manter várias versões completas por data aumentaria a complexidade de leitura e deixaria
ambíguo qual fotografia deve alimentar o dia seguinte. A operação prefere uma única série corrente.

## Decisão
- Existe um único fechamento corrente por apólice e data.
- Reprocessar exige data inicial, data-alvo e motivo, mas não cria versões paralelas.
- Ao iniciar, a cauda desde a data inicial é removida e o cursor operacional volta para esse dia.
- Cada útil anterior à data-alvo fecha em sua própria transação e avança o cursor. A data-alvo
  permanece aberta para que suas boletas possam ser editadas; o processamento normal a fecha depois.
- Se a data-alvo for o primeiro dia da apólice, nenhum fechamento permanece e esse primeiro dia
  volta a aceitar edição.
- Se um dia falhar, ele permanece aberto e a série fica fechada somente até o útil anterior. Se a
  falha ocorrer no primeiro dia da apólice, ela fica sem fechamento.
- Fechamento e preço concluídos são `FINAL`. O dia aberto recebe a última cota conhecida como
  `PRELIMINARY`; antes da primeira cota, vale apenas o fallback provisório explícito.

## Consequências
- Consultas e o encadeamento de D-1 sempre encontram uma única série contínua até o cursor aberto.
- O motivo e o estado da execução ficam registrados, mas a fotografia substituída não é preservada.
- Auditoria futura que exija comparar fotografias deverá usar outra evidência ou ampliar o modelo.
- Foi descartado manter uma versão completa por reprocessamento para reduzir complexidade e evitar
  séries concorrentes.
