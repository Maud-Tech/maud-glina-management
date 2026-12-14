# 0015: Inativar, encerrar ou expirar pergunta ao passivo o que está em aberto

Status: aceito (11/12/2026)

## Contexto
O ADR 0008 e o `AGENTS.md` diziam que este app "pode ser vendido sozinho" e por isso não sabe
que o app de passivo existe. Mas só o passivo sabe se um produto ainda tem operação aguardando
liquidação, cliente com posição ou estoque da Glina. Sem perguntar, a gestão podia inativar,
encerrar ou expirar um produto com tudo isso em aberto. Decisão do Walter em 11/12/2026: a gestão
pergunta ao passivo e recusa; a Glina consulta a mesma rota pelo porteiro.

## Decisão
- Antes de **inativar** ou **encerrar** o produto (`change_product_status`) e antes de **expirar
  a apólice** de produto ativo ou inativo (`expire_policy`), a gestão lê, na hora e sem cache,
  `GET {SHAREHOLDER_API_URL}/api/v1/products/{code}/open-items` com `X-Api-Key`.
- Qualquer coisa em aberto: `409 product_has_open_items`, com **todos** os itens de uma vez na
  `message` e na lista `open_items` (`pending_operations`, `customer_positions`,
  `glina_inventory`, nessa ordem). Estoque da Glina sozinho também impede.
- Passivo sem resposta, com resposta fora do contrato ou sem URL/chave configurada:
  `422 open_items_unavailable`. Nunca suspende sem saber.
- Não perguntam: ativar, e encerrar produto em rascunho (nunca aceitou operação).
- A chamada é só de leitura e acontece com o produto travado, dentro da transação.
- A porta fica em `products/ports.py`; o adapter em `integration/adapters/shareholder/`, ligado em
  `config/api.py` por `integration/readers.py`.

## Consequências
- Fica impossível suspender, encerrar ou expirar pela gestão com algo em aberto no passivo; a
  recusa diz exatamente o quê, na tela e na API.
- **Muda o princípio "pode ser vendido sozinho":** essas três ações dependem do passivo. Uma
  instalação sem passivo hoje não consegue inativar, encerrar nem expirar; desligar a checagem
  para esse caso não foi construído (decidir quando houver venda avulsa).
- Uma operação criada no instante entre a leitura e a gravação do novo status ainda escapa
  (janela de milissegundos; o passivo confere o status na gestão a cada operação criada).
- **Fica em aberto (tratar no futuro):** a apólice que vence sozinha pela data de fim não passa
  por essa checagem e pode vencer com operação, posição ou estoque em aberto.
- Descartado: ler o banco do passivo (bancos separados) e receber eventos do passivo a cada
  mudança (mais peças para uma pergunta que só importa na hora de suspender).
