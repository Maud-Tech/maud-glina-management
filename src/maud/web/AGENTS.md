# web: a casca das telas

Entrypoint das telas (como o `config/` é da API), [ADR 0010](../../../docs/adr/0010-web-screens-white-label.md). Padrão visual: [`docs/ui.md`](../../../docs/ui.md).
Não tem model nem regra de negócio. Lê dos módulos só pelo `api.py` deles.

## Conteúdo
- `templates/web/base.html`: layout de toda tela (menu, barra de cima, avisos). Tela de slice faz `{% extends "web/base.html" %}` e preenche `title`, `crumb` e `content`.
- `templates/web/_skeleton.html`: esqueleto de carregamento de toda tela. O `app.js` liga a classe `is-loading` (se a espera passar de 120 ms) em link para outra tela, filtro e envio de formulário; o conteúdo dá lugar ao esqueleto até a próxima tela chegar. Link com `target=_blank`, `download` ou `data-no-skeleton` fica de fora. Cargas do htmx: `_skeleton_rows.html` com `hx-indicator` (ex.: janela do painel).
- `templates/web/_sidebar.html`, `_wordmark.html`: menu e marca da gestora.
- `templates/web/login.html`, `dashboard.html`: entrar e painel operacional (protótipo
  `docs/ui/panel-preview.html`), para todo usuário logado. Sem produto: primeiros passos.
- `panel.py`: transforma `accounts.api.operations_panel()` em tela (só apresentação). Tabela com
  as 5 mais urgentes (nome do produto e a apólice, 1 para 1); o botão "Ver as N com pendência"
  abre uma janela (`<dialog>`) que carrega `painel/apolices/` (`dashboard_policies`, pedaço
  `_panel_policies.html`) pelo htmx: só apólices com pendência, busca, páginas de 20, mesmos
  filtros do painel e atalho para a tela de produtos.
- `demo_returns.py`: rentabilidade de EXEMPLO, só com `PANEL_DEMO_RETURNS` (liga apenas com
  DEBUG). Marcada "dados de exemplo" na tela; nada chega à API nem aos módulos. Sai quando
  existir fechamento.
  Filtros do painel pela URL (`currency`, `situation`, `insurer`, `custodian`), aplicados ao
  mudar o campo (`data-autosubmit` no `app.js`).
- `templates/web/_field.html`, `_choices.html`, `_form_errors.html`: campo com rótulo, ajuda, erro e
  valor anterior; escolha em pílulas (rádio ou caixas); erros do formulário. Use com `include ... only`.
- `navigation.py`: o menu. Painel é acesso direto; os demais itens entram no grupo certo, com a
  permissão de quem pode abrir. `Análise` reúne Métricas, Posições e Extrato. Grupo novo leva um
  `icon` (nome do ícone Tabler).
- `context_processors.py`: toda tela recebe `shell` (identidade da gestora, tema, menu).
- `middleware.py`: lê do navegador a quantidade de casas decimais e a disponibiliza somente
  durante a renderização da requisição.
- `views.py`, `urls.py`: entrar, sair, painel.
- `static/web/app.css`: todos os componentes. Tela não traz CSS próprio.
- `static/web/app.js`: troca de tema, prévia da cor, menu recolhível, confirmação (`data-dialog`), linhas repetidas (`data-row-add`/`data-row-remove`) e alvo do limite filtrado pela dimensão.
- `static/web/vendor/`: htmx 2.0.4, fontes Jost (títulos) e Inter 5.1.0 (texto) e ícones Tabler 3.19.0, com as licenças. Nada vem de CDN.

## Invariantes
- Tela grava só pelo handler da slice, nunca direto no model.
- Tema (`dark`/`light`) é escolha de cada pessoa, num cookie; valor desconhecido vira `dark`.
- Casas decimais (0 a 12) também são escolha do navegador; mudar afeta apenas texto exibido.
- Toda tela exige login, menos entrar e as imagens da gestora.
- `app.css` e `app.js` vão com `?v=` (data de modificação): o navegador não usa cópia velha.
- Conteúdo com no máximo 1200px, centralizado em telas grandes.
- Menu só mostra o que a pessoa pode abrir.

## Onde mora a tela de uma slice
`modules/<módulo>/features/<slice>/page.py` + `page.html` (template `modules/<módulo>/features/<slice>/page.html`) e uma linha no `pages.py` do módulo. O `config/urls.py` inclui o `pages.py` de cada módulo que tem tela.
