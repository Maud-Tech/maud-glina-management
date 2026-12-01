# API de leitura interna: produtos

Quem lê: o app que registra operações dos clientes (ADR 0008). **Só leitura**: este app nunca chama
quem lê, não recebe operação e não avisa mudança. Quem lê guarda uma cópia e relê.

Forma exata dos payloads: `openapi.json` (operações `products_get_products` e
`products_get_product`). Regras gerais (chave, erros, datas): `README.md`.

## Rotas

| Rota | O que devolve |
|---|---|
| `GET /api/v1/products` | Produtos em ordem de código. Filtros: `search` (código, nome, número da apólice, nome da seguradora), `status`, `accepts_operations` (`true`/`false`), `updated_since` (ISO-8601) |
| `GET /api/v1/products/{product_id}` | Um produto. 404 `product_not_found` |

Cada produto traz: código, nome, status, moeda-base, apólice (id, número, status, vigência,
seguradora), regulamento vigente (versão, início, risco), `accepts_operations`,
`operation_blockers`, `as_of` e `updated_at`.

## Aceita operações

`accepts_operations = true` só com tudo em ordem no dia `as_of`:

| Bloqueio (`operation_blockers`) | Quando |
|---|---|
| `product_not_active` | Produto em rascunho, inativo (pausa), expirado ou encerrado |
| `policy_missing` | Produto sem apólice |
| `policy_expired` | Apólice expirada (é o encerramento da apólice) |
| `policy_not_in_force` | Apólice ativa, mas fora da vigência no dia (ainda não começou ou já passou do fim) |
| `mandate_not_in_force` | Nenhuma versão publicada do regulamento vale no dia |

- Vale para **toda operação**, resgate inclusive: bloqueado não recebe nada.
- Quem registra a operação confere `accepts_operations` antes de aceitar e grava o `as_of` usado.
- Encerrado (produto `CLOSED`) e expirado (produto `EXPIRED`, apólice `EXPIRED`) nunca voltam a
  aceitar. Inativo volta quando o produto for reativado.

## Quando reler

- `updated_at`: último instante em que produto, apólice ou regulamento (publicação) mudaram. Para
  buscar só o que mudou: `updated_since=<maior updated_at da cópia>`.
- `accepts_operations` também muda **sem** `updated_at` mudar (fim da vigência da apólice, começo
  da vigência de uma versão do regulamento). Releia tudo pelo menos uma vez por dia e antes de
  aceitar operação.

## Em aberto

- ⚠️ Chave de acesso: definir a chave de quem lê em `MAUD_API_KEYS` em cada ambiente.
- ⚠️ Conta da apólice: a regra não exige conta ativa com custodiante (o `products` não lê
  contas). Entra quando a gestão começar a receber as operações de ativos.
