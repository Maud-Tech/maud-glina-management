# 0012: O products pergunta ao accounts se a apólice tem conta ativa e custo da seguradora

Status: aceito (01/12/2026)

## Contexto
Regra de negócio confirmada em 01/12/2026: a apólice só fica apta para venda (aceita operações) com
pelo menos uma conta ativa e com o custo da seguradora cadastrado (nem que seja zero). A regra de
"aceita operações" mora no `products`, mas conta e custo são do `accounts`, que fica numa camada
acima. O `products` não pode importar o `accounts` (import-linter).

## Decisão
- O `products` declara o que precisa saber (`products/readiness.py`: `PolicyReadiness` com
  `has_active_account` e `has_insurer_fee`) e aceita o registro de quem responde, pela fachada:
  `products.api.register_policy_readiness(reader)`.
- O `accounts` registra a sua leitura (`accounts/readiness.py`) ao subir o app (`apps.py`,
  `ready()`). A dependência continua de cima para baixo: o `accounts` chama a fachada do `products`.
- A leitura é em lote (todas as apólices numa consulta só), para a lista e a API seguirem com
  número fixo de consultas.
- Sem leitor registrado, a resposta é "não tem": a regra falha fechada e bloqueia, em vez de
  liberar sem saber.

## Consequências
- Telas e API do `products` (lista, detalhe, `GET /api/v1/products`) e do `accounts`
  (`GET /api/v1/policies`, painel) mostram o mesmo veredito.
- Teste do `products` que precisa de apólice pronta registra um leitor falso (o `products` não monta
  contas); o leitor real é testado no `accounts`.
- Descartado: mover a regra de operações para o `accounts` (as telas do `products` perderiam a
  regra) e um módulo novo acima dos dois só para isso (mais estrutura do que o problema pede).
