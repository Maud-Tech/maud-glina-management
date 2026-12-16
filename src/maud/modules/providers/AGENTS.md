# providers: prestadores (seguradoras, securitizadoras, gestoras de recursos, estruturadora, custodiantes, corretoras)

Responsável por: os papéis que uma empresa exerce para a gestora (seguradora, securitizadora,
gestora de recursos, estruturadora, custodiante, corretora, administradora), o BIC/SWIFT usado na conciliação e o histórico disso.
Não faz: o cadastro da empresa (`entities`), contas e custos (`accounts`), apólices (`products`).

Depende de: `entities` (empresa, pela fachada `reference_queryset`). Usado por `products`
(seguradora da apólice) e `accounts` (custodiante, corretora, vínculos e custos).

## Invariantes
- Prestador é uma `Entity` jurídica (`entity_kind = COMPANY`); uma empresa, um prestador.
- Pelo menos um papel: `INSURER`, `SECURITIZER`, `ASSET_MANAGER`, `STRUCTURER`, `CUSTODIAN`, `BROKER`,
  `ADMINISTRATOR`. Onde cada papel fica é regra do `accounts` (ADR 0014).
- Os papéis são acumuláveis: a mesma empresa pode ser, por exemplo, seguradora e custodiante.
  Ela só aparece em cada seletor quando possui explicitamente o papel correspondente.
- Estruturadora (`STRUCTURER`) é a empresa dona da instalação: só um prestador ativo tem o papel
  (`409 provider_structurer_taken`).
- BIC/SWIFT opcional, 8 ou 11 caracteres, em maiúsculas.
- Nunca é apagado: é arquivado. Arquivado não muda nem é escolhido em conta nova.
- Tirar um papel não mexe em conta ou apólice que já usa o prestador.
- Toda escrita grava `ProviderChange` (append-only) na mesma transação.

## Fachada (api.py)
- `provider_view(provider_id)`, `provider_names(ids)`: leitura para outros módulos.
- `ensure_insurer_role(entity_id, actor_id)`: a seguradora da apólice entra (ou ganha o papel)
  no cadastro de prestadores; chamada pelo `products` ao cadastrar ou trocar a seguradora.
- `ensure_service_provider(entity_id, roles, actor_id)`: cria o prestador ou acrescenta só os
  papéis que faltam (nunca tira papel nem muda BIC/observações); usada pelo cadastro básico.
- `provider_choices(role)`: opções (id, nome) dos ativos com o papel.
- `structurer()`: a estruturadora (empresa dona da instalação), ou None se ainda não definida.
- `insurer_provider_id(entity_id)`: o prestador da empresa, se já cadastrado.
- `INSURER`, `SECURITIZER`, `ASSET_MANAGER`, `STRUCTURER`, `CUSTODIAN`, `BROKER`, `ADMINISTRATOR`, `ROLES`: os códigos dos papéis;
  `role_label(role)`: o nome do papel na tela (o código antigo `MANAGER`, que ainda aparece no
  histórico, sai como "Gestora de recursos").

## Slices
- `register_service_provider`: cadastra a empresa com seus papéis.
- `update_service_provider`: altera papéis, BIC/SWIFT e observações.
- `ensure_service_provider`: cadastra ou acrescenta os papéis que faltam, pelas duas slices acima.
- `archive_service_provider`: arquiva.
- `list_service_providers`: lista por papel e nome, sem os arquivados por padrão.

## Telas
Protótipo aprovado: `docs/ui/accounts-preview.html` (cenários em `docs/ui/accounts-scenarios.md`).
Item "Prestadores" no grupo Pessoas e entidades. Rotas em `pages.py`:
- `/providers/` lista (`list_service_providers`), `/providers/new/` (`register_service_provider`;
  `?role=` já marca o papel, `?next=` volta para a tela de origem, só endereço do app),
  `/providers/<id>/` ver e alterar (`update_service_provider`, mesmo template do novo),
  `/providers/<id>/archive/` POST com confirmação (`archive_service_provider`).
- Permissões: `view`, `add` e `change` em `serviceprovider`. Arquivado abre só leitura.

## domain/
- `provider.py`: papéis, BIC/SWIFT, prestador ativo e papel exigido.
