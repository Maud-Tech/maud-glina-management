# onboarding: criação completa pela API

Cadastra um produto inteiro numa chamada da API (ADR 0013).
**Não tem regra própria nem tabelas:** só orquestra as slices de `products` e `accounts`, pelas fachadas.

Responsável por: produto, apólice, custo da seguradora, regulamento, contas (com custo do
custodiante) e ativação, numa transação.
Não faz: alteração depois da criação (é pelas rotas de cada recurso) nem regra de negócio.

## Invariantes
- Uma transação: ou tudo entra, ou nada.
- Cada parte chama a slice da tela; o erro é o da slice (mesmo `code`) e a mensagem começa pela
  parte que falhou (`"conta 2 (CUST-002): ..."`).
- Só fala com `products` e `accounts` pelo `api.py` deles.

## Fachada (api.py)
_(vazia: ninguém depende do onboarding)_

## Slices
- `set_up_product/`: `POST /api/v1/product-setups` (escopo `write`, `Idempotency-Key`,
  `?dry_run=true`). Contrato: `docs/contracts/write-api.md`.

## domain/
_(vazio: as regras estão nos módulos donos)_
