# Telas de contas e prestadores: proposta para aprovação

> **Aprovado em 30/11/2026 (Victor) e implementado como está no protótipo.** Respostas: 1) Prestadores
> em Pessoas e entidades; 2) aba Contas entre Apólice e Documentos; 3) o exemplo de cálculo fica;
> 4) custo da seguradora na aba Contas e do custodiante na conta. Diferença do protótipo: a lista e a
> tela do prestador não mostram em quantas contas ele é usado (o `providers` fica abaixo do
> `accounts` e não lê contas).

As telas cobrem os módulos `providers` e `accounts`, que já têm tabelas e slices. Nenhum banco muda.
O protótipo é o `accounts-preview.html` (sirva a raiz do repositório, por exemplo `python -m http.server 8091`, e
abra `/docs/ui/accounts-preview.html`). Ele usa o `app.css` do app. Os dados são ilustrativos e nada é gravado.

Imagens: `accounts-providers.png`, `accounts-provider.png`, `accounts-product-tab.png`, `accounts-new.png`,
`accounts-detail.png` e `accounts-fee.png`.

## Navegação

- **Prestadores** é um item novo no grupo Pessoas e entidades, porque prestador é o papel de uma empresa
  já cadastrada.
- **Contas** é uma aba nova no detalhe do produto, entre Apólice e Documentos. A aba lista as contas da
  apólice e o custo da seguradora. A conta e as versões de custo abrem a partir dela.

| Tela | Parâmetro no protótipo | Slice |
|---|---|---|
| Lista de prestadores com busca, papel, arquivados e paginação | `?view=providers` | `list_service_providers` |
| Prestador novo e edição; arquivar com confirmação | `?view=provider` e `&mode=edit` | `register_service_provider`, `update_service_provider`, `archive_service_provider` |
| Aba Contas: contas, custo da seguradora e números grandes | `?view=product` | `list_policy_accounts`, `list_fee_schedules` |
| Abrir conta e editar conta | `?view=account-new` | `open_account`, `update_account` |
| Detalhe da conta: custo em vigor, versões, operação, conciliação, histórico | `?view=account` (`&state=draft` para o rascunho) | `get_account`, `list_fee_schedules`, `list_account_history` |
| Ativar, inativar, encerrar (com confirmação) | botões do detalhe | `change_account_status` |
| Versão nova do custo, do custodiante ou da seguradora | `?view=fee` e `&owner=policy` | `create_fee_schedule` |

## Regras que a tela mostra (quem decide é a slice)

- **Custodiante e corretora.** Só aparecem prestadores com o papel certo e não arquivados. A corretora vira
  obrigatória quando "quem executa" é a corretora.
- **Vigência da conta.** A dica mostra a vigência da apólice. Sem data final, a conta vale até a apólice acabar.
- **Moeda e BIC/SWIFT** aparecem travados: a moeda vem da apólice e o BIC/SWIFT do cadastro do prestador.
- **Ativar sem custo.** Se não houver custo do custodiante em vigor, a confirmação diz o que falta. A lista de
  contas também avisa "sem custo: não pode ativar".
- **Custo.**
  - Ao lado de cada valor que muda aparece o da versão anterior riscado.
  - Um exemplo mostra o custo de um dia sobre USD 10 milhões nas duas convenções, linear e exponencial.
  - O resumo lateral confere a data e o motivo.
- **Versões de custo** mostram qual está "em vigor" e qual é a "próxima". Nenhuma versão é editada depois de salva.
- **Prestador arquivado** sai das listas de escolha; a confirmação diz quantas contas continuam usando ele.
- **Histórico.** Mostra o antes e o depois de cada campo, com autor e motivo. Encerramento feito pelo job aparece
  como "sistema".

## Permissões

O padrão Django por model, como nos produtos:
- prestadores: `view`, `add` e `change` em `serviceprovider`;
- contas: `view_policyaccount`, `add_policyaccount` e `change_policyaccount`;
- custo: `add_feeschedule`.

A aba Contas aparece para quem tem `view_policyaccount`.

## Cenários a validar antes da implementação

- test_provider_pages_require_login_and_permission
- test_provider_list_filters_by_role_and_hides_archived
- test_new_provider_lists_only_companies
- test_provider_archive_asks_confirmation_and_keeps_accounts
- test_accounts_tab_lists_accounts_and_insurer_fee
- test_open_account_offers_only_custodians_and_brokers_with_role
- test_broker_required_message_when_broker_executes
- test_account_outside_policy_validity_shows_field_error
- test_activation_without_custodian_fee_explains_what_is_missing
- test_account_number_locked_after_draft
- test_fee_form_marks_previous_values_and_requires_reason_from_v2
- test_fee_versions_show_in_force_and_upcoming
- test_account_history_shows_system_closing
- test_account_pages_support_both_themes_and_mobile

## Perguntas para aprovar junto

1. Prestadores ficam em "Pessoas e entidades", ou ganham um grupo próprio no menu?
2. A aba Contas entra entre Apólice e Documentos?
3. O exemplo de cálculo (custo de um dia sobre USD 10 milhões) ajuda, ou tira?
4. Na tela de custo, mostramos o custo da seguradora junto com o do custodiante, ou cada um só no seu lugar
   (seguradora na aba Contas, custodiante na conta)?

Ajuste feito junto com o protótipo: no celular, as seções do detalhe passaram a empilhar o título sobre o
conteúdo (`app.css`), o que também corrige o detalhe do produto.
