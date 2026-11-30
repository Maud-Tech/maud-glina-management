# accounts: contas da apólice e custos

Responsável por: as contas de cada apólice (onde ficam os ativos), quem custodia e quem executa,
a forma de operação, os dados para conciliação, as tabelas de custo (seguradora e custodiante)
e o histórico disso.
Não faz: posições, extratos, conciliação e cálculo da provisão de custo (entregas futuras);
cadastro de empresas (`entities`) e de papéis (`providers`); apólice (`products`).

Depende de: `products` (apólice, pela fachada `policy_view`/`expired_policy_ids`), `providers`
(papéis, `provider_view`/`provider_names`/`ensure_insurer_role`), `entities` (moeda, por FK).

## Invariantes
- Uma apólice tem N contas. Conta nasce `DRAFT`, só em apólice `ACTIVE`, na moeda da apólice.
- Vigência da conta cabe na da apólice; sem data final = até a apólice acabar.
- Custodiante (papel `CUSTODIAN`) obrigatório; corretora principal (papel `BROKER`) obrigatória
  quando é ela quem executa. Número da conta único por custodiante.
- Status: `DRAFT → ACTIVE | CLOSED`, `ACTIVE ↔ INACTIVE`, `ACTIVE | INACTIVE → CLOSED`; `CLOSED`
  é final. Ativar exige apólice ativa e tabela de custo do custodiante em vigor.
  Custodiante e número da conta só mudam no rascunho.
- Apólice expirada encerra as contas (job `close_accounts_of_expired_policies`, de hora em hora;
  histórico com `changed_by` vazio = sistema).
- Tabela de custo (`FeeSchedule`) é `@append_only`: muda só por versão nova, com início depois
  da anterior e motivo da v2 em diante. Da apólice (cobra a seguradora) ou da conta (cobra o
  custodiante). Mínimo = piso do variável; variável em % a.a., linear ou exponencial, base
  252/360/365 (padrão 252); provisão diária ou mensal; cobrança mensal, proporcional.
- Toda escrita grava `AccountChange` (append-only) na mesma transação.

## Fachada (api.py)
_(vazia até outro módulo precisar de contas: posições, extratos, conciliação)_

## Slices
- `open_account`: abre a conta em rascunho.
- `update_account`: altera a conta (custodiante e número só no rascunho).
- `change_account_status`: ativa, inativa ou encerra.
- `create_fee_schedule`: nova versão da tabela de custo da apólice ou da conta.
- `list_policy_accounts`: contas da apólice, com nomes e a versão do custo em vigor.
- `get_account`: conta com custodiante, corretora e o custo em vigor.
- `list_fee_schedules`: versões da tabela de custo, marcando a que vale hoje.
- `list_account_history`: linha do tempo das contas e custos da apólice.
- `close_accounts_of_expired_policies`: job que encerra contas de apólice expirada.

## Telas
Protótipo aprovado: `docs/ui/accounts-preview.html` (cenários em `docs/ui/accounts-scenarios.md`).
A aba Contas do produto mora aqui (o `products` não importa este módulo): `screens.py` monta o
mesmo cabeçalho e abas do produto; o `products` só aponta para a rota pelo nome. Rotas em
`pages.py`, todas sob `/products/<id>/accounts/`:
- aba Contas (`list_policy_accounts`): contas, custo da seguradora e números grandes;
- `new/` e `<conta>/edit/` (`open_account`, `update_account`, mesmo template);
- `<conta>/` detalhe (`get_account`): custo em vigor, versões, operação, conciliação, histórico;
- `<conta>/status/` POST com confirmação (`change_account_status`);
- `<conta>/fees/new/` e `fees/new/` versão nova do custo do custodiante e da seguradora
  (`create_fee_schedule`), com o valor anterior ao lado e o exemplo de um dia nas duas convenções.
- Permissões: `view`/`add`/`change` em `policyaccount`; `add_feeschedule` para custo.
- Apoio: `display.py` (rótulos, resumo do custo, exemplo, histórico) e `screens.py`.

## Fora das slices
- `queries.py`: leituras repetidas, apólice e prestador pelas fachadas, custo em vigor.
- `roles.py`: confere custodiante e corretora (ativos, com o papel).
- `history.py`, `responses.py`: histórico e formatos de saída.

## domain/
- `account.py`: dados, status e transições, vigência dentro da apólice, corretora obrigatória.
- `fees.py`: termos do custo, versão nova depois da anterior e motivo.
