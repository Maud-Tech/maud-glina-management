# shared: kernel compartilhado

Base de todos os módulos. **Não importa nenhum módulo de negócio.** Mudança aqui afeta todo mundo: avise o time e peça revisão.

## Conteúdo
- `shares.py`: `Shares` (Decimal, ≤ 8 casas, rejeita excesso em vez de arredondar; `truncate` arredonda para baixo; `ratio_to` deriva %)
- `money.py`: `Money` + `Currency` (precisão da moeda; moedas diferentes não operam; `rounded` explícito)
- `clock.py`: `get_clock()`, `use_clock(FixedClock(...))` em teste
- `errors.py`: `DomainError` (422), `NotFoundError` (404), `ConflictError` (409); `code` estável
- `idempotency.py`: `run_idempotent(...)` para comandos com Idempotency-Key
- `outbox.py`: `publish(...)` (dentro de transação), `claim_batch`/`mark_sent`/`mark_failed`
- `db.py`: `@append_only` marca o model de ledger; `apply_protections` cria a função e os triggers a cada `migrate` (ligado ao `post_migrate` no `apps.py`)
- `http.py`: autenticação por X-Api-Key (provisória)
- `testing.py`: `ApiClient` para testes (fixture `api` no `conftest.py` da raiz)
- `formatting.py`: texto brasileiro para as telas (`number`, `money`, `day`, `moment`, `parse_decimal`)
- `screens.py`: apoio às telas (campos de formulário, `actor_id`, `add_domain_error`); templates
  `web/_field.html`, `web/_choices.html` e `web/_form_errors.html` desenham os campos

## Invariantes
- Nenhum float. Nenhum arredondamento implícito.
- `publish` fora de `transaction.atomic` levanta erro de propósito.
- Recusa de negócio que precisa ser repetível (ex.: reserva recusada) é **retornada** dentro do `run_idempotent`, não levantada.
