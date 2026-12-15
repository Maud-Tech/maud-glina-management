# products: produtos, regulamentos e apólices

Responsável por: o produto que a Glina mostra na vitrine, o regulamento dele (apelido: mandato,
`Mandate`) com versões e limites de exposição, a apólice feita com a seguradora, os documentos
(PDF) e o histórico de tudo isso.
Não faz: cliente, pedaço, reserva ou venda (app de passivo); contas da apólice (`accounts`); posições, prazo médio
calculado e fechamentos da apólice (entregas futuras); cadastro de moedas e entidades (`entities`).

Depende de: `entities` (moeda, país, seguradora e emissor, pela fachada `reference_queryset`) e
`assets` (classes de ativo, pelas fachadas `asset_class_codes` e `asset_class_choices`).

## Invariantes
- Produto nasce `DRAFT`. Código e moeda-base só mudam no rascunho; a moeda, só sem apólice.
- Status: `DRAFT → ACTIVE | CLOSED`, `ACTIVE ↔ INACTIVE`, `ACTIVE | INACTIVE → CLOSED`.
  `EXPIRED` só chega com a apólice (`expire_policy`) e só vai para `CLOSED`. `CLOSED` é final e nada
  do produto muda depois.
- Ativar exige regulamento publicado e apólice `ACTIVE` vigente hoje.
- Um produto, uma apólice (constraint `uq_policy_one_per_product`; remover para vários).
- A seguradora aponta para `Entity` (regra do `entities`) e a slice exige `entity_kind = COMPANY`.
- Apólice usa a moeda-base do produto. Apólice expirada não muda.
- Regulamento: um rascunho por produto; versão publicada nunca muda e vale para todos, inclusive
  quem já comprou, a partir de `effective_from`. A versão nova começa depois da anterior e, da
  versão 2 em diante, exige motivo.
- Limites: 0 ≤ mínimo ≤ máximo ≤ 100, um por dimensão e alvo; classe de ativo só se elegível;
  país, moeda e emissor existem no `entities`; ativo único tem alvo vazio.
- Documento é só PDF (conferido pelo conteúdo), até 20 MB, no storage padrão. Nunca é apagado:
  é arquivado.
- Toda escrita grava histórico na mesma transação: produto, apólice e documentos em
  `ProductChange`; regulamento e limites em `MandateChange` (limite pelo id, sem chave
  estrangeira, para sobreviver à remoção). As duas tabelas são `@append_only`.
- Escrita só pelas slices; o admin é somente leitura. Sem evento no outbox (ADR 0008).
- Aceita operações (`domain/operations.py`; qualquer uma, resgate inclusive) só com produto `ACTIVE`,
  apólice `ACTIVE` e vigente no dia, regulamento vigente, pelo menos uma conta ativa e custo da
  seguradora em vigor (zero vale); senão diz os bloqueios (`product_not_active`, `policy_missing`,
  `policy_expired`, `policy_not_in_force`, `mandate_not_in_force`, `active_account_missing`,
  `insurer_fee_missing`, `capital_movement_account_missing`, `cash_asset_missing`). Conta e custo
  vêm do `accounts`; conta padrão e ativo de caixa vêm do `transactions`, por leitores registrados
  (`readiness.py`, ADR 0012). Inativo é pausa; expirado e encerrado não voltam; vigência vencida
  volta a aceitar quando estendida (expirar segue manual). Este app não registra operação.

## Fachada (api.py)
- `policy_view(policy_id)`, `expired_policy_ids()`, `product_view(product_id)`,
  `POLICY_ACTIVE`/`POLICY_EXPIRED`: usados pelo `accounts` (contas da apólice).
- `product_status_counts()`, `product_status_labels()`: para o painel.
- `register_policy_readiness(reader)`, `PolicyReadiness`: o `accounts` registra quem responde
  "tem conta ativa e custo da seguradora?" (ADR 0012).
- `policy_overviews(policy_id=, status=)`: apólice com produto, situação do dia e se tem
  contrato anexado; base da API de apólices (`accounts`).
- Escrita para a criação completa (`onboarding`, ADR 0013): `create_product`, `register_policy`,
  `set_up_mandate` (rascunho + termos + publicação), `change_product_status`, `PRODUCT_ACTIVE` e
  os corpos/respostas das rotas (`CreateProductRequest`, `RegisterPolicyRequest`, ...).

## API de leitura (só leitura, com `X-Api-Key`)
- `GET /api/v1/products` e `GET /api/v1/products/{id}` (`list_products/endpoint.py`): produto,
  apólice, regulamento vigente, `pendencies`, `active_accounts`, `accepts_operations` com os
  bloqueios, `as_of` e `updated_at`.
- `GET /api/v1/products/{product_code}/price` (`get_policy_price/endpoint.py`): último preço
  corrente até a data pedida; fallback `10` é temporário, provisório e explicitamente marcado.
- `GET /api/v1/products/{product_code}/prices` (`list_policy_prices/endpoint.py`): preço corrente
  persistido de cada data do período, sem preencher lacunas com o fallback temporário.
- `GET /api/v1/products/{product_code}/daily-prices` (`list_daily_policy_prices/endpoint.py`):
  preço de cada dia do período com a regra de `/price` (inclusive o fallback); usado pela posição
  do passivo, uma chamada por apólice. A regra do fallback mora em `queries.default_policy_price`.
  Contrato: `docs/contracts/read-api.md`.
  Os caminhos equivalentes sob `/policies` permanecem depreciados durante a transição.

