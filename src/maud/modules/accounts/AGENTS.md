# accounts: contas da apólice e custos

Responsável por: as contas de cada apólice (onde ficam os ativos), quem custodia e quem executa,
a forma de operação, os dados para conciliação, os prestadores vinculados à apólice e às contas
(gestora, administradora...), as tabelas de custo de cada prestador e o histórico disso.
Não faz: posições, extratos, conciliação e cálculo da provisão de custo (entregas futuras);
cadastro de empresas (`entities`) e de papéis (`providers`); apólice (`products`).

Depende de: `products` (apólice, pela fachada `policy_view`/`expired_policy_ids`), `providers`
(papéis, `provider_view`/`provider_names`/`provider_choices`/`insurer_provider_id`/
`ensure_insurer_role`/`role_label`), `products` também por `policy_overviews`, `entities` (moeda, por FK e `reference_queryset`).

## Invariantes
- Uma apólice tem N contas. Conta nasce `DRAFT`, só em apólice `ACTIVE`; moeda escolhida entre
  as ativas do cadastro (padrão: a da apólice).
- Vigência da conta cabe na da apólice; sem data final = até a apólice acabar.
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
- Vínculo (`ServiceLink`): prestador ativo, com o papel, ligado à apólice ou a uma conta; não
  repete vínculo aberto nem quem já é seguradora/custodiante/corretora da dona. Desvincular pede
  a data de saída (entre o dia do vínculo e hoje; `exit_date`) e o prestador não ganha custo novo;
  versões e histórico ficam. Seguradora e custodiante não são vínculos: não saem por aqui.
- `readiness.py`: responde ao `products` se cada apólice tem conta ativa e custo da seguradora
  (registrado em `apps.py`, ADR 0012); a apólice só aceita operações com os dois.
- Toda escrita grava `AccountChange` (append-only) na mesma transação.

- Pendências cadastrais da apólice (`domain/pendencies.py`): vigência acabada sem expirar,
  contrato não anexado, sem regulamento vigente, sem custo da seguradora, sem conta ativa, conta
  em rascunho. Não bloqueiam operação; apólice expirada não tem pendência.

## API de leitura (só leitura, com `X-Api-Key`)
- `GET /api/v1/policies` (ativas; `status=EXPIRED` para as expiradas) e
  `GET /api/v1/policies/{id}` (`list_policies/endpoint.py`): apólice, produto, moeda, situação,
  pendências e contas ativas. Nada de valor de custo (pode ser repassada pela API externa).
  Contrato: `docs/contracts/read-api.md`.

## Fachada (api.py)
- `operations_panel()`: números do painel operacional (usado pela casca `web`): produtos por
  status, apólices, contas, pendências, metas de retorno e custo contratado. Retorno e patrimônio
  ficam vazios (`has_closing` falso) até existir fechamento.

## Slices
- `open_account`: abre a conta em rascunho.
- `update_account`: altera a conta (custodiante e número só no rascunho).
- `change_account_status`: ativa, inativa ou encerra.
- `create_fee_schedule`: nova versão da tabela de custo de um prestador da apólice ou da conta.
- `link_service_provider` / `unlink_service_provider`: vincula e desvincula prestador num papel.
- `list_service_providers`: prestadores da apólice ou da conta, com o custo em vigor de cada um.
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

## Telas
Protótipo aprovado: `docs/ui/accounts-preview.html` (cenários em `docs/ui/accounts-scenarios.md`).
A aba Contas do produto mora aqui (o `products` não importa este módulo): `screens.py` monta o
mesmo cabeçalho e abas do produto; o `products` só aponta para a rota pelo nome. Rotas em
`pages.py`, todas sob `/products/<id>/accounts/`:
- aba Contas (`list_policy_accounts`): contas, prestadores da apólice com o custo de cada um
  (bloco `_providers.html`, montado por `screens.provider_section`) e números grandes;
- `new/` e `<conta>/edit/` (`open_account`, `update_account`, mesmo template);
- `<conta>/` detalhe (`get_account`): prestadores e custos (mesmo bloco), operação, conciliação,
  histórico;
- `links/` e `<conta>/links/` POST vincular; `links/<vínculo>/end/` POST desvincular, com
  confirmação e motivo;
- `<conta>/status/` POST com confirmação (`change_account_status`);
- `<conta>/fees/new/` e `fees/new/` versão nova do custo (`create_fee_schedule`); `?provider=`
  escolhe o prestador (sem ele: custodiante / seguradora; não ligado = 404), com o valor anterior
  ao lado e o exemplo de um dia nas duas convenções.
- Permissões: `view`/`add`/`change` em `policyaccount`; `add_feeschedule` para custo;
  `add_servicelink` para vincular e `change_servicelink` para desvincular.
- Apoio: `display.py` (rótulos, resumo do custo, exemplo, histórico) e `screens.py`.

## Fora das slices
- `queries.py`: leituras repetidas, apólice e prestador pelas fachadas, moeda, custo em vigor
  (por prestador) e vínculos abertos.
- `roles.py`: confere o papel do prestador (ativo, com o papel) e diz quem pode cobrar na dona.
- `history.py`, `responses.py`: histórico e formatos de saída.

## domain/
- `account.py`: dados, status e transições, vigência dentro da apólice, corretora obrigatória.
- `pendencies.py`: o que falta no cadastro da apólice.
- `fees.py`: termos do custo (com o dia da provisão mensal), versão nova depois da anterior e
  motivo.
