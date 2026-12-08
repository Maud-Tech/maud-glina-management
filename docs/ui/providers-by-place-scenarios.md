# Prestadores por lugar

> **Aprovado (08/12/2026) e implementado** ([ADR 0014](../adr/0014-providers-by-place.md)). Uma aba nova, "Prestadores e custos", centraliza o cadastro de todos
> os prestadores do produto e das contas. Na tela, cada papel é um campo para adicionar ou alterar;
> por baixo, o sistema grava cada um onde ele pertence (apólice ou conta), conforme o papel.
>
> Ajustes de 08/12 (Victor): linguagem formal; a tela não fala em "na apólice" nem "vem da apólice";
> todos os papéis, inclusive seguradora, custodiante e corretora, são adicionados e alterados aqui.
>
> Diferenças da implementação em relação ao protótipo:
> - Alterar pede a data de saída do atual, até hoje (saída futura é pergunta em aberto), e não
>   pede data de início: o novo vale a partir do registro.
> - Cada vínculo também tem o botão Remover.
> - No caso da seguradora, do custodiante e da corretora, Alterar abre a tela de edição que já
>   existe (da apólice ou da conta), sem janela própria. O custodiante só muda com a conta em
>   rascunho.
> - Papel faltando aparece como aviso na aba, mas não é pendência da apólice.
> - A administradora só aparece quando já está vinculada. O assessor ainda não existe.
> - O papel "Glina" virou **Estruturadora** (`STRUCTURER`), a empresa dona da instalação: não se
>   escolhe; a linha mostra a empresa e só tem "Cadastrar custo" (decisão do Victor, 08/12).

O protótipo é o `providers-by-place-preview.html` (sirva a raiz do repositório, por exemplo
`python -m http.server 8091`, e abra `/docs/ui/providers-by-place-preview.html`). Ele usa o `app.css`
do app. Os dados são ilustrativos e nada é gravado.

Imagens: `providers-by-place-tab.png` (e `-tab-light.png`), `providers-by-place-empty.png`,
`providers-by-place-accounts.png` e `providers-by-place-provider.png`.

## Por que o lugar importa

O lugar define **sobre o que o custo é calculado e de onde ele sai**, e por isso muda o preço:

- **Na apólice:** o % incide sobre o patrimônio da apólice inteira (todas as contas).
- **Na conta:** o % incide sobre o patrimônio daquela conta, na moeda dela, e sai dela.

Hoje qualquer papel pode ser vinculado à apólice ou a qualquer conta, e o vínculo fica dentro da
aba Contas. Com a regra, quem cadastra não escolhe o lugar: a tela mostra só o papel e o prestador,
e o lugar fica por conta do sistema.

## Regra: o papel decide onde o sistema grava (não aparece na tela)

| Papel | Gravado em | Como entra | Quantos |
|---|---|---|---|
| Seguradora | Apólice | Campo da apólice (como hoje) | 1, obrigatória |
| Securitizadora (novo) | Apólice | Vaga da apólice | 1 (a confirmar) |
| Gestora | Apólice | Vaga da apólice | 1 (a confirmar) |
| Glina (novo) | Apólice | Vaga da apólice | 1 (a confirmar) |
| Custodiante | Conta | Campo da conta (como hoje) | 1 por conta, obrigatório |
| Corretora | Conta | Campo da conta (como hoje) | 0 ou 1 por conta |
| Assessor | **Em definição** | Por cliente: app de passivo. Pela apólice: vaga da apólice | — |
| Administradora (existe hoje) | **Em definição** | — | — |

## Telas

| Tela | Parâmetro no protótipo | O que muda |
|---|---|---|
| Aba **Prestadores e custos** (nova, entre Apólice e Contas) | `?view=tab` | Seção "Produto" (seguradora, securitizadora, gestora, Glina) e uma seção por conta (custodiante, corretora). Cada linha: papel, prestador, custo em vigor, "Nova versão do custo" e "Alterar". Números grandes: prestadores, custos em vigor e taxa anual somada |
| Mesma aba, produto novo | `?view=tab&state=empty` | Papel sem prestador aparece como "Não informada" com "Adicionar"; aviso de pendência |
| Alterar o prestador de um papel | botão "Alterar" | Janela com o novo prestador, o término do atual e o motivo; segue para o custo do novo. Seguradora, custodiante e corretora usam a janela própria (gravam na apólice ou na conta) |
| Aba **Contas** | `?view=accounts` | Fica só com as contas; custos e prestadores apontam para a aba nova |
| Prestador novo | `?view=provider` | Papéis novos, cada um dizendo onde aparece |

## Regras que a tela mostra (quem decide é a slice)

- **Cada linha é um papel.** A janela só lista prestadores ativos com aquele papel. "Vincular
  prestador" genérico deixa de existir. O usuário não escolhe onde gravar.
- **Alterar** securitizadora, gestora ou Glina = encerrar o atual (data de término, como o
  desvincular de hoje) e começar o novo no dia seguinte, numa operação só. Versões de custo e
  histórico do anterior ficam guardados.
- **Alterar** seguradora grava na apólice; custodiante e corretora gravam na conta (custodiante só
  com a conta em rascunho, como hoje). São as slices que já existem.
- **Papel sem prestador** aparece como "Não informada" e entra nas pendências (se o papel for
  obrigatório).
- **Custo** continua igual: versões, nada é editado depois de salvo. "Nova versão" abre a tela de
  custo que já existe.
- **Números grandes** somam o variável (% a.a.) e o fixo de cada lugar; mínimos ficam no detalhe.
- Seguradora, custodiante e corretora também podem ser alterados nas telas da apólice e da conta;
  as duas entradas chamam a mesma slice.

## O que muda por baixo (depois da aprovação)

- Papéis novos no `providers` (`SECURITIZER`, `GLINA`; outros conforme as respostas) e uma tabela
  papel → lugar no domínio. O vínculo recusa o lugar errado (`provider_role_wrong_place`).
- Slice nova para trocar o prestador da vaga (encerrar + começar numa transação).
- A aba nova mora no `accounts` (como a aba Contas). API de escrita e `product-setups` ganham as vagas.
- ADR novo (0014). Migration dos papéis novos: do humano.
- Dados atuais: vínculos já abertos no lugar errado aparecem marcados para revisão; nada é apagado.

## Perguntas em aberto (respostas mudam o protótipo)

1. Assessor: pago por cliente ou pela apólice inteira?
2. Glina: empresa cadastrada com custo por apólice, ou taxa padrão igual para todas?
3. Securitizadora, gestora e Glina: exatamente um cada? Algum é obrigatório para aceitar operações?
4. Administradora: continua? Em qual lugar?
5. Algum papel cobra fora de mínimo + fixo + % a.a. (faixas, performance)?
6. O custodiante hoje vinculado à apólice (banco de dev) vira vínculo da conta ou sai?

## Cenários a validar antes da implementação

1. Produto novo mostra os papéis não informados e a pendência.
2. Adicionar a gestora só oferece quem tem o papel de gestora; segue para o custo.
3. Alterar a gestora pede o término da atual; a nova começa no dia seguinte; a antiga e os custos
   dela continuam no histórico.
4. A gestora é gravada na apólice e o custodiante na conta, sem o usuário escolher.
5. Conta em rascunho sem custo do custodiante mostra "não pode ser ativada" na aba nova.
6. A aba Contas não tem mais o bloco de prestadores.
