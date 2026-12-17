# accounts: contas da apólice e custos

Responsável por: as contas de cada apólice (onde ficam os ativos), quem custodia e quem executa,
a forma de operação, os dados para conciliação, os prestadores vinculados à apólice
(securitizadora, gestora, estruturadora), as tabelas de custo de cada prestador e o histórico disso.
Não faz: posições, extratos, conciliação e cálculo da apropriação de custo (feito por `positions`);
cadastro de empresas (`entities`) e de papéis (`providers`); apólice (`products`).

Depende de: `products` (apólice, pela fachada `policy_view`/`expired_policy_ids`), `providers`
(papéis, `provider_view`/`provider_names`/`provider_choices`/`insurer_provider_id`/
`ensure_insurer_role`/`role_label`), `products` também por `policy_overviews`, `entities` (moeda, por FK e `reference_queryset`).

## Invariantes
- Uma apólice tem N contas. Conta nasce `DRAFT`, só em apólice `ACTIVE`; moeda escolhida entre
  as ativas do cadastro (padrão: a da apólice).
- A conta não tem vigência própria nem identificador separado de conta de caixa. Seu ciclo é
  controlado pelo status e pelo ciclo da apólice; custos mantêm suas próprias vigências e versões.
- Custodiante (papel `CUSTODIAN`) obrigatório; corretora principal (papel `BROKER`) obrigatória
  quando é ela quem executa. Número da conta único por custodiante.
- Status: `DRAFT → ACTIVE | CLOSED`, `ACTIVE ↔ INACTIVE`, `ACTIVE | INACTIVE → CLOSED`; `CLOSED`
  é final. Ativar exige apólice ativa e tabela de custo do custodiante em vigor.
  Custodiante, número e moeda da conta só mudam no rascunho.
- Apólice expirada encerra as contas (job `close_accounts_of_expired_policies`, de hora em hora;
  histórico com `changed_by` vazio = sistema).
- Tabela de custo (`FeeSchedule`) é `@append_only`: muda só por versão nova, com início depois
  da anterior e motivo da v2 em diante. Cada prestador tem a própria sequência de versões na
  dona. Na apólice cobram a seguradora (padrão) e os vinculados à apólice; na conta, o
  custodiante (padrão), a corretora e os vinculados à conta (`fee_provider_not_linked` se não).
  Mínimo = piso do variável; variável em % a.a., linear ou exponencial, base 252/360/365
  (padrão 252); provisão diária ou mensal (mensal pede o dia do mês, 1 a 31; mês curto usa o
  último dia); cobrança mensal, proporcional. Ativar a conta olha só o custo do custodiante.
- Cada papel fica num lugar (`domain/placement.py`, ADR 0014): seguradora na apólice
  (`products`); securitizadora, gestora de recursos e estruturadora vínculo da apólice, um por papel
  (`409 service_link_role_taken`); administradora vínculo da apólice (papel antigo); custodiante e
  corretora campos da conta. Conta não recebe vínculo (`422 provider_role_wrong_place`).
- Vínculo (`PolicyProvider`, tabela `accounts_policyprovider`; na API `/service-links`):
  prestador ativo, com o papel, ligado à apólice (não há coluna de conta); não
  repete vínculo aberto nem quem já é seguradora/custodiante/corretora da dona. Desvincular pede
  a data de saída (entre o dia do vínculo e hoje; `exit_date`) e o prestador não ganha custo novo;
  versões e histórico ficam. Seguradora e custodiante não são vínculos: não saem por aqui.
- `readiness.py`: responde ao `products` se cada apólice tem conta ativa e custo da seguradora
  (registrado em `apps.py`, ADR 0012); a apólice só aceita operações com os dois.
- Toda escrita grava `AccountChange` (append-only) na mesma transação.
- A apólice escolhe uma `CostPaymentAccount` por moeda entre suas contas ativas. Ela será usada
  para liquidar as obrigações mensais; configurar a conta não movimenta caixa.

- Pendências cadastrais da apólice (`domain/pendencies.py`): vigência acabada sem expirar,
  contrato não anexado, sem regulamento vigente, sem custo da seguradora, sem conta ativa, conta
  em rascunho. Não bloqueiam operação; apólice expirada não tem pendência.

## API de leitura (só leitura, com `X-Api-Key`)
- `GET /api/v1/policies` (ativas; `status=EXPIRED` para as expiradas) e
  `GET /api/v1/policies/{id}` (`list_policies/endpoint.py`): apólice, produto, moeda, situação,
  pendências e contas ativas. Nada de valor de custo (pode ser repassada pela API externa).
  Contrato: `docs/contracts/read-api.md`.

## API de escrita (chave com escopo `write`, ADR 0013)
Mesmo handler da tela; `Idempotency-Key` obrigatório; `?dry_run=true` (`shared/api_writes.py`).
- `POST /policies/{id}/accounts`, `PATCH /accounts/{id}`, `POST /accounts/{id}/status`
- `POST /fee-schedules` (dona: `policy_id` ou `account_id`)
- `POST /service-links`, `POST /service-links/{id}/unlink`, `POST /service-links/{id}/replace`
  Contrato: `docs/contracts/write-api.md`.

## Fachada (api.py)
- `operations_panel()`: números do painel operacional (usado pela casca `web`): produtos por
  status, apólices, contas, pendências, metas de retorno e custo contratado. Retorno e patrimônio
  ficam vazios (`has_closing` falso) até existir fechamento.
