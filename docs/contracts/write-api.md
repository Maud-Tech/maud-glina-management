# API de escrita interna: cadastro de produtos e apólices

Quem escreve: sistemas internos que cadastram produto, apólice, regulamento, contas e custos sem
passar pela tela ([ADR 0013](../adr/0013-write-api-for-registration.md)). Cada rota chama **a mesma
slice da tela**: mesmas regras, mesmos `code` de erro, mesmo histórico.

Forma exata dos payloads: `openapi.json`. Regras gerais (erros, datas, decimais): `README.md`.

## Chave e escopo

- Peça a chave a quem opera o app. Ela é criada uma vez e aparece só nessa hora:
  `uv run python manage.py create_api_client <nome> --scope read --scope write`.
  Revogar: `uv run python manage.py revoke_api_client <nome>`.
- Header `X-Api-Key: mgk_<prefixo>_<segredo>`. Sem chave válida: `401`. Chave sem o escopo
  `write`: `403 forbidden`. As chaves antigas do `MAUD_API_KEYS` só leem.
- O histórico grava o autor como o usuário de serviço do cliente (`API · <nome>`).

## Toda escrita

| Item | Regra |
|---|---|
| `Idempotency-Key` | Obrigatório. Repetir com o mesmo corpo devolve a mesma resposta e não grava de novo. Mesma chave com outro corpo: `409 idempotency_key_reused` |
| `?dry_run=true` | Confere e executa tudo e desfaz no fim: `200` com o que seria gravado. Não grava nada, nem a chave de idempotência |
| Criar | `POST` → `201` (+ `Location` quando há rota de leitura) |
| Alterar | `PATCH` com só os campos que mudam (campo ausente fica como está) |
| Ação | `POST` num sub-recurso: `/status`, `/expire`, `/publish`, `/unlink` |
| Corpo fora do formato | `400 invalid_request` com `fields: [{"field": "policy.policy_number", "message": "..."}]` |
| Regra violada | `422` com o `code` da slice (ex.: `product_activation_requires_published_mandate`) |

## Criação completa numa chamada (recomendada para cadastrar)

`POST /api/v1/product-setups` cria produto, apólice, custo da seguradora, regulamento (e publica),
contas (com custo do custodiante e ativação) e ativa o produto. **Uma transação: ou tudo entra, ou
nada.** Se uma parte falhar, a resposta é o erro da slice e a mensagem começa pela parte
(`"conta 2 (CUST-002): ..."`).

```json
{
  "product": {"code": "GLINA-USD-01", "name": "Glina Dólar", "base_currency": "USD"},
  "policy": {
    "policy_number": "AP-0001",
    "insurer_entity_id": "<uuid da seguradora>",
    "effective_from": "2026-12-01",
    "insurer_fee": {"effective_from": "2026-12-01", "variable_rate_pct": "0.080000"}
  },
  "mandate": {
    "terms": {"risk_level": 2, "eligible_asset_classes": ["EQUITY", "FIXED_INCOME"]},
    "limits": [{"dimension": "ASSET_CLASS", "target": "EQUITY", "min_pct": "0", "max_pct": "20"}],
    "publish_from": "2026-12-01"
  },
  "accounts": [
    {
      "custodian_id": "<uuid do custodiante>",
      "external_id": "CUST-001",
      "effective_from": "2026-12-01",
      "custodian_fee": {"effective_from": "2026-12-01", "variable_rate_pct": "0.050000"},
      "activate": true
    }
  ],
  "activate": true
}
```

- Partes opcionais: `insurer_fee`, `mandate`, `accounts`, `custodian_fee`; `activate` é `false`
  por padrão. Sem `publish_from` o regulamento fica em rascunho.
- Ativar o produto exige regulamento publicado e apólice vigente; ativar a conta exige custo do
  custodiante em vigor. Faltou? `422` e nada é gravado.
- Resposta (`201`, `Location: /api/v1/products/{id}`): `product`, `policy`, `insurer_fee`,
  `mandate` e `accounts[]` (`account`, `custodian_fee`).
- Alterar depois é pelas rotas de cada recurso, abaixo.

## Rotas por recurso

