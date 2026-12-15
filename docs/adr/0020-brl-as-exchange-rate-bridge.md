# 0020: BRL é a moeda-pivô da conversão cambial

Status: aceito (15/12/2026)

Substitui o [ADR 0019](0019-currency-conversion-from-cash-asset-prices.md) somente na decisão de
não fazer conversão cruzada.

## Contexto
Os preços operacionais serão normalmente cadastrados em BRL, inclusive para ativos de caixa de
moedas estrangeiras. Exigir todas as combinações diretas duplicaria o cadastro e impediria usar
esses preços para converter duas moedas estrangeiras entre si.

## Decisão
- Cotação direta permanece como primeira opção e sua inversa como segunda.
- Na ausência de ambas, a taxa é calculada exclusivamente via BRL.
- Se `EUR/BRL = 6` e `USD/BRL = 5`, então `EUR/USD = 6 ÷ 5 = 1,2`.
- Cada perna aceita cotação direta ou inversa. Não há caminho por outra moeda nem múltiplos saltos.
- A data da taxa cruzada é a mais antiga das duas pernas; seu tipo é o de menor prioridade entre
  MKT, MD e CURVE. A regra existente de aviso para cotação antiga continua válida.

## Consequências
- A operação pode cadastrar todos os ativos de caixa normalmente, com seus preços em BRL.
- Uma conversão entre moedas estrangeiras exige as duas pernas contra BRL.
- Uma taxa direta ou inversa cadastrada continua prevalecendo, mesmo que também exista o caminho
  via BRL.
