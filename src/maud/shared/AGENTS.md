# shared: kernel compartilhado

Base de todos os módulos. **Não importa nenhum módulo de negócio.** Mudança aqui afeta todo mundo: avise o time e peça revisão.

## Conteúdo
- `shares.py`: `Shares` (Decimal, ≤ 8 casas, rejeita excesso em vez de arredondar; `truncate` arredonda para baixo; `ratio_to` deriva %)
- `money.py`: `Money` + `Currency` (precisão da moeda; moedas diferentes não operam; `rounded` explícito)
- `clock.py`: `get_clock()`, `use_clock(FixedClock(...))` em teste
- `errors.py`: `DomainError` (422), `NotFoundError` (404), `ConflictError` (409), `ForbiddenError` (403); `code` estável
- `idempotency.py`: `run_idempotent(...)` para comandos com Idempotency-Key
- `outbox.py`: `publish(...)` (dentro de transação), `claim_batch`/`mark_sent`/`mark_failed`
- `cache.py`: `cached(namespace, parts, schema, compute)` em Redis; toda gravação no banco troca a geração depois do commit; comando `clear_cache` ([ADR 0017](../../../docs/adr/0017-redis-cache-with-generation.md)). **Leia a docstring antes de cachear:** nunca saldo, reserva, operação ou dado de outro app
- `db.py`: `@append_only` marca o model de ledger; `apply_protections` cria a função e os triggers a cada `migrate` (ligado ao `post_migrate` no `apps.py`)
- `http.py`: autenticação por X-Api-Key com escopo (`ApiKey`, `WRITE_KEY`, `api_actor`) (ADR 0013)
- `api_clients.py` + model `ApiClient`: clientes da API (hash da chave, escopos, usuário de serviço);
  comandos `create_api_client` e `revoke_api_client`
- `api_writes.py`: `run_api_write` (idempotência + `dry_run`) e `write_status` para as rotas de escrita
- `testing.py`: `ApiClient` para testes (fixture `api` no `conftest.py` da raiz); `post`/`patch`/`put`
  usam uma chave de escrita (`issue_test_key`), `get` a chave de leitura do .env
- `formatting.py`: texto brasileiro para as telas (`number`, `money`, `day`, `moment`, `parse_decimal`)
- `presentation.py`: preferência contextual de 0 a 12 casas decimais, somente para apresentação;
  nunca altera `Decimal`, banco, formulários ou respostas da API.
- `screens.py`: apoio às telas (campos de formulário, `actor_id`, `add_domain_error`); templates
  `web/_field.html`, `web/_choices.html` e `web/_form_errors.html` desenham os campos

## Invariantes
- Nenhum float. Nenhum arredondamento implícito.
- `publish` fora de `transaction.atomic` levanta erro de propósito.
- Recusa de negócio que precisa ser repetível (ex.: reserva recusada) é **retornada** dentro do `run_idempotent`, não levantada.
