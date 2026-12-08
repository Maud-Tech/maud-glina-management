# 0013: Cadastro de produtos e apólices também pela API, com chave por cliente e escopo

Status: aceito (07/12/2026). Revisa o item "A API é só de leitura" do [ADR 0008](0008-management-app.md).

## Contexto
Produto, apólice, regulamento, contas e custos só eram cadastrados pela tela. Precisamos cadastrar
essas entidades também por sistema (carga, integração interna), de forma segura, prática e no
mesmo padrão da API de leitura.

Três forças:

- **A regra já existe nas slices.** Tela e API não podem divergir: a API não pode ter regra própria.
- **Quem lê não pode escrever.** Hoje toda chave do `MAUD_API_KEYS` é igual; se a escrita usasse
  esse esquema, a chave de quem só lê passaria a criar apólice.
- **Integração repete chamada** (timeout, queda). Repetir não pode criar de novo.

## Decisão
- **A API ganha rotas de escrita** para produto, apólice, regulamento, contas, custos e prestadores
  vinculados. Cada rota é o `endpoint.py` da **mesma slice** da tela: traduz o JSON para o comando
  e chama o mesmo `handler`. Nenhuma regra nova; erros com os mesmos `code` da tela.
- **Criação completa numa chamada:** `POST /api/v1/product-setups` cria produto, apólice, custo da
  seguradora, regulamento (e publica), contas (com custo do custodiante) e ativa, numa transação só:
  ou tudo entra, ou nada. É só orquestração das slices (módulo `onboarding`). Alteração depois é
  pelas rotas de cada recurso.
- **Cliente de API cadastrado no banco** (`shared.ApiClient`): nome, escopos (`read`, `write`),
  ativo ou revogado e um usuário de serviço. Só o **hash** da chave é guardado; a chave
  (`mgk_<prefixo>_<segredo>`) aparece uma vez, no comando `create_api_client`. Revogar:
  `revoke_api_client`.
- **Escopo por rota:** leitura pede `read`, escrita pede `write`. Sem chave válida: 401. Chave sem o
  escopo: `403 forbidden`. As chaves do `MAUD_API_KEYS` continuam valendo, **só para leitura**.
- **Quem escreveu:** o histórico grava o usuário de serviço do cliente ("API · <nome>").
- **Toda escrita exige `Idempotency-Key`** (`run_idempotent`, escopo = cliente + rota): repetir
  devolve a mesma resposta; a mesma chave com outro corpo, `409 idempotency_key_reused`.
- **`?dry_run=true`** confere e executa tudo dentro de uma transação desfeita no fim: devolve `200`
  com o que seria gravado e não grava nada (nem a chave de idempotência).
- **Padrão:** `POST` cria (`201` + `Location`), `PATCH` altera, ação é `POST` num sub-recurso
  (`/status`, `/expire`, `/publish`, `/unlink`). Corpo inválido: `400 invalid_request` com a lista
  de campos. Decimal como texto, data em ISO.

## Consequências
- Tela e API sempre aplicam a mesma regra: mudou o handler, mudou para os dois.
- `tests/architecture/test_write_scope.py` falha se uma rota que não é `GET` aceitar chave de leitura.
- Tabela nova (`shared_apiclient`): a migration é do humano (ADR 0009).
- Anexar PDF e cadastrar a seguradora (entidade) pela API ficam para depois.
- **Em aberto:** quem recebe cada chave de escrita e por qual canal; limite de chamadas.
