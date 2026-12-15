# API de leitura interna: produtos

Quem lê: o app que registra operações dos clientes (ADR 0008). **Só leitura**: este app nunca chama
quem lê, não recebe operação e não avisa mudança. Quem lê guarda uma cópia e relê.

Forma exata dos payloads: `openapi.json` (operações `products_get_products`,
`products_get_product`, `accounts_get_policies` e `accounts_get_policy`). Regras gerais (chave,
erros, datas): `README.md`. **Estas rotas não alteram nada**: só `GET`. Cadastro pela API (chave
com escopo `write`): `write-api.md`.

**Listas paginadas:** `limit` (padrão 100, máximo 500) e `offset`. A resposta é
`{"items": [...], "count": <total>}`; leia até `offset >= count`.

## Rotas

| Rota | O que devolve |
|---|---|
| `GET /api/v1/products` | Produtos em ordem de código, com regulamento vigente completo, apólice e seguradora. Filtros: `code` exato, `search` (código, nome, número da apólice, nome da seguradora), `status`, `accepts_operations` (`true`/`false`), `updated_since` (ISO-8601) |
| `GET /api/v1/products/{product_id}` | Um produto. 404 `product_not_found` |
| `GET /api/v1/products/{product_code}/positions?at_date=...` | Fechamento e posição exata da apólice do produto, por conta e lote |

Na posição, `current_price`, `market_value` e os totais são expressos na `currency` da resposta
(a moeda-base da apólice). A moeda cadastral do ativo permanece em `asset.currency`.

Cada produto traz: código, nome, status (`DRAFT`, `ACTIVE`, `INACTIVE`, `EXPIRED`, `CLOSED`),
moeda-base, descrição, data de lançamento e de encerramento, apólice (id, número, status, vigência,
seguradora), regulamento vigente (versão, início, risco), `accepts_operations`,
`operation_blockers`, `pendencies`, `active_accounts`, `as_of` e `updated_at`.

## Compatibilidade de apólices

`GET /policies` e os caminhos de preço e posição sob `/policies` estão depreciados. Novos
consumidores usam `products`, que é o agregado público; a apólice continua existindo como dado do
produto e como recurso interno de escrita identificado por UUID.

| Rota | O que devolve |
|---|---|
| `GET /api/v1/policies` | Apólices **ativas**, em ordem de número. `status=EXPIRED` lista as expiradas |
| `GET /api/v1/policies/{policy_id}` | Uma apólice, de qualquer status. 404 `policy_not_found` |
| `GET /api/v1/transaction-tickets` | Boletas, com filtros opcionais por apólice, tipo e período |
| `GET /api/v1/transaction-tickets/{ticket_id}` | Uma boleta com todas as pernas de conta, ativo e quantidade |

Cada apólice traz: número, status (`ACTIVE`/`EXPIRED`), vigência, moeda, seguradora (id e nome),
produto (id, código, nome, status), versão do regulamento vigente, `accepts_operations` e
`operation_blockers` (mesma regra dos produtos), `pendencies`, `active_accounts`, `as_of` e
`updated_at` (inclui mudanças de contas e custos da apólice).

### Pendências cadastrais (`pendencies`)

O que alguém precisa cadastrar ou corrigir. Não é bloqueio: a apólice pode aceitar operação e
ainda ter pendência. Apólice expirada não tem pendência. Cada uma vem com `code` (estável) e
`message` (para humanos).

| `code` | Quando |
|---|---|
| `policy_past_end_date` | A vigência acabou e a apólice não foi expirada |
| `policy_contract_missing` | Nenhum PDF do tipo "Contrato da apólice" ativo |
| `mandate_not_in_force` | Nenhuma versão do regulamento vale hoje |
| `insurer_fee_missing` | Sem custo da seguradora em vigor |
| `active_account_missing` | Nenhuma conta ativa |
| `account_in_draft` | Há conta em rascunho esperando ativação |

### Repasse para a API externa

As pendências e a contagem de contas também fazem parte do agregado público de produtos. A
resposta leva somente códigos estáveis e nenhum valor contratual de custo (mínimo, taxa ou fixo).

## Aceita operações

`accepts_operations = true` só com tudo em ordem no dia `as_of`:

| Bloqueio (`operation_blockers`) | Quando |
|---|---|
| `product_not_active` | Produto em rascunho, inativo (pausa), expirado ou encerrado |
| `policy_missing` | Produto sem apólice |
| `policy_expired` | Apólice expirada (é o encerramento da apólice) |
| `policy_not_in_force` | Apólice ativa, mas fora da vigência no dia (ainda não começou ou já passou do fim). Volta a aceitar quando a vigência for estendida |
| `mandate_not_in_force` | Nenhuma versão publicada do regulamento vale no dia |
| `active_account_missing` | Apólice sem nenhuma conta ativa |
| `insurer_fee_missing` | Apólice sem custo da seguradora em vigor (zero vale) |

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
- ⚠️ Quais campos de apólice podem sair pela API externa.
## Preço da apólice

