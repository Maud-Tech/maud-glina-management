# 0019: Conversão cambial usa o preço do ativo de caixa

Status: substituído por 0020

## Contexto
Apólices podem possuir ativos, caixa, obrigações e custos em moedas diferentes da moeda-base. O
cadastro já representa cada moeda como um `CashAsset` e todo preço informa a moeda de cotação;
criar uma tabela paralela de câmbio duplicaria datas, hierarquia e operação de preços.

## Decisão
- A taxa de origem para destino é o preço de uma unidade do `CashAsset` da moeda de origem,
  cotado na moeda de destino. Exemplo: preço `1,08 USD` do caixa EUR significa `1 EUR = 1,08 USD`.
- Na ausência da taxa direta, o processamento aceita a cotação inversa e usa `1 ÷ taxa`.
- Não há triangulação por uma terceira moeda nesta entrega.
- Vale a última cotação positiva até o dia, com prioridade MKT, MD e CURVE na mesma data. Taxa
  anterior ao processamento gera aviso e não possui idade máxima absoluta.
- Posições e obrigações são convertidas para a moeda-base no fechamento. O preço corrente salvo
  na posição e seu valor de mercado ficam na moeda-base da apólice.
- Custos são calculados e guardados na moeda contratada: a base D−1 é convertida para essa moeda e
  a apropriação é convertida de volta para reduzir o PL. A obrigação e seu pagamento permanecem
  na moeda contratada.

## Consequências
- O mesmo cadastro e a mesma importação de preços atendem ativos e câmbio, sem model ou migration.
- Toda moeda estrangeira usada no fechamento precisa de um ativo de caixa e de preço direto ou
  inverso contra a moeda-base.
- A prévia do processamento nomeia taxas ausentes ou carregadas de dias anteriores.
- Câmbio triangular fica para uma decisão posterior, caso apareça uma necessidade real.