| Rota | O que faz |
|---|---|
| `POST /api/v1/products` | Produto em rascunho. Mínimo: `code`, `name`, `base_currency`. Sem `launch_date`, vale a data do envio. `409 product_code_taken` |
| `PATCH /api/v1/products/{product_id}` | Altera nome, descrição, moeda-base, datas |
| `POST /api/v1/products/{product_id}/status` | `ACTIVE`, `INACTIVE` ou `CLOSED`. Inativar e encerrar: `409 product_has_open_items` se o passivo tem algo em aberto; `422 open_items_unavailable` se não respondeu (ver abaixo) |
| `POST /api/v1/products/{product_id}/policy` | Cadastra a apólice do produto (uma por produto) |
| `PATCH /api/v1/products/{product_id}/policy` | Altera a apólice. `404 policy_not_found` se não há |
| `POST /api/v1/products/{product_id}/policy/expire` | Expira a apólice. Produto ativo ou inativo: mesma checagem do passivo |
| `POST /api/v1/products/{product_id}/mandates` | Abre o rascunho da próxima versão do regulamento |
| `PUT /api/v1/products/{product_id}/mandates/{mandate_id}` | Termos e lista inteira de limites do rascunho |
| `POST /api/v1/products/{product_id}/mandates/{mandate_id}/publish` | Publica (versão publicada nunca muda) |
| `POST /api/v1/policies/{policy_id}/accounts` | Abre conta da apólice em rascunho |
| `PATCH /api/v1/accounts/{account_id}` | Altera a conta |
| `POST /api/v1/accounts/{account_id}/status` | `ACTIVE`, `INACTIVE` ou `CLOSED` |
| `POST /api/v1/fee-schedules` | Nova versão da tabela de custo (dona: `policy_id` ou `account_id`) |
| `POST /api/v1/service-links` | Vincula prestador à apólice: `provider_id`, `role`, `policy_id` (um por papel) |
| `POST /api/v1/service-links/{link_id}/unlink` | Desvincula, com data de saída |
| `POST /api/v1/service-links/{link_id}/replace` | Troca o prestador do papel: `provider_id`, `exit_date`, `reason` |
| `POST /api/v1/policies/{policy_id}/processing-state` | Abre ou fecha o dia corrente: `OPEN X → CLOSED X → OPEN X+1`, sem pular datas |
| `POST /api/v1/transaction-tickets` | Registra boleta de compra, venda, transferência, aporte ou resgate com suas pernas |
| `PATCH /api/v1/transaction-tickets/{ticket_id}` | Edita diretamente uma boleta enquanto sua data ainda estiver aberta |
| `PUT /api/v1/policies/{policy_id}/capital-movement-accounts/{currency}` | Define a conta padrão de aportes e resgates automáticos |
| `POST /api/v1/capital-movements/settled` | Preserva a liquidação do Shareholder e cria a boleta quando a apólice estiver pronta |

### Boletas

  - Compra e venda: duas pernas, uma de ativo e uma de `CashAsset`, com sinais opostos.
    Fundo aberto informa `quotation_date`; a quantidade ainda desconhecida pode ser nula e sai
    como `quantity_origin=CALCULATED` na resposta.
- Transferência: mesmo ativo, contas diferentes da mesma apólice e quantidades opostas.
  - Aporte e resgate: uma perna de caixa; o tipo define o sinal. `policy_share_quantity` pode ser
    enviado por compatibilidade, mas não é definitivo: o processamento o substitui pela cota de D-1.
- Todas as contas pertencem à apólice. `settlement_date` não antecede `operation_date`.
- Sem processamento `OPEN`: `422 processing_not_open`. Data anterior ao dia aberto:
  `422 ticket_date_closed`.
- Caixa nunca usa ativo nulo; a moeda é o `CashAsset` cadastrado.
- A liquidação externa é idempotente por `operation_id`. Sem conta padrão ativa, `CashAsset` ou
  janela compatível, responde `PENDING` com a causa e mantém a inbox para tratamento posterior.

Inativar, encerrar ou expirar com algo em aberto no passivo ([ADR 0015](../adr/0015-suspension-checks-shareholder-open-items.md)):
a recusa cita tudo de uma vez, na `message` e em `open_items`.

```json
{
  "code": "product_has_open_items",
  "message": "Não é possível inativar o produto 202612000001: 2 operações aguardando liquidação; 3 clientes com posição (150,00000000); estoque da Glina de 700,00000000.",
  "open_items": ["pending_operations", "customer_positions", "glina_inventory"]
}
```

Onde cada papel fica ([ADR 0014](../adr/0014-providers-by-place.md)):
- Vínculo da apólice: `SECURITIZER`, `ASSET_MANAGER` (gestora de recursos), `STRUCTURER` e
  `ADMINISTRATOR` (papel antigo).
  A estruturadora é a empresa dona da instalação: só um prestador tem o papel.
- Seguradora: campo da apólice (`PATCH .../policy`).
- Custodiante e corretora: campos da conta (`PATCH /accounts/{id}`).
- Conta não recebe vínculo (não há `account_id` no corpo). Fora do lugar: `422 provider_role_wrong_place`. Papel já ocupado:
  `409 service_link_role_taken` (use `/replace`).

## Em aberto ⚠️

- Os ids da seguradora (`insurer_entity_id`) e do custodiante (`custodian_id`) vêm da tela; ainda
  não há rota de leitura de empresas e prestadores.
- Anexar PDF e cadastrar a seguradora (entidade) pela API ficam para depois.
- Quem recebe cada chave de escrita e por qual canal; limite de chamadas.
