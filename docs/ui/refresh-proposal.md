# Ajuste visual: proposta para aprovação

O mock está em `refresh-preview.html`, servido da raiz do repositório
(`python -m http.server 8091` → `/docs/ui/refresh-preview.html`). A barra no canto alterna **Atual / Proposta** e
três telas: produto, conta e formulário. As imagens ficam ao lado, em `refresh-<tela>-atual.png` e
`refresh-<tela>-proposta.png`.

A proposta é **só CSS**. Ela mantém a fonte Jost, a cor da gestora, os dois temas e os filetes, e nenhum template
muda. No mock, ela é o bloco `[data-look="new"]`. Aprovada, vira uma mudança pequena no `app.css`.

## O que pesa hoje

| Problema | Onde | Efeito |
|---|---|---|
| Texto fino e pequeno: corpo 15px no peso 300; rótulos de 11 a 13,5px | toda a casca | cansa a leitura; números e rótulos somem |
| Contraste baixo: texto "apagado" a ~3:1, filetes a 16% de opacidade | dicas, rótulos, divisões | as seções se misturam; o olho não acha onde começa e termina cada parte |
| Seção em duas colunas (título à esquerda, conteúdo à direita) | detalhes e formulários | leitura em zigue-zague; título longe do conteúdo |
| Rótulos em CAIXA ALTA espaçada | menu, números grandes, resumo | ruído visual e leitura lenta |
| Abas e etapas iguais (pílulas numeradas) | produto, regulamento | navegação parece um passo a passo |
| Título de 56px | todas as telas | empurra o conteúdo para baixo |
| Tabela quebra palavra no meio em tela estreita | listas | "Custódi-a de títulos" |

## O que muda na proposta

1. **Contraste.** Texto de apoio mais claro (passa de 4,5:1) e filetes mais visíveis, nos dois temas.
2. **Tipografia.** Corpo 16px no peso regular; rótulos de campo 14px na cor do texto; nada abaixo de 13px; título
   40px (30px no celular).
3. **Menu.** Grupos em frase normal ("Pessoas e entidades"), não em caixa alta espaçada; itens 15px, mais nítidos.
4. **Seções como painéis.** Título e dica em cima, com o conteúdo embaixo, dentro de um painel com fundo quase igual
   ao da página, borda fina e cantos arredondados.
5. **Números grandes em cartões.** Rótulo em frase e número 26px no peso médio.
6. **Abas sublinhadas, sem número.** Os números ficam só nas etapas (regulamento), que continuam em pílulas.
7. **Largura máxima de 1200px** para o conteúdo, para não esticar em monitor largo.
8. **Campos.** Altura 48px, texto 16px; mensagens de 13,5px.
9. **Tabelas.** Cabeçalho legível; palavra não quebra no meio; no celular, cada linha vira um bloco.

## Fonte (opcional)

O seletor no mock troca a fonte (`?font=`). As imagens estão em `refresh-font-<fonte>.png`.

| Opção | Por que considerar |
|---|---|
| Jost (atual) | Mantém a identidade geométrica; é a mais fina em tamanho pequeno |
| Inter | Feita para interface; a mais legível de 13 a 16px; mais larga |
| IBM Plex Sans | Sóbria, com cara de sistema financeiro |
| Manrope | Moderna, próxima da Jost, porém mais firme |
| Jost nos títulos + Inter no texto | Identidade nos títulos, leitura no resto |

Todas têm licença livre (OFL) e números de largura igual (`tabular-nums`, ligado na proposta para valores e
tabelas). A escolhida é copiada para `web/static/web/vendor/fonts`, como a Jost hoje, porque o app não usa CDN
(ADR 0010). O mock busca as fontes no Google Fonts só para a comparação.

## Decisão a registrar

O item 4 contraria uma regra do `docs/ui.md`: "filetes finos no lugar de caixas". Os painéis são discretos (sem
sombra, sem brilho, fundo quase igual ao da página), mas são caixas. Se aprovado, o `docs/ui.md` muda junto. Se não,
dá para ter só os itens 1–3 e 5–9 e manter as seções com filete, com o título em cima.

## Implementação, se aprovado

- Os itens 1–5 e 7–9 entram no `app.css`; nenhum template muda.
- O item 6 precisa separar no `app.css` a classe das abas da classe das etapas. As etapas do regulamento ganham a
  classe `.steps`, e isso muda um template.
- O `docs/ui.md` é atualizado: tamanhos, regra de painéis, abas e etapas.
- Conferência em todas as telas existentes, nos dois temas e no celular.
