# positions: posições diárias por conta

Responsável por guardar o estoque diário de ativos e caixa de cada conta da apólice. A apólice é
obtida pela `PolicyAccount`; não há `policy_id` duplicado na posição.

Não faz: posição de clientes, NAV, cota, taxas, processamento de boletas ou cadastro de ativos.

Depende de `accounts` para a conta e de `assets` para o ativo. Fica acima de `accounts` nas
camadas. Vários custodiantes não exigem campo adicional: cada conta já possui seu custodiante.

## Invariantes
- `ClosedPosition` representa um lote numa data e numa conta específica.
- A mesma posição em contas diferentes nunca é consolidada na tabela.
- A identidade lógica é conta + data da posição + ativo + data e preço de abertura.
- Quantidade, preços, imposto e fator usam 12 casas decimais; `float` nunca entra.
- Caixa usa um `CashAsset` e preço atual 1, sem tipo especial de posição.
- Nesta fase não há versionamento nem proteção append-only; o reprocessamento será definido junto
  do serviço de processamento.

## Fachada
_(vazia até outro módulo precisar consultar posições)_

## Slices
- `list_policy_positions`: consulta os lotes de uma apólice em uma data exata, sem consolidação.
- `preview_daily_processing`: lista apólices numa fila paginada e, no detalhe, confere o dia aberto,
  os efeitos das boletas e os preços necessários; não grava posições enquanto o motor econômico
  não existir.

## Telas
- `/processing/`: fila de apólices com busca, estado, moeda, paginação e indicadores; abrir uma linha
  mostra a conferência real do dia corrente e preserva os filtros ao voltar.

## domain/
_(vazio até a implementação do processamento)_