`GET /api/v1/products/{product_code}/price?on=2026-12-04&currency=USD`

Devolve a maior versão do dia mais recente que não ultrapassa `on`:

```json
{
  "product_code": "202612000001",
  "unit_price": "10.483920000000",
  "currency": "USD",
  "reference_date": "2026-12-04",
  "version": 2,
  "status": "FINAL",
  "is_default": false
}
```

`unit_price` é sempre texto JSON com exatamente 12 casas decimais. `status` é `PRELIMINARY` ou
`FINAL`. Enquanto o cálculo real não estiver disponível, uma apólice sem preço devolve
`DEFAULT_POLICY_PRICE` (hoje `10.000000000000`) com `version: null`, `PRELIMINARY` e
`is_default: true`. Esse fallback é temporário e deve ser removido desligando
`ENABLE_DEFAULT_POLICY_PRICE`; depois disso, ausência de preço responde `404 price_not_available`.

## Histórico de preços da apólice

`GET /api/v1/products/{product_code}/prices?start_date=2026-12-01&end_date=2026-12-31`

O período é obrigatório, inclusivo e limitado a 366 dias. A resposta traz, em ordem cronológica,
somente a maior versão persistida de cada data. Dias sem preço são omitidos; o fallback temporário
`10` da consulta pontual não é usado para criar uma série histórica artificial.

```json
{
  "product_code": "202612000001",
  "currency": "USD",
  "start_date": "2026-12-01",
  "end_date": "2026-12-31",
  "prices": [
    {
      "reference_date": "2026-12-04",
      "unit_price": "10.483920000000",
      "version": 2,
      "status": "FINAL"
    }
  ]
}
```

## Preço da apólice em cada dia do período

`GET /api/v1/products/{product_code}/daily-prices?start_date=2026-12-01&end_date=2026-12-31&currency=USD`

Uma linha por dia do período (inclusivo, até 366 dias), com a **mesma regra da consulta de um
dia** (`/price`): vale o último preço gravado até o dia (na mesma data, a maior versão); dia sem
preço anterior usa o fallback temporário, com `is_default=true`. `on` é o dia pedido;
`reference_date`, a data do preço usado. Feita para o passivo calcular a posição dia a dia com uma
chamada por apólice, em vez de uma por dia.

```json
{
  "product_code": "202612000001",
  "currency": "USD",
  "start_date": "2026-12-01",
  "end_date": "2026-12-02",
  "prices": [
    {"on": "2026-12-01", "unit_price": "10.000000000000", "reference_date": "2026-12-01",
     "version": null, "status": "PRELIMINARY", "is_default": true},
    {"on": "2026-12-02", "unit_price": "10.483920000000", "reference_date": "2026-12-02",
     "version": 2, "status": "FINAL", "is_default": false}
  ]
}
```

Erros: `400 invalid_date_range`, `400 date_range_too_large`, `404 policy_not_found`,
`404 price_not_available` (sem preço e com o fallback desligado), `422 price_currency_mismatch`.

## Preços de ativos

`GET /api/v1/assets/prices?at_date=2026-12-06`

`at_date` é obrigatório e seleciona exatamente a data econômica do preço. Filtros opcionais:
`asset_ids[]`, `isins[]` e `price_type` (`MKT`, `MD` ou `CURVE`).

Com `price_type`, a consulta é estrita e não procura outro tipo quando o solicitado não existe.
Sem `price_type`, retorna no máximo um preço por ativo, escolhendo nesta ordem: `MKT`, `MD` e
`CURVE`. Ativo sem nenhum preço na data exata não aparece; preço de dia anterior não é usado.
UUID e ISIN continuam sendo query parameters e podem ser repetidos para consultar um ou vários
ativos. Esta rota `GET` não recebe body.

```json
{
  "at_date": "2026-12-06",
  "prices": [
    {
      "asset_id": "4b332012-bd2c-40cd-a45b-1b94eb28630f",
      "isin": "US91282CGM32",
      "asset_name": "US Treasury 10Y",
      "unit_price": "100.520000000000",
      "currency": "USD",
      "price_date": "2026-12-06",
      "price_type": "MKT"
    }
  ]
}
```

`isin` é `null` quando o ativo não possui esse identificador. `unit_price` é texto JSON com 12
casas. Não são expostos versão, fonte, status ou instante de publicação.