## API de escrita (chave com escopo `write`, ADR 0013)
Cada rota é o `endpoint.py` da slice da tela: mesmo handler, mesmo histórico (autor = cliente
da API). Toda rota exige `Idempotency-Key` e aceita `?dry_run=true` (`shared/api_writes.py`).
- `POST /products`, `PATCH /products/{id}`, `POST /products/{id}/status`
- `POST|PATCH /products/{id}/policy`, `POST /products/{id}/policy/expire` (a apólice mora debaixo
  do produto: 1 para 1; a leitura continua em `/policies/{id}`)
- `POST /products/{id}/mandates`, `PUT /products/{id}/mandates/{mandate_id}`,
  `POST /products/{id}/mandates/{mandate_id}/publish`
  Contrato: `docs/contracts/write-api.md`.

## Prestadores
Ao cadastrar a apólice (ou trocar a seguradora), a seguradora entra no cadastro de prestadores
com o papel de seguradora (`providers.api.ensure_insurer_role`).

## Slices
- `create_product`: cadastra em rascunho (USD por padrão).
- `update_product`: altera dados; código e moeda só no rascunho.
- `change_product_status`: ativa, inativa ou encerra. Inativar e encerrar (fora do rascunho) perguntam ao passivo o que está em aberto e recusam citando tudo (`open_items.py`, ADR 0015).
- `register_policy`: cadastra a apólice (seguradora jurídica, moeda do produto).
- `update_policy`: altera número, seguradora e vigência.
- `expire_policy`: expira a apólice e, com ela, o produto ativo ou inativo; com produto ativo ou inativo, mesma checagem do passivo (ADR 0015).
- `start_mandate_draft`: abre o rascunho da versão seguinte, copiando a última publicada.
- `update_mandate_draft`: grava termos e limites do rascunho (diferença no histórico).
- `publish_mandate`: publica o rascunho com data de vigência (e motivo, da v2 em diante).
- `attach_product_document`: anexa PDF ao produto (e à apólice, se for o caso).
- `archive_product_document`: arquiva o documento.
- `list_products`: lista com código exato ou busca (código, nome, apólice, seguradora), status, se
  aceita operações e alterados desde; todos os termos e limites do regulamento vigente, apólice,
  seguradora e bloqueios. Serve a tela e a API de leitura.
- `get_product`: produto com apólice, regulamento vigente, próximo, rascunho, versões e documentos.
- `list_product_history`: linha do tempo dos dois históricos, do mais novo ao mais antigo.
- `open_product_document`: entrega o PDF de um documento do produto (só com login).
- `get_policy_price`: consulta o preço corrente da apólice ou o fallback temporário explícito.
- `list_policy_prices`: consulta o preço corrente por data em um período inclusivo de até 366 dias.
- `list_daily_policy_prices`: preço de cada dia de um período (até 366), mesma regra de `get_policy_price`.
- `replace_policy_price`: substitui o preço calculado do dia durante o reprocessamento, sem criar
  histórico operacional paralelo. Dia fechado recebe preço `FINAL`; o próximo dia aberto recebe
  a última cota conhecida como `PRELIMINARY`.

## Telas
Protótipo aprovado: `docs/ui/products-preview.html` (cenários em `docs/ui/products-scenarios.md`).
Rotas em `pages.py`; cada tela é `page.py` + `page.html` na slice e grava só pelo handler.
- Lista `/products/` (`list_products`, com filtro e coluna de operações), novo
  (`create_product`), editar (`update_product`).
- Detalhe `/products/<id>/?tab=` com 5 abas (`get_product`): visão geral, regulamento,
  apólice, documentos e histórico. Botões de status e de expirar abrem confirmação.
- Ações sem tela própria (POST e volta ao detalhe): `change_product_status`, `expire_policy`,
  `start_mandate_draft`, `attach_product_document`, `archive_product_document`.
- Apólice nova e editar (`register_policy`, `update_policy`, mesmo template).
- Regulamento `/products/<id>/mandates/<id>/?step=` (`update_mandate_draft`): rascunho em 3
  etapas, com o valor da versão anterior riscado; versão publicada abre só leitura. A etapa 04
  é `publish_mandate`.
- Permissões: ver `view_product`; criar `add_product`; editar, status e documentos
  `change_product`; apólice `add_policy`/`change_policy`; regulamento `change_mandate`.
- Apoio comum: `screens.py` (campos, erros no campo, 404) e `display.py` (rótulos e formatação
  brasileira); pedaços de template `_field.html`, `_form_errors.html`, `_mandate_*.html`.

## Fora das slices
- `queries.py`: leituras repetidas e conferências nos cadastros de outros módulos.
- `history.py`: retratos dos registros e gravação das linhas de histórico.
- `responses.py`: formatos de saída comuns às slices.

## domain/
- `product.py`: status e mudanças permitidas, validação do cadastro, expiração junto com a apólice.
- `operations.py`: se aceita operações no dia e os bloqueios.
- `policy.py`: número e vigência; apólice vigente num dia.
- `mandate.py`: termos e limites do regulamento, o que falta para publicar, vigência e motivo.
- `changes.py`: diferença entre dois retratos (antes e depois por campo).

## Passivo: o que está em aberto (ADR 0015)
- Única leitura externa do módulo: `ports.py` (`OpenItemsReader`), ligada em `config/api.py`.
- `open_items.ensure_no_open_items` recusa com `409 product_has_open_items` (todos os itens na
  `message` e em `open_items`) ou `422 open_items_unavailable` (passivo sem resposta). Nunca cache.
- Testes: a fixture autouse `shareholder_open_items` (conftest da raiz) responde "nada em aberto";
  cadastre itens em `shareholder_open_items.items[<código>]` ou use `.unavailable = True`.
- Pendente: vencimento pela data de fim não passa por essa checagem.
