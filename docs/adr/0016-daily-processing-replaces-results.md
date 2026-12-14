# 0016: reprocessamento substitui o resultado diário

Status: aceito (14/12/2026)

## Contexto
O fechamento diário precisa ser corrigido quando uma boleta, uma quantidade calculada ou um preço
muda. Manter várias versões completas por data aumentaria a complexidade de leitura e deixaria
ambíguo qual fotografia deve alimentar o dia seguinte. A operação prefere uma única série corrente.

## Decisão
- Existe um único fechamento corrente por apólice e data.
- Reprocessar exige data inicial, data-alvo e motivo, mas não cria versões paralelas.
- Cada útil do intervalo é apagado e reconstruído dentro de uma transação própria.
- Se um dia falhar, os úteis anteriores permanecem reconstruídos; o resultado anterior do dia da
  falha e dos posteriores permanece disponível.
- Reprocessamento histórico não altera o cursor operacional das boletas.
- A primeira implementação produz fechamentos `PRELIMINARY`.

## Consequências
- Consultas e o encadeamento de D-1 sempre encontram um único resultado.
- O motivo e o estado da execução ficam registrados, mas a fotografia substituída não é preservada.
- Auditoria futura que exija comparar fotografias deverá usar outra evidência ou ampliar o modelo.
- Foi descartado manter uma versão completa por reprocessamento para reduzir complexidade e evitar
  séries concorrentes.
