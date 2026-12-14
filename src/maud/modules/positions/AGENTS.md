# positions: posições diárias por conta

Responsável pelo processamento econômico diário e por guardar o único fechamento corrente, as
obrigações pendentes e o estoque de ativos e caixa de cada conta da apólice.

Não faz: posição de clientes, custos, impostos, câmbio ou cadastro de ativos.

Depende de `accounts` para a conta e de `assets` para o ativo. Fica acima de `accounts` nas
camadas. Vários custodiantes não exigem campo adicional: cada conta já possui seu custodiante.

## Invariantes
- `ClosedPosition` representa um lote numa data e numa conta específica.
- A mesma posição em contas diferentes nunca é consolidada na tabela.
- A identidade lógica é conta + data da posição + ativo + data e preço de abertura.
- Quantidade, preços, imposto e fator usam 12 casas decimais; `float` nunca entra.
- Caixa usa um `CashAsset` e preço atual 1, sem tipo especial de posição.
- `DailyClosing` é único por apólice e data e nasce `PRELIMINARY`.
- Processamento em período confirma cada útil numa transação própria; a primeira falha interrompe
  os dias seguintes sem desfazer os anteriores.
- Reprocessar exige início, alvo e motivo. Cada dia é apagado e reconstruído na mesma transação;
  se falhar, o resultado anterior daquele dia e dos posteriores permanece.
- Reprocessamento histórico não move o cursor operacional das boletas.
- Lotes são consumidos por FIFO; uma venda parcial reduz o lote existente.
- Preço antigo pode ser carregado com aviso, mas cotização exige preço exato.
- Primeiro aporte usa cota 100; os seguintes e os resgates usam a cota de D-1.

## Fachada
_(vazia até outro módulo precisar consultar posições)_

## Slices
- `list_policy_positions`: consulta os lotes de uma apólice em uma data exata, sem consolidação.
- `preview_daily_processing`: lista apólices numa fila paginada e, no detalhe, confere o dia aberto,
  os efeitos das boletas e os preços necessários.
- `process_daily_range`: processa vários úteis ou reconstrói um intervalo inclusivo, preservando
  atomicidade por dia e registrando a causa real da primeira falha.

## Telas
- `/processing/`: fila de apólices com busca, estado, moeda, paginação e indicadores; abrir uma linha
  mostra a conferência real do dia corrente e preserva os filtros ao voltar.

## domain/
- `business_calendar.py`: dias úteis e feriados do calendário BR ANBIMA, padrão inicial.