- Escrita para a criação completa (`onboarding`, ADR 0013): `open_account`,
  `create_fee_schedule`, `change_account_status`, `ACCOUNT_ACTIVE` e os corpos/respostas das rotas.
- `link_service_provider(actor, policy, prestador, papel)`: vincula gestora, estruturadora ou
  securitizadora, pela slice da tela (cadastro básico do ambiente).
- `set_cost_payment_account(actor, policy, moeda, conta)`: a conta pagadora de custos, pela slice
  da tela (cadastro básico do ambiente).
- `policy_account_options()`: opções de conta de uma apólice, incluindo identificador externo,
  moeda e nome do custodiante para filtros e posições.

## Slices
- `open_account`: abre a conta em rascunho.
- `update_account`: altera a conta (custodiante e número só no rascunho).
- `change_account_status`: ativa, inativa ou encerra.
- `create_fee_schedule`: nova versão da tabela de custo de um prestador da apólice ou da conta.
- `link_service_provider` / `unlink_service_provider`: vincula e desvincula prestador num papel.
- `replace_service_provider`: troca o prestador do papel (encerra o atual e vincula o novo, numa
  transação).
- `list_service_providers`: prestadores da apólice ou da conta, com o custo em vigor de cada um;
  `page.py` é a aba Prestadores e custos.
- `list_policy_accounts`: contas da apólice, com nomes e a versão do custo em vigor.
- `get_account`: conta com custodiante, corretora e o custo do custodiante em vigor.
- `list_fee_schedules`: versões da tabela de custo (de um prestador, se pedido), marcando a que
  vale hoje.
- `list_account_history`: linha do tempo das contas e custos da apólice.
- `list_policies`: apólices com produto, situação e pendências cadastrais (API de leitura).
- `get_operations_panel`: números do painel, com filtros (moeda, situação, seguradora,
  custodiante). Custo = soma das taxas em vigor dos prestadores atuais da apólice e das contas
  ativas, mostrado em mediana e faixa; mínimos e fixos por mês, por moeda. As 10 apólices que
  mais precisam de atenção. **Número fixo de consultas** (leituras em lote; o teste trava).
- `close_accounts_of_expired_policies`: job que encerra contas de apólice expirada.
- `set_cost_payment_account`: escolhe a conta ativa que pagará custos por apólice e moeda.

## Telas
Protótipos aprovados: `docs/ui/accounts-preview.html` (cenários em
`docs/ui/accounts-scenarios.md`) e `docs/ui/providers-by-place-preview.html` (aba Prestadores e
custos, `docs/ui/providers-by-place-scenarios.md`).
As abas Prestadores e custos e Contas do produto mora aqui (o `products` não importa este módulo): `screens.py` monta o
mesmo cabeçalho e abas do produto; o `products` só aponta para a rota pelo nome. Rotas em
`pages.py`:
- `/products/<id>/providers/` aba Prestadores e custos (`list_service_providers/page.py`): seção do
  produto (seguradora, securitizadora, gestora, estruturadora) e uma por conta (custodiante, corretora),
  com Adicionar, Alterar, Remover e o custo de cada um; `?from=providers` faz vincular, trocar,
  desvincular e custo voltarem para ela. A estruturadora é fixa (`providers.structurer()`): a
  linha mostra a empresa dona e só tem "Cadastrar custo" (vincula e segue para o custo).
As demais sob `/products/<id>/accounts/`:
- aba Contas (`list_policy_accounts`): contas e números grandes; os prestadores ficam na outra aba;
- `new/` e `<conta>/edit/` (`open_account`, `update_account`, mesmo template);
- `<conta>/` detalhe (`get_account`): prestadores e custos (mesmo bloco), operação, conciliação,
  histórico;
- `links/` POST vincular (só na apólice: a conta não recebe vínculo);
  `links/<vínculo>/end/` POST desvincular, com confirmação e motivo; `links/<vínculo>/replace/`
  POST trocar (`add_policyprovider` e `change_policyprovider`);
- `<conta>/status/` POST com confirmação (`change_account_status`);
- `<conta>/fees/new/` e `fees/new/` versão nova do custo (`create_fee_schedule`); `?provider=`
  escolhe o prestador (sem ele: custodiante / seguradora; não ligado = 404), com o valor anterior
  ao lado e o exemplo de um dia nas duas convenções.
- Permissões: `view`/`add`/`change` em `policyaccount`; `add_feeschedule` para custo;
  `add_policyprovider` para vincular e `change_policyprovider` para desvincular.
- Apoio: `display.py` (rótulos, resumo do custo, exemplo, histórico) e `screens.py`.

## Fora das slices
- `queries.py`: leituras repetidas, apólice e prestador pelas fachadas, moeda, custo em vigor
  (por prestador) e vínculos abertos.
- `roles.py`: confere o papel do prestador (ativo, com o papel) e diz quem pode cobrar na dona.
- `history.py`, `responses.py`: histórico e formatos de saída.

## domain/
- `account.py`: dados, status e transições, corretora obrigatória; datas antigas são aceitas apenas
  transitoriamente por chamadas internas e não são persistidas.
- `pendencies.py`: o que falta no cadastro da apólice.
- `placement.py`: onde cada papel fica (vínculo da apólice ou não; conta não recebe vínculo).
- `fees.py`: termos do custo (com o dia da provisão mensal), versão nova depois da anterior e
  motivo.
