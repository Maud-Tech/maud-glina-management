# onboarding: criação completa pela API

Cadastra um produto inteiro numa chamada da API (ADR 0013) e o cadastro básico de um ambiente.
**Não tem regra própria nem tabelas:** só orquestra as slices dos módulos donos, pelas fachadas.

Responsável por: produto, apólice, custo da seguradora, regulamento, contas (com custo do
custodiante) e ativação, numa transação.
Não faz: alteração depois da criação (é pelas rotas de cada recurso) nem regra de negócio.

## Invariantes
- Uma transação: ou tudo entra, ou nada.
- Cada parte chama a slice da tela; o erro é o da slice (mesmo `code`) e a mensagem começa pela
  parte que falhou (`"conta 2 (CUST-002): ..."`).
- Só fala com os outros módulos pelo `api.py` deles: `products` e `accounts` na criação completa;
  também `entities`, `providers`, `assets` e `transactions` no cadastro básico do ambiente, e
  `positions` no roteiro de teste.
- Cadastro básico do ambiente só cria o que falta: nunca altera nem apaga, e a diferença entre o
  que existe e o arquivo sai no relatório. Rodar de novo não duplica nada.

## Fachada (api.py)
_(vazia: ninguém depende do onboarding)_

## Slices
- `set_up_product/`: `POST /api/v1/product-setups` (escopo `write`, `Idempotency-Key`,
  `?dry_run=true`). Contrato: `docs/contracts/write-api.md`.
- `seed_environment/`: comando `manage.py seed_environment --file <json> --actor <usuário>
  [--apply]`. Moedas, países, empresas e papéis, ativos, preços e eventos, produtos completos,
  demais prestadores da apólice com seus custos e contas padrão de aporte/resgate e de custos. Sem `--apply` só mostra. Exemplo: `local-test/seed.json`.

- `run_scenario_day/`: comando `manage.py scenario_day --file <roteiro> [--actor <usuário>]
  status|open|close [--date]`, **só para o teste local** gestão x mcore: abre o primeiro dia do
  roteiro, espera os aportes e resgates do dia chegarem do passivo, lança as compras e vendas do
  dia uma vez só e fecha e processa o dia. Quem chama é `local-test/run-scenario.sh`.

## domain/
_(vazio: as regras estão nos módulos donos)_
