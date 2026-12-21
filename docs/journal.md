# Diário do projeto

Uma entrada por entrega (uma slice, um ajuste, uma decisão pequena). **Mais nova em cima.** Quem escreve é quem entregou, normalmente pedindo à IA no fim da tarefa.
Decisão que vale para o projeto inteiro vira ADR em `docs/adr/`; aqui fica só o link.

Modelo:

```
## AAAA-MM-DD · <módulo> · <o que foi entregue, em poucas palavras>
- **O que mudou:** 1–2 linhas, em linguagem de negócio.
- **Por quê:** o motivo ou o pedido de origem.
- **Pendente / atenção:** o que ficou para depois, riscos, quem precisa olhar.
- **Autor:** nome (+ IA, se usou)
```

---

## 2026-12-21 · products, transactions · teste respeita fachada pública
- **O que mudou:** a integração da abertura do dia passou a ser testada pela fachada pública de
  `products`; a persistência da cota inicial 100 ficou testada dentro do próprio módulo.
- **Por quê:** corrigir a violação arquitetural apontada pelo CI no commit de remoção do fallback.
- **Pendente / atenção:** o teste de aceitação antigo ainda exige o fallback 10 e precisa ser
  atualizado por uma pessoa; agentes não podem editar testes existentes em `tests/acceptance/`.
- **Autor:** Felipe (+ IA)

## 2026-12-21 · jobs, integration · cotações todo dia às 6h, revendo a semana útil
- **O que mudou:** a rotina de cotações roda todo dia às 6h (Brasília), em horário fixo, e não
  mais 24 horas depois de o Worker subir. Cada rodada revê os últimos 5 dias úteis e só preenche os
  dias que faltam; preço gravado nunca é substituído. O agendador do Worker passa a aceitar horário
  fixo com o `CronTrigger` do APScheduler, como o MCore (ADR 0022).
- **Por quê:** pedido do Victor: horário previsível e buraco de um dia sem rodada tapado na próxima.
- **Pendente / atenção:** dependências novas (`apscheduler`, `tzdata`): o deploy precisa de
  `--build`. A variável `MARKET_DATA_LOOKBACK_DAYS` virou `MARKET_DATA_LOOKBACK_BUSINESS_DAYS`
  (padrão 5). Dias úteis contam seg a sex, sem feriado. Worker parado às 6h perde a rodada do dia;
  a seguinte recupera. O `requirements.txt` estava sem `openpyxl` e `redis`; foi regerado.
- **Autor:** Victor (+ IA)

## 2026-12-18 · integration, assets · cotações diárias de câmbio e índices
- **O que mudou:** o Worker busca uma vez por dia a PTAX de fechamento (USD e EUR em BRL, BCB) e os
  índices S&P 500, Nasdaq Composite, Dow Jones e SOFR Index (FRED), e grava como preço MKT dos
  ativos. Comando `import_market_prices` para carga histórica. Cadastro dos índices em
  `seeds/market-indices.json`. O `seed_environment` passa a ler o arquivo em UTF-8 (falhava no
  Windows com acento).
- **Por quê:** preencher câmbio e índices sem digitação. Escolha das fontes no ADR 0021.
- **Pendente / atenção:** cadastrar os índices em cada ambiente com `seed_environment`; nunca
  sobrescreve preço já gravado (diferença só no log). Índice europeu/asiático precisa de fonte paga.
- **Autor:** Victor (+ IA)

## 2026-12-16 · positions · extrato abre com eventos do ativo
- **O que mudou:** a tela do extrato passa a mostrar os eventos do ativo, nas etapas Reconhecimento
  e Liquidação, e ganha o filtro "Evento do ativo". Antes dava erro 500 em período com evento.
- **Por quê:** o processamento de eventos gravava uma etapa e um movimento que a tela não conhecia.
- **Pendente / atenção:** o mesmo valor aparece nas duas etapas (vira valor a receber, depois caixa);
  não somar as linhas. Avisar o Felipe, autor da tela e do processamento.
- **Autor:** Walter (+ IA)

## 2026-12-16 · onboarding, assets, accounts, local-test · eventos e custos no teste gestão x mcore
- **O que mudou:** o cadastro básico aceita eventos de renda já pagos e os demais prestadores da
  apólice com custo. O teste local ganhou dois produtos: 0,6% só da Maud e 0,2% + 0,2% + 0,2%. A
  comparação com o mcore separa a diferença em eventos, custo e sobra, e há um SQL que põe a taxa de
  0,6% na carteira de teste do mcore (quem roda é uma pessoa).
- **Por quê:** conferir o retorno da gestão com custo e com eventos (`local-test/PROCESSING-TEST.md`).
- **Pendente / atenção:** funções novas nas fachadas de `assets` (`ensure_event`) e `accounts`
  (`link_service_provider`); avisar o time. O custo segue em D-1 (ADR 0018) e no mcore é sobre o
  próprio dia: essa diferença aparece no Excel.
- **Autor:** Walter (+ IA)

## 2026-12-16 · products · preço sintético removido
- **O que mudou:** a gestão não devolve mais a cota temporária 10. A primeira abertura persiste
  cota preliminar 100; sem preço conhecido, as consultas informam produto e data no erro 404.
- **Por quê:** impedir operação e posição com preço inventado e tornar a causa operacional clara.
- **Pendente / atenção:** `ENABLE_DEFAULT_POLICY_PRICE` e `DEFAULT_POLICY_PRICE` não são mais lidas.
- **Autor:** Felipe (+ IA)

## 2026-12-16 · assets, positions · eventos simples no fechamento diário
- **O que mudou:** dividendos, juros, cupons, JCP, prêmios e distribuições de fundos passam a
  reconhecer um direito pela posição da Data COM e transformá-lo em caixa somente na liquidação
  efetiva. Revisões, cancelamentos, consultas históricas e reprocessamento preservam a memória por lote.
- **Por quê:** completar o processamento de eventos sem duplicar renda, caixa, cotas ou alterar FIFO.
- **Pendente / atenção:** o humano deve gerar e aplicar as migrations. Conciliação de crédito
  importado, impostos, amortização de principal e eventos societários continuam fora do MVP.
  As fachadas, models e contratos de posição/extrato mudaram; avisar o time.
- **Autor:** Felipe (+ IA)

## 2026-12-16 · local-test · carteira de teste no mcore e comparação em Excel
- **O que mudou:** SQL que cria e apaga no mcore a carteira igual à do teste (quem roda é uma
  pessoa) e `local-test/compare.py`, que só lê os dois bancos e o do passivo e grava um Excel:
  resumo, dia a dia, posições, boletas e passivo.
- **Por quê:** etapas 5 e 6 do teste gestão x mcore (`local-test/PROCESSING-TEST.md`).
- **Pendente / atenção:** com a carteira real do mcore, 18 dos 19 dias batem; em 30/11 o mcore tem
  US$ 743,99 a mais, o dividendo do PIMCO. O processamento da gestão ainda não aplica eventos de
  ativos (dividendo, cupom, juros).
- **Autor:** Walter (+ IA)

## 2026-12-16 · onboarding, transactions, positions · roteiro de teste de processamento
- **O que mudou:** `local-test/scenario.json` descreve novembro de 2026 (aportes, compras, vendas
  e resgate) e `local-test/run-scenario.sh` roda o mês dia a dia: o passivo cria e liquida os
  aportes e resgates com o relógio parado no dia, a gestão recebe pelo outbox, lança as boletas
  e processa (comando `scenario_day`). O produto de teste passou a `202611999901` (o passivo só
  aceita 12 dígitos).
- **Por quê:** etapas 3 e 4 do teste gestão x mcore (`local-test/PROCESSING-TEST.md`).
- **Pendente / atenção:** fachadas novas em `transactions` e `positions`; avisar o time. Faltam a
  carteira igual no mcore e a comparação dia a dia.
- **Autor:** Walter (+ IA)

## 2026-12-16 · assets, onboarding · ativos e preços no cadastro básico do ambiente
- **O que mudou:** o `seed_environment` passa a cadastrar ativos genéricos e seus preços. O
  arquivo do teste local traz quatro ativos da carteira CHAMBANOMASOFFSHOREXXX do mcore, com os
  preços de 30/09, 30/10 e 30/11/2026 copiados de lá.
- **Por quê:** etapa 2 do teste de processamento gestão x mcore: mesmo preço nos dois por
  construção. Ativo genérico faz a mesma conta do mcore (quantidade × preço).
- **Pendente / atenção:** fachada nova em `assets`; avisar o time. Cadastro automático só de
  ativo genérico.
- **Autor:** Walter (+ IA)

## 2026-12-16 · onboarding, entities, providers, accounts, transactions · cadastro básico do ambiente
- **O que mudou:** comando `seed_environment` lê um arquivo JSON e deixa o ambiente pronto para
  operar: moedas, países, empresas com papéis, produto completo e contas padrão de aporte/resgate
  e de custos. Só cria o que falta, nunca altera; sem `--apply` só mostra. Exemplo de teste em
  `local-test/seed.json`; ambiente local com gestão e passivo em `local-test/`.
- **Por quê:** subir um ambiente de teste do zero para processar um período e comparar com o
  mcore, e repetir o mesmo cadastro em produção com outro arquivo.
- **Pendente / atenção:** fachadas novas em `entities`, `providers`, `accounts` e `transactions`;
  avisar o time. Próximas etapas: ativos e preços, roteiro de boletas e comparação com o mcore.
- **Autor:** Walter (+ IA)

## 2026-12-15 · positions · rentabilidade desde o primeiro fechamento
- **O que mudou:** o primeiro retorno diário e o retorno acumulado desde a criação passam a usar
  a cota inicial 100 como base quando ainda não existe fechamento anterior.
- **Por quê:** perdas ou ganhos do primeiro dia já afetavam o patrimônio e a cota, mas ficavam
  invisíveis na rentabilidade exibida.
- **Pendente / atenção:** nenhuma migração; a série de fechamentos não foi alterada.
- **Autor:** Felipe (+ IA)

## 2026-12-15 · assets, positions · conversão cambial cruzada via BRL
- **O que mudou:** na ausência de taxa direta ou inversa, conversões entre moedas passam a usar
  os preços de seus ativos de caixa em BRL. A perna mais antiga determina a data e o aviso da taxa.
- **Por quê:** permitir que a operação cadastre todos os preços normalmente em relação ao BRL,
  sem manter cada combinação de moedas ([ADR 0020](adr/0020-brl-as-exchange-rate-bridge.md)).
- **Pendente / atenção:** não há triangulação por outras moedas nem múltiplos saltos. A fachada de
  `assets` mudou; avisar o time.
- **Autor:** Felipe (+ IA)

## 2026-12-15 · assets, positions · conversão cambial no processamento
- **O que mudou:** preços dos ativos de caixa passam a funcionar como taxas diretas ou inversas.
  Ativos, caixa, obrigações e custos são convertidos para o fechamento; custos permanecem
  apropriados e pagos na moeda contratada. A prévia mostra taxa ausente ou antiga.
- **Por quê:** permitir apólices com exposições e custos em moedas diferentes da moeda-base sem
  manter um cadastro cambial paralelo
  ([ADR 0019](adr/0019-currency-conversion-from-cash-asset-prices.md)).
- **Pendente / atenção:** não há triangulação por terceira moeda; é necessário cadastrar uma taxa
  direta ou inversa. Fachada de `assets` e contrato de interpretação das posições mudaram; avisar o time.
- **Autor:** Felipe (+ IA)

## 2026-12-15 · products, accounts · paridade cadastral no agregado de produtos
- **O que mudou:** `/products` passou a trazer `pendencies` e `active_accounts` calculados pela
  mesma regra e pela mesma leitura em lote usadas em `/policies`.
- **Por quê:** permitir a retirada futura da rota depreciada sem perder a situação cadastral da
  apólice no agregado canônico de produto.
- **Pendente / atenção:** contrato, fachada de `products` e integração invertida com `accounts`
  mudaram; avisar o time. `/policies` continua disponível durante a migração.
- **Autor:** Felipe (+ IA)

## 2026-12-15 · assets, transactions, positions · boleta adaptativa e busca universal
- **O que mudou:** o cadastro de boletas busca ativos por nome, código, ticker ou identificador,
  adapta os campos à operação e ao ativo e calcula quantidade, PU ou financeiro a partir dos
  outros dois. Compra e venda usam uma única conta para ativo e liquidação; transferência mantém
  origem e destino. A listagem filtra vários ativos e a venda mostra a posição do último fechamento.
- **Por quê:** reduzir o preenchimento técnico por pernas e tornar a operação compatível com as
  diferenças entre ativos negociáveis, transferências e fundos abertos.
- **Pendente / atenção:** a posição disponível é uma referência do último fechamento; o
  processamento continua sendo a validação econômica definitiva. A fachada de `assets` mudou e o
  time deve ser avisado.
- **Autor:** Felipe (+ IA)

## 2026-12-15 · positions · reprocessamento deixa a data-alvo aberta
- **O que mudou:** reprocessar reconstrói somente os úteis anteriores à data-alvo e deixa essa
  data aberta para editar boletas. Ao voltar ao primeiro dia da apólice, não sobra fechamento
  anterior; depois da correção, o processamento normal fecha o dia.
- **Por quê:** antes o reprocessamento fechava imediatamente a própria data que precisava ser
  corrigida, tornando impossível editar o primeiro dia da apólice.
- **Pendente / atenção:** a data final de reprocessamento precisa ser útil.
- **Autor:** Felipe (+ IA)

## 2026-12-15 · positions, transactions · pagamento de obrigação de custo
- **O que mudou:** a tela Custos consulta competências e agenda a quitação integral pela conta
  pagadora. Uma boleta interna baixa caixa e obrigação no processamento, aparece no extrato e é
  reaplicada uma única vez quando o dia reaberto é processado novamente.
- **Por quê:** completar a separação entre apropriação, obrigação e pagamento sem cobrar o custo
  duas vezes no PL, conforme [ADR 0018](adr/0018-daily-cost-accrual-and-monthly-payable.md).
- **Pendente / atenção:** o responsável pelo ambiente deve gerar e aplicar a migration de
  `positions`; pagamento parcial e automático continuam fora do escopo.
- **Autor:** Felipe (+ IA)

## 2026-12-15 · accounts, positions · custos diários e obrigação mensal
- **O que mudou:** custos de cada prestador são apropriados em dias úteis sobre D−1, reduzem PL e
  cota sem mexer no caixa e viram obrigação no último útil do mês. A aba Contas configura uma
  conta pagadora por apólice e moeda; Posições e Extrato mostram o passivo e a despesa.
- **Por quê:** separar competência, obrigação e futuro pagamento, com memória reproduzível da
  tabela, base, taxa e fator usados, conforme [ADR 0018](adr/0018-daily-cost-accrual-and-monthly-payable.md).
- **Pendente / atenção:** pagamento financeiro e câmbio de custos ficam para entregas próprias.
  O responsável pelo ambiente deve gerar e aplicar migrations de `accounts` e `positions`.
- **Autor:** Felipe (+ IA)

## 2026-12-15 · products, positions · produto como agregado da API de leitura
- **O que mudou:** `GET /products` permanece a leitura única de produto e apólice; preço, série e
  posição ganharam caminhos canônicos sob `/products/{product_code}`. A posição de uma data exata
  agora inclui fechamento, totais, contas, custodiantes, lotes, valores e obrigações.
- **Por quê:** produto e apólice são 1:1 e não precisam de dois catálogos públicos concorrentes.
- **Pendente / atenção:** os GETs antigos sob `/policies` ficam depreciados apenas para permitir
  deploy sem interrupção. Contrato, OpenAPI e fachadas consumidas pelo Gateway mudaram; avisar o time.
- **Autor:** Felipe (+ IA)

## 2026-12-15 · positions, transactions · calendário somente no Processamento
- **O que mudou:** Boletas deixou de abrir, fechar ou processar dias e passou a apontar para o menu
  de Processamento. Processar fecha o dia e abre o próximo útil automaticamente; reprocessar é a
  única forma operacional de voltar. O detalhe exibe somente as 10 execuções recentes da apólice.
- **Por quê:** manter o controle temporal num único lugar e evitar ações manuais redundantes de
  abertura e fechamento.
- **Pendente / atenção:** as rotas internas antigas permanecem para compatibilidade, mas não são
  oferecidas pela interface de Boletas.
- **Autor:** Felipe (+ IA)

## 2026-12-15 · shared · cache em Redis invalidado por geração
- **O que mudou:** Redis no compose (sem porta, com senha e ACL, sem disco) e `maud.shared.cache`: toda gravação no banco troca a geração depois do commit, então o cache nunca devolve dado de antes de uma gravação feita pelo app. Rota de preços do período (`daily-prices`) passa a usar o cache.
- **Por quê:** pedido de cache por app; regra do humano: usar quando possível, sem nunca arriscar dado errado em operação ([ADR 0017](adr/0017-redis-cache-with-generation.md)).
- **Pendente / atenção:**
  - Servidor: `REDIS_PASSWORD` no `.env` (`openssl rand -hex 32`) antes do `docker compose up`; sem ela o compose recusa subir.
  - SQL direto no banco: rodar `python manage.py clear_cache` depois (o compose já roda após o `migrate`).
  - Mexeu em `shared/` e nas instruções dos agentes: avisar o time.
- **Autor:** Walter (+ IA)

## 2026-12-15 · positions, products · cursor e preço coerentes no reprocessamento
- **O que mudou:** reprocessar agora remove a cauda, reabre a data inicial e avança o cursor a cada
  útil concluído. Uma falha deixa esse dia aberto e fecha somente até o anterior. Preço de dia
  fechado é definitivo; o dia aberto carrega a última cota como provisória.
- **Por quê:** abertura, último fechamento e situação do preço precisam representar a mesma série
  econômica, inclusive quando a reconstrução falha no primeiro dia.
- **Pendente / atenção:** esta decisão substitui a preservação dos fechamentos posteriores em caso
  de falha descrita na entrega anterior. Fachadas de `products` e `transactions` mudaram.
- **Autor:** Felipe (+ IA)

## 2026-12-15 · positions, web · processamento unificado e precisão visual
- **O que mudou:** a fila permite selecionar até 100 apólices, configurar o primeiro dia e
  enfileirar processamento ou reprocessamento. O Worker executa cada calendário separadamente e a
  tela acompanha estados e erros. A barra superior controla de 0 a 12 casas decimais exibidas.
- **Por quê:** operar muitos calendários numa única tela e evitar números sempre apresentados com
  8 ou 12 casas, sem perder a precisão econômica armazenada.
- **Pendente / atenção:** o Worker precisa estar ativo em produção. `ProcessingRun.Status` e as
  fachadas de `transactions` mudaram; não há migration no git conforme a política do projeto.
- **Autor:** Felipe (+ IA)

## 2026-12-15 · products · preço da apólice em cada dia do período
- **O que mudou:** `GET /api/v1/policies/{product_code}/daily-prices` devolve o preço de cada dia de um período (até 366 dias) numa chamada, com a mesma regra da consulta de um dia, inclusive o preço temporário. A regra do preço temporário passou para `queries.default_policy_price`, usada pelas duas rotas.
- **Por quê:** a posição do passivo pedia o preço de um dia por vez: um ano com 3 apólices dava ~1.100 chamadas, o porteiro desistia em 5 s e o passivo ficava preso.
- **Pendente / atenção:** publicar a gestão antes do passivo (o passivo passa a usar essa rota). Contrato de leitura mudou; avisar o time.
- **Autor:** Walter (+ IA)

## 2026-12-14 · positions, transactions, web · fechamento calculado e telas de análise
- **O que mudou:** fechar o dia pela tela de Boletas agora calcula o fechamento e só então abre o
  próximo útil. O novo grupo Análise traz Métricas, Posições e Extrato, com PL, cotas, retorno,
  fotografia por conta/lote e efeitos econômicos do período.
- **Por quê:** disponibilizar o resultado do processamento diário à operação e impedir que um dia
  seja fechado sem calcular suas posições e métricas.
- **Pendente / atenção:** custos, impostos e câmbio permanecem fora. As fachadas de `accounts` e
  `transactions` mudaram; não há migration nesta entrega, e o time deve ser avisado dos contratos.
- **Autor:** Felipe (+ IA)

## 2026-12-14 · positions · processamento e reprocessamento em período
- **O que mudou:** a apólice pode processar vários úteis sequencialmente e reprocessar um intervalo
  inclusivo com motivo. Cada dia confirma isoladamente; a primeira falha interrompe a execução e
  preserva os resultados antigos ainda não reconstruídos. Posições usam FIFO, aportes e resgates
  usam a cota de D-1 e todo fechamento nasce preliminar.
- **Por quê:** permitir fechar e corrigir a série diária sem manter múltiplas versões concorrentes.
- **Pendente / atenção:** custos, impostos, câmbio e calendários configuráveis continuam fora; nesta
  entrega o calendário é BR ANBIMA. Models e fachadas de `positions`, `products` e `transactions`
  mudaram: o responsável deve gerar/aplicar migrations e avisar o time.
- **Autor:** Felipe (+ IA)

## 2026-12-14 · assets, entities · ativo de caixa automático por moeda
- **O que mudou:** criar ou editar uma moeda agora cria e sincroniza seu ativo de caixa; moedas antigas são preenchidas de forma idempotente após `migrate`. A família Caixa saiu da criação manual de ativos no front.
- **Por quê:** Real, Euro, Dólar e demais moedas já devem estar disponíveis como caixa sem exigir um segundo cadastro operacional.
- **Pendente / atenção:** sem migration. A fachada de `entities` mudou e o preenchimento automático escreve em `assets`; avisar o time.
- **Autor:** Felipe (+ IA)

## 2026-12-14 · assets, accounts, transactions · preços de ativos e conta padrão em Contas
- **O que mudou:** preços de ativos ganharam consulta com filtros, cadastro unitário e importação XLSX atômica para MKT, MD e CURVE. A conta padrão de aportes e resgates saiu de Boletas e passou para Produto → Contas.
- **Por quê:** centralizar preços dos ativos no Management e manter configurações de conta no próprio menu de contas.
- **Pendente / atenção:** o lote rejeita o arquivo inteiro quando uma linha falha e nunca sobrescreve preço existente. Não há migration; telas, dependências e modelo XLSX mudaram, avisar o time.
- **Autor:** Felipe (+ IA)

## 2026-12-14 · transactions · conta padrão de aportes e resgates na tela
- **O que mudou:** a tela de Boletas passou a mostrar e permitir alterar a conta padrão usada nas liquidações automáticas do Shareholder, limitada às contas ativas da moeda-base da apólice.
- **Por quê:** a configuração necessária para transformar aportes e resgates recebidos em boletas não deve depender de API ou shell.
- **Pendente / atenção:** sem migration; a ação exige a permissão de alteração de `CapitalMovementAccount`. Tela, rota web e documentação visual mudaram; avisar o time.
- **Autor:** Felipe (+ IA)

## 2026-12-14 · transactions, products · confirmação e reavaliação de boleta externa
- **O que mudou:** recebimentos sem pré-requisito retornam `202/PENDING` e são reavaliados na repetição; somente a criação da boleta retorna `BOOKED`. Produtos expõem também a ausência de conta padrão e ativo de caixa como bloqueios operacionais.
- **Por quê:** impedir falso sucesso e bloquear novas operações enquanto a apólice não consegue transformar a liquidação em boleta.
- **Pendente / atenção:** não há nova migration nesta entrega; produtos, transactions e contrato da rota mudaram, avisar o time.
- **Autor:** Felipe (+ IA)

## 2026-12-14 · accounts · conta sem vigência nem conta de caixa separada
- **O que mudou:** abrir e editar conta não pede mais datas nem “Conta de caixa”; as três colunas foram retiradas do modelo. O ciclo usa status e apólice, enquanto as versões de custo preservam suas vigências. Uma empresa pode acumular os papéis de seguradora e custodiante, mas precisa ter ambos marcados para aparecer nos dois contextos.
- **Por quê:** a relação operacional entre conta e custodiante não precisa de um período independente da apólice.
- **Pendente / atenção:** o responsável pelo ambiente deve gerar e aplicar a migration de `accounts`, que remove `effective_from`, `effective_until`, `cash_account_id` e a constraint de datas. Contrato, OpenAPI e telas de contas mudaram; avisar o time.
- **Autor:** Felipe (+ IA)

## 2026-12-14 · transactions · aportes e resgates liquidados pelo Shareholder
- **O que mudou:** o Management recebe liquidações idempotentes, preserva cada operação numa inbox e cria uma boleta de caixa com sinal positivo para aporte e negativo para resgate. A conta padrão é configurável por apólice e moeda.
- **Por quê:** completar o fluxo Gateway → Shareholder → Management sem criar boleta antes da liquidação nem perder movimentos por falha operacional.
- **Pendente / atenção:** pendências por dia fechado aguardam a futura rotina de reprocessamento; o responsável pelo ambiente deve gerar e aplicar a migration de `transactions`. Contrato, OpenAPI, models e rotas mudaram; avisar o time.
- **Autor:** Felipe (+ IA)

## 2026-12-14 · positions · fila escalável de processamento por apólice
- **O que mudou:** Processamento abre numa fila paginada no servidor, com busca, filtros de estado e moeda e indicadores de boletas, operações, cotações, liquidações, avisos e bloqueios. O detalhe mantém os quatro cards e volta preservando os filtros.
- **Por quê:** operar muitas apólices sem carregar todas no navegador nem depender de um seletor unitário, aproveitando os acertos da tela do MCore sem repetir suas limitações.
- **Pendente / atenção:** `products.api` e `transactions.api` ganharam consultas em lote; avisar o time. Ações em lote só serão habilitadas junto do motor assíncrono, com isolamento e persistência de cada execução.
- **Autor:** Felipe (+ IA)

## 2026-12-14 · web · navegação operacional simplificada
- **O que mudou:** Painel virou acesso direto no menu, sem o agrupamento redundante Carteira; Casas de negociação e Listagens passaram para Operação junto de Boletas e Processamento.
- **Por quê:** aproximar no menu as telas usadas no mesmo fluxo operacional e reduzir um nível desnecessário para o painel.
- **Pendente / atenção:** `navigation.py`, a barra lateral e o CSS da casca mudaram; avisar o time.
- **Autor:** Felipe (+ IA)

## 2026-12-14 · positions · conferência diária antes do processamento
- **O que mudou:** nova tela de Processamento seleciona a apólice e mostra o dia aberto, efeitos de operação, cotização e liquidação, preços necessários, bloqueios e avisos de preço antigo.
- **Por quê:** permitir que a operação confira entradas reais antes de executar o futuro motor econômico, sem misturar processamento e fechamento do dia.
- **Pendente / atenção:** `assets.api` e `transactions.api` ganharam consultas usadas pela tela; avisar o time. O botão de execução permanece desabilitado até a slice que grava posições, obrigações e versão preliminar existir.
- **Autor:** Felipe (+ IA)

## 2026-12-14 · transactions · boletas preparadas para fundos com cotização futura
- **O que mudou:** boletas de fundos abertos ganharam data de cotização e permitem quantidade pendente, identificada como informada ou calculada. A leitura para o futuro motor agora separa operação, cotização e liquidação por data exata.
- **Por quê:** suportar aplicações e resgates com cotização futura sem duplicar efeitos no fechamento diário.
- **Pendente / atenção:** `assets.api`, os models e o contrato de escrita mudaram; avisar o time. O responsável pelo ambiente deve gerar e aplicar as migrations de `transactions`. Calendários, cálculo da quantidade e motor econômico continuam na entrega de processamento.
- **Autor:** Felipe (+ IA)

## 2026-12-14 · transactions · operação de boletas pela tela
- **O que mudou:** a gestão ganhou listagem e filtros por apólice, criação, consulta e edição de boletas, além dos comandos para fechar o dia e abrir o próximo. Permissões e o estado do processamento controlam as ações disponíveis.
- **Por quê:** permitir que a operação use as boletas já disponíveis na API diretamente pelo sistema de gestão.
- **Pendente / atenção:** as fachadas de `products`, `accounts` e `assets` ganharam opções de leitura para os seletores; avisar o time. O fechamento ainda muda apenas a janela de edição, pois o motor econômico será uma entrega posterior.
- **Autor:** Felipe (+ IA)

## 2026-12-11 · transactions · boletas e janela diária de edição
- **O que mudou:** o Management ganhou boletas de compra, venda, transferência, aporte e resgate com pernas explícitas de ativo ou caixa. Uma linha por apólice controla `OPEN X → CLOSED X → OPEN X+1`; boletas são editáveis diretamente apenas enquanto a data ainda está aberta.
- **Por quê:** registrar os movimentos que futuramente projetarão posições, preservando caixa como `CashAsset` e mantendo compra/venda secundária de cotas fora do Management.
- **Pendente / atenção:** a interface aguarda aprovação do protótipo `docs/ui/transaction-tickets-preview.png`; o processamento de posições e custos permanece fora desta entrega. O responsável pelo ambiente deve gerar e aplicar a migration de `transactions`.
- **Autor:** Felipe (+ IA)

## 2026-12-11 · products · não suspender com algo em aberto no passivo
- **O que mudou:** inativar ou encerrar o produto, e expirar a apólice de produto ativo ou inativo, passam a perguntar ao app de passivo o que está em aberto. Havendo operação aguardando liquidação, cliente com posição ou estoque da Glina, recusa com `409 product_has_open_items` citando tudo de uma vez (tela e API). Passivo sem resposta: `422 open_items_unavailable`.
- **Por quê:** decisão do Walter: não pode suspender, encerrar nem vencer apólice com posição ou operação em aberto ([ADR 0015](adr/0015-suspension-checks-shareholder-open-items.md)).
- **Pendente / atenção:**
  - Novas variáveis no `.env`: `SHAREHOLDER_API_URL` e `SHAREHOLDER_API_KEY` (uma das `MAUD_API_KEYS` do passivo). Sem elas, inativar, encerrar e expirar ficam recusados.
  - Muda o princípio "vendido sozinho" (ver ADR 0015); `shared/errors.py` ganhou `details` (campos extras na resposta de erro); contrato de escrita mudou. Avisar o time.
  - Publicar o passivo (rota `open-items`) antes da gestão.
  - **Tratar no futuro:** vencimento pela data de fim não passa por essa checagem.
- **Autor:** Walter (+ IA)

## 2026-12-10 · products · regulamento e seguradora na lista de produtos
- **O que mudou:** a leitura de produtos ganhou filtro por código exato e passou a incluir todos os termos e limites do regulamento vigente, além dos dados já disponíveis da apólice e seguradora.
- **Por quê:** fornecer ao Gateway uma visão completa do produto usado nas operações da Glina.
- **Pendente / atenção:** contrato e OpenAPI mudaram; avisar o time e publicar junto do Gateway e do passivo.
- **Autor:** Felipe (+ IA)

## 2026-12-09 · config · workers concorrentes no Gunicorn
- **O que mudou:** a API passou a usar workers `gthread`, com quatro threads por worker, timeout de 60 segundos e keep-alive de 5 segundos.
- **Por quê:** impedir que conexões HTTP lentas ou incompletas ocupem todos os workers síncronos e indisponibilizem a aplicação.
- **Pendente / atenção:** após o deploy, confirmar `Using worker: gthread` nos logs e monitorar a origem de conexões incompletas na porta da API.
- **Autor:** Felipe (+ IA)

## 2026-12-09 · products · lista de produtos com os dados do cadastro
- **O que mudou:** `GET /api/v1/products` (e `GET /api/v1/products/{product_id}`) passou a trazer também `description`, `launch_date` e `closing_date`, além do `status` e do que já vinha.
- **Por quê:** pedido do Victor; o Gateway repassa à Glina a lista de produtos com o status e os mesmos campos que ela envia no cadastro. Reaproveita a rota de leitura que já existia, sem rota nova.
- **Pendente / atenção:** campos novos, nada removido: quem já lia continua funcionando. Contrato (`openapi.json`) regenerado.
- **Autor:** Victor (+ IA)

## 2026-12-08 · products · cadastro simples de produto pela API
- **O que mudou:** em `POST /api/v1/products`, `launch_date` passou a ser opcional com padrão na data do envio (relógio do sistema). O corpo mínimo é código, nome e moeda-base; descrição e encerramento são opcionais. A tela não muda.
- **Por quê:** o cliente cadastra o produto pelo porteiro sem conhecer a seguradora; a apólice e o resto da configuração são feitos aqui depois. O acompanhamento é o status do produto (`DRAFT` até ser ativado).
- **Pendente / atenção:** rota correspondente no porteiro (`maud-glina-api`).
- **Autor:** Victor (+ IA)

## 2026-12-08 · accounts, providers, products · prestadores por lugar e aba Prestadores e custos
- **O que mudou:**
  - Cada papel de prestador fica num lugar ([ADR 0014](adr/0014-providers-by-place.md)):
    - seguradora: na apólice;
    - securitizadora, gestora de recursos e estruturadora: vínculos da apólice, um por papel (papéis novos `SECURITIZER` e `STRUCTURER`);
    - estruturadora é a empresa dona da instalação (hoje, a Glina): só um prestador tem o papel, e na apólice só se define o custo dela (nome do papel escolhido pelo Victor, flexível para outra gestora);
    - custodiante e corretora: na conta, que não recebe mais vínculo.
  - Nova aba "Prestadores e custos" no produto: centraliza todos os papéis com Adicionar, Alterar, Remover e o custo de cada um.
  - A aba Contas deixou de ter o bloco de prestadores.
  - Trocar o prestador de um papel (`replace_service_provider`) encerra o atual e vincula o novo numa transação, pela tela ou por `POST /api/v1/service-links/{id}/replace`.
- **Por quê:** pedido do Victor em 08/12. Os prestadores não são todos das contas: cada um tem um lugar, e o modelo de custo depende disso. Protótipo aprovado (`docs/ui/providers-by-place-preview.html`).
- **Pendente / atenção:**
  - Nomes melhorados (pedido do Victor): a gestora da apólice virou **"Gestora de recursos"** (`MANAGER` → `ASSET_MANAGER`; "gestora" no projeto é quem usa o app) e a tabela de vínculos virou `accounts_policyprovider` (model `PolicyProvider`, era `ServiceLink`), sem a coluna da conta. Permissões `add_servicelink`/`change_servicelink` viraram `add_policyprovider`/`change_policyprovider`. A API continua em `/service-links`.
  - **Banco: siga esta ordem** (o Django não reconhece o rename junto com a coluna removida e apagaria a tabela com os vínculos):
    1. rodar `scripts/data/2026-12-08-asset-manager-and-policy-provider.sql` (renomeia tabela, papéis e permissões);
    2. `makemigrations providers accounts`: no accounts deve sair só "Delete model ServiceLink" + "Create model PolicyProvider";
    3. `migrate providers`;
    4. `migrate accounts --fake`.
  - Comportamento existente que mudou:
    - vincular em conta deixou de existir (rota da conta removida; `account_id` saiu do corpo da API);
    - segundo prestador no mesmo papel da apólice passou a ser recusado (`409 service_link_role_taken`);
    - segunda empresa com o papel de estruturadora passou a ser recusada (`409 provider_structurer_taken`).
  - Testes existentes ajustados:
    - `test_fee_only_for_providers_linked_to_the_owner`;
    - `test_broker_fee_does_not_count_for_activation`;
    - os de tela em `test_link_pages.py`;
    - `test_link_needs_the_role_and_is_not_repeated` (o papel recusado agora é um da apólice);
    - removidos `test_custodian_of_the_account_is_not_linked_again` e `test_account_takes_no_link` (não existe mais vínculo em conta).
  - Em aberto (perguntas 10 a 15 da sprint): assessor, obrigatoriedade dos papéis, administradora, formas de custo além de mínimo/fixo/% e saída futura.
- **Autor:** Victor (+ IA)

## 2026-12-07 · shared, products, accounts, onboarding · cadastro pela API
- **O que mudou:** produto, apólice, regulamento, contas, custos e vínculos de prestador podem ser cadastrados pela API, chamando as mesmas slices da tela. `POST /api/v1/product-setups` (módulo novo `onboarding`) cria tudo numa chamada, numa transação só. Cliente da API no banco (`ApiClient`, só o hash da chave) com escopo `read`/`write`; o histórico mostra "API · <cliente>". Toda escrita exige `Idempotency-Key` e aceita `?dry_run=true`. [ADR 0013](adr/0013-write-api-for-registration.md).
- **Por quê:** hoje só a tela cadastrava; integrações internas precisam cadastrar de forma segura, prática e no mesmo padrão.
- **Pendente / atenção:** o humano gera e aplica a migration de `shared` (tabela `shared_apiclient`). Mudou comportamento existente: a rota `POST /example/items` passou a exigir escopo `write`, e erro de formato na API agora é `400 invalid_request` com `fields` (era `422 detail`). Faltam rotas de leitura de empresas e prestadores (os ids vêm da tela). Mexeu em `shared`, `pyproject.toml`, settings, contratos e instruções dos agentes: avisar o time.
- **Autor:** Victor (+ IA)
## 2026-12-07 · products · histórico efetivo de preços da apólice
- **O que mudou:** a API interna passou a listar, por período, a maior versão persistida do preço de cada data, omitindo dias sem preço.
- **Por quê:** permitir que o Gateway entregue à Glina a série histórica madura sem fabricar lacunas com o fallback temporário.
- **Pendente / atenção:** contratos, OpenAPI, acceptance, `config/` e instruções mudaram; avisar o time. A carteira com ativos continua fora desta entrega.
- **Autor:** Felipe (+ IA)

## 2026-12-07 · positions · posição diária individualizada por conta
- **O que mudou:** o novo módulo `positions` introduziu `ClosedPosition`, com ativo, quantidade, preços, imposto e fator por data e conta da apólice.
- **Por quê:** reproduzir o perímetro patrimonial do MCore, preservando estoques separados entre contas e custodiantes antes da consolidação da apólice.
- **Pendente / atenção:** ainda não há processamento, rota nem versionamento. O responsável pelo ambiente precisa gerar e aplicar a migration; nenhum arquivo de migration será versionado. Models, settings, arquitetura e instruções mudaram: avisar o time.
- **Autor:** Felipe (+ IA)

## 2026-12-07 · assets · hierarquia de preços por ativo
- **O que mudou:** sem tipo explícito, a consulta escolhe um único preço por ativo na ordem MKT, MD e CURVE; com tipo, a busca é estrita. Ativo sem preço na data exata é omitido.
- **Por quê:** entregar ao processamento um preço efetivo por ativo sem exigir que o consumidor reproduza a hierarquia.
- **Pendente / atenção:** a regra vale somente para esta rota; o cálculo da apólice ainda será implementado. O contrato da API mudou: avisar o time.
- **Autor:** Felipe (+ IA)

## 2026-12-07 · assets · consulta de preços para a Glina
- **O que mudou:** o management passou a listar preços de ativos por data, com filtros opcionais por UUID, ISIN e tipo, preservando 12 casas decimais. O Gateway repassa esse contrato sem cálculo.
- **Por quê:** iniciar a integração diária de preços pedida pela Glina sem antecipar composição de apólices ou versionamento de preços.
- **Pendente / atenção:** retificações ainda dependem de apagar e recadastrar o preço; a Glina deverá reconsultar a data corrigida. A configuração e o contrato da API mudaram: avisar o time.
- **Autor:** Felipe (+ IA)

## 2026-12-04 · products · preço versionado da apólice
- **O que mudou:** `PolicyPrice` guarda versões provisórias ou definitivas e a API interna consulta a última versão até uma data. Sem preço, responde `10` provisório e explicitamente padrão.
- **Por quê:** substituir o mock do Shareholder por um contrato real antes de implementar o cálculo complexo do preço.
- **Pendente / atenção:** o fallback `10` é temporário; desligar `ENABLE_DEFAULT_POLICY_PRICE` quando o cálculo entrar. O humano deve gerar/aplicar a migration de `products`. Model, API, acceptance, contrato e instruções mudaram: avisar o time.
- **Autor:** Felipe (+ IA)

## 2026-12-01 · products, accounts, web · regras confirmadas pelo responsável do negócio
- **O que mudou:** a apólice só aceita operações com pelo menos uma conta ativa e com custo da seguradora cadastrado (zero vale); os dois viraram bloqueios (`active_account_missing`, `insurer_fee_missing`). Vigência vencida continua bloqueando e o motivo pede para estender a vigência (expirar segue manual). Desvincular prestador pede a data de saída, que fica no histórico. O painel abre para todo usuário logado. [ADR 0012](adr/0012-products-reads-account-readiness.md): o `products` pergunta ao `accounts` (leitor registrado) se a apólice tem conta ativa e custo da seguradora.
- **Por quê:** respostas do responsável pela regra de negócio em 01/12 ao `duvidas-regra-de-negocio.md`. Mantidos como estavam: provisão no último dia do mês curto, ativar conta só com custo do custodiante, lista de pendências, campos que vão para fora, financeiro. Rentabilidade fica para um módulo futuro.
- **Pendente / atenção:** **`ServiceLink` ganhou `exit_date`: quem puxar roda `makemigrations accounts` e `migrate`.** Em aberto (perguntas de volta): encerrar produto só com clientes pagos (a gestão não conhece clientes), setor "seguros" da seguradora (campo de texto livre), qual conta do custodiante paga os custos da apólice, conversão de moeda (qual moeda e cotação) e "todos com o mesmo poder". Mexe nas fachadas de `products` e `accounts`: avisar o time.
- **Autor:** Victor (+ IA)

## 2026-12-01 · web · esqueleto de carregamento em todas as telas
- **O que mudou:** ao clicar num link para outra tela, aplicar um filtro ou enviar um formulário, o conteúdo dá lugar a um esqueleto (título, cartões e linhas com brilho passando) até a próxima tela chegar; só aparece se a espera passar de 120 ms. Na janela de pendências do painel, a carga, a busca e a troca de página mostram esqueleto de linhas no lugar da tabela, e o campo de busca mantém o foco.
- **Por quê:** pedido do Victor em 01/12: usar esqueleto para aguardar e carregar, em todas as telas. No mesmo pedido, o menu lateral ficou mais sofisticado: ícone por grupo, item atual em pílula na cor da gestora, fundo levemente destacado e fixo na tela grande.
- **Pendente / atenção:** `base.html` ganhou a área `.page-content` em volta do conteúdo e o esqueleto ao lado. Link que não troca de tela (abre em outra aba, baixa arquivo) fica de fora; um link novo que baixe arquivo na mesma aba precisa de `data-no-skeleton`.
- **Autor:** Victor (+ IA)
## 2026-12-01 · entities · setor de seguros para pessoas jurídicas
- **O que mudou:** o cadastro de pessoa jurídica passou a oferecer “Seguros” na lista fechada de setores.
- **Por quê:** pedido para permitir a classificação de empresas do setor de seguros.
- **Pendente / atenção:** sem migration; o valor persistido é `insurance`.
- **Autor:** Felipe (+ IA)
## 2026-12-01 · web · painel mais claro, lista numa janela e rentabilidade de exemplo
- **O que mudou:** menos texto no painel; os quatro cartões com as mesmas áreas (topo, número, barra, legenda "● nome número"), alinhadas entre si (subgrid), legendas que quebram linha em vez de cortar; todo gráfico com título dizendo o que é; rentabilidade em barras (retorno de cada mês contra a meta do mês tracejada, 12 meses, dica por mês) com o retorno do mês, a diferença para a meta, o acumulado em 12 meses e quantas apólices estão acima da meta; financeiro com mini tabela de mínimos e fixos por moeda; "Precisam de atenção" com 5 linhas (produto e apólice juntos, 1 para 1) e um botão que abre uma janela só com as apólices com pendência, com busca, páginas (htmx) e atalho para a tela de produtos. Conteúdo centralizado em telas grandes em todas as telas, pelo recuo do `.main` (não pela margem de cada bloco: abas e cartões com margem própria ficavam deslocados na tela do produto). CSS e JS com versão no endereço (o navegador estava usando cópia velha).
- **Por quê:** pedido do Victor em 01/12 (texto demais, gráficos pouco óbvios, legendas cortadas, lista longa, conteúdo descentralizado) e para ver a rentabilidade preenchida.
- **Pendente / atenção:** a rentabilidade usa **dados de exemplo** só em desenvolvimento (`PANEL_DEMO_RETURNS`, que liga com DEBUG; etiqueta "dados de exemplo"); em produção continua "sem fechamento". Sai quando existir fechamento. Rota nova `painel/apolices/`.
- **Autor:** Victor (+ IA)

## 2026-12-01 · web, accounts, products · painel em escala, filtros e API paginada
- **O que mudou:** o painel passou a fazer um número fixo de consultas, seja 1 ou 10 mil apólices (custos, vínculos e prestadores lidos em lote; antes era uma rodada de consultas por apólice e por conta: 43 consultas para 2 apólices). Teste trava isso. Filtros numa linha acima dos cartões (moeda, situação, seguradora, custodiante), na URL. A tabela virou "Precisam de atenção" (as 10 mais urgentes: bloqueadas, com mais pendências, que vencem antes) com link para a lista completa; as metas do regulamento viraram resumo por referência; o custo virou mediana e faixa. Cada cartão usa o gráfico da sua pergunta (barra segmentada, medidor, barras ranqueadas; retorno em esqueleto de linha). `GET /api/v1/products` e `/api/v1/policies` paginados (`limit`/`offset`, padrão 100, máximo 500; resposta `{items, count}`).
- **Por quê:** revisão do painel pensando em muitos registros e em filtragem (Victor, 01/12).
- **Pendente / atenção:** **a resposta das listas da API mudou de lista para `{items, count}`** (contrato atualizado; ninguém consome ainda). Os números do painel ainda são calculados na hora; guardar por data-base num job diário fica para quando existir fechamento. `providers.api.provider_ids_by_entity` e `accounts.api.PanelFilters` são novos: avisar o time.
- **Autor:** Victor (+ IA)

## 2026-12-01 · web, accounts, products · painel operacional inicial
- **O que mudou:** o Painel (`/`) virou o painel operacional: produtos ativos com a divisão por status, apólices ativas (quantas aceitam operações e o próximo vencimento), contas ativas, pendências cadastrais (a mais comum), retorno (meta do regulamento por produto) e financeiro (custo contratado médio, de onde vem o custo por papel do prestador, mínimos e fixos por mês), mais a lista das apólices ativas. Retorno no mês e patrimônio aparecem como "sem fechamento", com o gráfico vazio explicando quando acendem. Sem produto ou sem permissão de ver produtos, continuam os primeiros passos. Protótipo aprovado: `docs/ui/panel-preview.html`.
- **Por quê:** task "Painel operacional inicial" (quantidade, retorno e financeiro das apólices e produtos). Aprovado pelo Victor em 01/12 com o pedido de mais capricho no acabamento.
- **Pendente / atenção:** retorno e patrimônio dependem de posição, conciliação e fechamento oficial (task própria; nada de estimativa, ADR 0008). Custo contratado é a soma das taxas em vigor de todos os prestadores da apólice e das contas ativas; mínimos e fixos somados por moeda. Fachadas novas `accounts.api.operations_panel`, `products.api.product_status_counts`/`product_status_labels` e CSS do painel no `app.css`: avisar o time.
- **Autor:** Victor (+ IA)

## 2026-12-01 · accounts, products · API interna de consulta de apólices
- **O que mudou:** `GET /api/v1/policies` (só as ativas; `status=EXPIRED` para as expiradas) e `GET /api/v1/policies/{id}`, com chave e só leitura. Cada apólice traz produto, moeda, seguradora, status, vigência, versão do regulamento, se aceita operações (com os bloqueios), pendências cadastrais e quantas contas ativas tem. Pendências: vigência acabada sem expirar, contrato não anexado, sem regulamento vigente, sem custo da seguradora, sem conta ativa, conta em rascunho. Fachada nova `products.api.policy_overviews`. Contrato e OpenAPI atualizados.
- **Por quê:** task "API interna de consulta de apólices": listar as ativas, consultar por id, informar produto, moeda, situação e pendências, sem alterar nada; algumas rotas podem ser repassadas pela API externa.
- **Pendente / atenção:** sem migration. A API mora no `accounts` porque é o módulo que vê apólice e contas (o `products` não lê contas). Nada de valor de custo sai na resposta. Quais campos podem ir para fora ainda não foi decidido. `config/api.py` ganhou o router de `accounts`: avisar o time.
- **Autor:** Victor (+ IA)

## 2026-12-01 · products · aceita operações e API de leitura de produtos
- **O que mudou:** regra nova de "aceita operações": só com produto ativo, apólice ativa e vigente no dia e regulamento vigente; senão, a lista dos bloqueios. Primeira API de leitura: `GET /api/v1/products` (busca, status, aceita operações, alterados desde) e `GET /api/v1/products/{id}`, com chave. Na tela, a lista ganhou a coluna e o filtro "Operações" e busca também por número da apólice e seguradora; a visão geral do produto mostra se aceita e por quê. Contrato em `docs/contracts/read-api.md`; OpenAPI regerado.
- **Por quê:** task "Cadastro de Produtos, Policies e Regulamentos": produto e apólice controlam se aceitam operações (quem registra é o outro app; aqui fica o controle) e começar a comunicação entre os dois sistemas nesta semana. Cadastro, regras, telas, permissões, busca e edição de produto, apólice e regulamento já existiam.
- **Pendente / atenção:** sem migration. Chave de quem lê em `MAUD_API_KEYS` em cada ambiente. `accepts_operations` muda com o tempo sem `updated_at` mudar: quem lê relê todo dia. O bloqueio vale para toda operação, resgate inclusive (Victor, 01/12). Em aberto: exigir conta ativa. `config/api.py` ganhou o router de produtos: avisar o time.
- **Autor:** Victor (+ IA)

## 2026-12-01 · web, accounts · sem dicas nas seções; vincular prestador numa janela
- **O que mudou:** saiu o texto de dica ao lado do título de todas as seções (`.sec .hint`), em todas as telas; `docs/ui.md` atualizado. Vincular prestador virou um botão "+ Vincular prestador" que abre uma janela com os prestadores agrupados por papel (sem a seguradora, que vem da apólice) e o atalho para cadastrar um novo; ao vincular, vai direto para o custo dele.
- **Por quê:** pedido do Victor em 01/12: as dicas sujavam a tela e o vincular estava ruim de usar.
- **Pendente / atenção:** regra que estava só na dica (ex.: "Só PDF, até 20 MB", "Campos com * são obrigatórios") agora só aparece na mensagem de erro do campo. Mexe em templates de vários módulos e no `app.css`: avisar o time.
- **Autor:** Victor (+ IA)

## 2026-11-30 · providers, accounts · prestadores vinculados e custo por prestador
- **O que mudou:** papéis novos de prestador: gestora (`MANAGER`) e administradora (`ADMINISTRATOR`). Qualquer prestador pode ser vinculado à apólice ou a uma conta num papel (`ServiceLink`; vincular e desvincular, com histórico) e ter a própria tabela de custo, com versões separadas por prestador. Provisão mensal pede o dia do mês. A conta escolhe a moeda (padrão: a da apólice), travada fora do rascunho. Na aba Contas e no detalhe da conta, um bloco "Prestadores e custos" mostra cada prestador com o custo em vigor, as versões, o link para custo novo, desvincular e o formulário de vincular.
- **Por quê:** task "Cadastro de Contas e Prestadores da Policy" (consumação): ligar todos os prestadores às apólices e contas, cada um com o seu custo (mínimo, %, linear/exponencial, diário ou mensal com dia).
- **Pendente / atenção:** **models mudaram: quem puxar roda `makemigrations providers accounts` e `migrate`** (ADR 0009). Tabela nova `ServiceLink`; `FeeSchedule` ganhou `accrual_day_of_month`, a versão passou a ser única por (dona, prestador, versão) e há check do dia da provisão (custo mensal já gravado sem dia barra a migration). Permissões novas `add_servicelink`/`change_servicelink` para os grupos. Fachada `providers.api` ganhou `ROLES`, `MANAGER`, `ADMINISTRATOR`, `role_label` e `insurer_provider_id`: avisar o time. Ativar conta continua olhando só o custo do custodiante. Cálculo da provisão segue fora.
- **Autor:** Victor (+ IA)

## 2026-11-30 · web · ajuste visual: Inter no texto, seções em painéis
- **O que mudou:** nova seção no fim do `app.css`, valendo para todas as telas. Texto em Inter 16px regular (Jost fica nos títulos), nada abaixo de 13px, título de tela 40px; contraste maior em texto de apoio e filetes; seções em painéis discretos com título em cima; números grandes em cartões; rótulos de grupo sem caixa alta espaçada; abas sublinhadas sem número (etapas do regulamento continuam em pílulas, classe nova `.steps`); conteúdo com no máximo 1200px; tabelas que não quebram palavra e viram blocos no celular. Fonte Inter 5.1.0 (OFL) copiada para `web/static/web/vendor/` com a licença. `docs/ui.md` atualizado.
- **Por quê:** layout percebido como confuso e sobrecarregado, fonte pequena e seções pouco claras. Mock `docs/ui/refresh-preview.html` aprovado pelo Victor em 30/11, com Jost nos títulos e Inter no texto.
- **Pendente / atenção:** muda a regra visual "filetes no lugar de caixas" do `docs/ui.md` e a fonte citada no ADR 0010 (agora Jost + Inter). Mexe em `web/` (CSS e fonte): avisar o time. Telas novas seguem o `docs/ui.md` atualizado.
- **Autor:** Victor (+ IA)

## 2026-11-30 · providers, accounts · telas de prestadores, contas e custos
- **O que mudou:** telas no padrão do protótipo `docs/ui/accounts-preview.html`. Prestadores (lista, novo, editar, arquivar) no grupo Pessoas e entidades. Aba Contas no produto (contas da apólice, custo da seguradora), abrir e editar conta, detalhe da conta (custo em vigor, versões, operação, conciliação, histórico, ativar/inativar/encerrar com confirmação) e versão nova do custo do custodiante ou da seguradora, com o valor anterior ao lado e o exemplo de um dia sobre USD 10 milhões nas duas convenções. Apoio comum novo em `shared/formatting.py`, `shared/screens.py` e nos templates `web/_field.html`, `_choices.html`, `_form_errors.html`. Fachadas novas: `products.api.product_view` e `providers.api.provider_choices`. `MenuItem.covers_prefix` virou `covers` (tupla). No celular (`app.css`), as seções, o resumo lateral e a barra de ações de qualquer tela passam a caber em 375 px; corrige também o detalhe do produto e a Personalização, que passavam da largura.
- **Por quê:** protótipo aprovado pelo Victor em 30/11, com as respostas do `accounts-scenarios.md`.
- **Pendente / atenção:** a aba Contas é uma página do `accounts` com o cabeçalho do produto (o `products` não importa o `accounts`; só aponta para a rota pelo nome). Mexe em `shared/`, `web/` e nas fachadas de `products` e `providers`: avisar o time. Sem migration nova. A lista de prestadores não mostra em quantas contas cada um é usado (o `providers` não lê contas).
- **Autor:** Victor (+ IA)

## 2026-11-30 · providers, accounts · contas e prestadores da apólice (models + slices)
- **O que mudou:** dois módulos novos. `providers`: prestador = empresa jurídica com papéis (seguradora, custodiante, corretora) e BIC/SWIFT, com histórico; a seguradora de apólice entra sozinha com o papel. `accounts`: contas da apólice (N por apólice) com custodiante, corretora principal, moeda da apólice, forma de operação, vigência dentro da apólice, status e dados de conciliação; tabelas de custo versionadas (da apólice = seguradora, da conta = custodiante: mínimo como piso, fixo, variável linear ou exponencial, base 252, provisão diária ou mensal, cobrança mensal proporcional); histórico append-only; job que encerra as contas de apólice expirada. 13 slices, sem telas.
- **Por quê:** task "Cadastro de Contas e Prestadores da Policy". Desenho e respostas no doc "Contas e Prestadores da Apólice: esquema e perguntas" (30/11): sugestões aceitas, base de 252 dias.
- **Pendente / atenção:** **tabelas novas: quem puxar roda `makemigrations providers accounts` e `migrate`** (ADR 0009). Telas: protótipo em `docs/ui/` antes do código. Fachadas novas em `products.api` (`policy_view`, `expired_policy_ids`) e `providers.api`; `register_policy` e `update_policy` passam a registrar a seguradora como prestador; `pyproject.toml`, settings, `jobs/schedule.py` e o `AGENTS.md` raiz mudaram: avisar o time. A apólice ainda aceita qualquer empresa jurídica como seguradora (restringir ao papel exigiria mudar o teste de aceitação de produtos). Fora desta entrega: cálculo da provisão de custo, faixas por patrimônio, custo da corretora, extratos e conciliação.
- **Autor:** Victor (+ IA)

## 2026-11-30 · projeto · toda rota protegida e Swagger com login
- **O que mudou:** [ADR 0011](adr/0011-protected-routes-and-swagger.md): Swagger em `/api/v1/docs` e schema em `/api/v1/openapi.json` só com login de staff do admin; teste de arquitetura confere que toda operação da API exige chave (e volta 401 sem ela) e que toda tela redireciona para o login sem sessão, menos as de `PUBLIC_ROUTES`.
- **Por quê:** regra pedida pelo Walter para todos os apps: Swagger desde já e autenticação protegendo todas as rotas.
- **Pendente / atenção:** para ver o Swagger, entrar antes no `/admin/` com usuário staff.
- **Autor:** Walter (+ IA)

## 2026-11-27 · products · telas de produtos, apólice, regulamento e documentos
- **O que mudou:** telas do módulo `products`, no padrão do protótipo `docs/ui/products-preview.html`. Lista com busca e status; produto novo e edição (código e moeda travados fora do rascunho); detalhe com 5 abas (visão geral, regulamento, apólice, documentos, histórico); confirmação para ativar (diz o que falta), inativar, encerrar, expirar a apólice e arquivar documento; apólice nova e edição; regulamento em rascunho em 3 etapas, com o valor da versão anterior riscado, e a publicação como etapa 4 (vigência, motivo e o que muda). Grupo novo **Produtos** no menu. Nova consulta `open_product_document` (PDF só com login); `list_products` passa a trazer a apólice e `get_product` a lista de versões.
- **Por quê:** protótipo aprovado pelo Victor em 27/11, com as respostas: grupo próprio no menu, permissões padrão do Django (publicar e expirar com `change`), regulamento em 4 etapas, limites de emissor e ativo pelos cadastros existentes, expirado só encerra.
- **Pendente / atenção:** mexe na casca (`web/`): componentes novos no `app.css`, confirmação e linhas de limite no `app.js`, e `MenuItem.covers_prefix` no `navigation.py`. Fachada nova `assets.api.asset_class_choices()`. Avisar o time. Sem migration nova. Envio de PDF ainda sem arrastar-e-soltar com prévia; segue o padrão do branding.
- **Autor:** Victor (+ IA)

## 2026-11-27 · products · cadastro de produtos, regulamentos e apólices (models + slices)
- **O que mudou:** módulo novo `products`. Produto (vitrine, USD por padrão, status rascunho → ativo/inativo → expirado → encerrado), regulamento (apelido: mandato) com versões, nível de risco 1 a 5, retorno-alvo SOFR + spread, prazo médio máximo, classes elegíveis, regras de entrada e saída e limites de exposição; apólice (seguradora = `Entity` jurídica, moeda do produto, vigência, ativa/expirada); documentos em PDF (arquivados, nunca apagados); histórico append-only em `ProductChange` (produto, apólice, documentos) e `MandateChange` (regulamento e limites). 14 slices de comando e consulta, sem telas ainda.
- **Por quê:** task "Cadastro de Produtos, Policies e Regulamentos". Desenho e respostas do Linhares no doc "Produtos, Apólices e Mandatos: esquema das tabelas" (27/11): versão nova do regulamento vale para todos, inclusive quem já comprou; produto expira com a apólice; sem taxas de entrada e saída.
- **Pendente / atenção:** **models novos: quem puxar roda `makemigrations products` e `migrate`** na própria máquina (ADR 0009). Telas: protótipo em `docs/ui/` para aprovar antes do código. API de leitura para o passivo: task separada. A confirmar com o time: produto expirado pode ser renovado? Fachada nova `assets.api.asset_class_codes()` e o `AGENTS.md` raiz mudaram: avisar o time. A `insurer_entity` aponta para `Entity` (não `EntityCompany`), como manda a regra do `entities`; a slice exige pessoa jurídica.
- **Autor:** Victor (+ IA)

## 2026-11-27 · shared · ledger aceita TRUNCATE só no banco de teste
- **O que mudou:** o trigger dos ledgers (`maud_forbid_mutation`) deixa passar o TRUNCATE quando a chave `maud.allow_test_truncate` está ligada, e só o `conftest.py` da raiz a liga, no banco de teste. UPDATE e DELETE continuam recusados em qualquer banco. Teste novo em `shared/tests/test_db.py`.
- **Por quê:** os primeiros ledgers de verdade (`ProductChange`, `MandateChange`) quebraram os testes de transação real (outbox e concorrência): o Django limpa o banco com TRUNCATE entre eles e o trigger recusava.
- **Pendente / atenção:** mexe em `shared/` e no `conftest.py` da raiz: avisar o time. Quem já tem banco local recria a função no próximo `migrate` (post_migrate).
- **Autor:** Victor (+ IA)

## 2026-11-27 · projeto · banco local em 127.0.0.1, não localhost
- **O que mudou:** `POSTGRES_HOST` do `.env.example` (e o padrão do `settings.py`) passou de `localhost` para `127.0.0.1`.
- **Por quê:** o banco só escuta no IPv4 da própria máquina. No Windows com Docker Desktop, `localhost` tenta o IPv6 (`::1`) primeiro e a conexão fica pendurada: os testes travavam já no primeiro teste com banco. Com `127.0.0.1`, os 126 testes rodaram contra Postgres em cerca de 1 minuto (primeira rodada com banco real, pendente desde a entrega das telas).
- **Pendente / atenção:** quem já tem `.env` com `POSTGRES_HOST=localhost` e usa Windows deve trocar para `127.0.0.1`. O CI (Linux) não é afetado.
- **Autor:** Victor (+ IA)

## 2026-11-27 · assets · preços sem cadastro de fontes
- **O que mudou:** removidos o model PriceSource, a FK AssetPrice.source e o cadastro
  de fontes no menu, formulários e admin. Preço passa a ser único por ativo/data/tipo,
  preservando os tipos MKT, MD e CURVE.
- **Por quê:** iniciar a precificação como no MCore, sem distinção por fornecedor.
- **Testes:** cenários de aceitação existentes atualizados com autorização explícita
  do usuário no chat: remoção do cadastro de fontes e criação de preço sem source.
- **Pendente / atenção:** humano deve gerar/aplicar migration para excluir a FK e a
  tabela e substituir a constraint. Banco local conferido antes da alteração: zero
  fontes e zero preços; outros ambientes devem conferir duplicatas antes da migration.
- **Autor:** Felipe Linhares + Codex

## 2026-11-27 · web · menu de negociação
- **O que mudou:** Casas de negociação e Listagens ficam juntas no grupo recolhível
  Negociação, com suas próprias telas e permissões.
- **Por quê:** reunir os cadastros relacionados à negociação no mesmo menu.
- **Pendente / atenção:** sem mudança de model ou migration.
- **Autor:** Felipe Linhares + Codex

## 2026-11-27 · assets · identificadores dentro do ativo
- **O que mudou:** formulário do ativo passa a incluir identificadores opcionais,
  com múltiplos itens, edição e remoção. Item independente sai do menu lateral
  e dos links de vínculos no detalhe; gravação é atômica com o ativo.
- **Por quê:** manter a identificação do ativo no mesmo fluxo de cadastro.
- **Pendente / atenção:** sem mudança de model ou migration; permissões específicas
  e unicidade de códigos/principais continuam validadas no servidor.
- **Autor:** Felipe Linhares + Codex

## 2026-11-27 · web · grupos do menu recolhíveis
- **O que mudou:** grupos do menu abrem e fecham independentemente, com indicador,
  suporte nativo a teclado e preferência salva no navegador por usuário.
  O grupo da tela atual abre automaticamente ao navegar.
- **Por quê:** reduzir a altura do menu e facilitar a navegação entre cadastros.
- **Pendente / atenção:** nenhuma alteração de permissão, model ou migration.
- **Autor:** Felipe Linhares + Codex

## 2026-11-27 · entities · cadastro conjunto com vínculos opcionais
- **O que mudou:** casas decimais sai do formulário de moeda (default 2); setor de PJ
  vira lista fechada dos 12 setores acordados. Pessoa física/jurídica permite adicionar,
  editar e remover endereços e contatos na mesma tela, com gravação atômica.
- **Por quê:** simplificar o cadastro sem obrigar o preenchimento de endereço/contato.
  Item vazio é ignorado; item iniciado deve ter os campos necessários válidos.
- **Pendente / atenção:** sem alteração de models/migrations. Permissões dos vínculos
  continuam sendo conferidas; exclusão inline exige permissão de exclusão do item.
- **Autor:** Felipe Linhares + Codex

## 2026-11-27 · entities, assets · telas de cadastro e listas independentes
- **O que mudou:** listagem, criação e edição para moedas, países, pessoas, endereços,
  contatos, ativos das cinco famílias, casas, fontes, identificadores, listagens,
  classificações, preços e eventos. Salvar/cancelar retorna à lista do próprio cadastro.
- **Por quê:** disponibilizar os models já acordados pela operação, com navegação
  inspirada no MCore e padrão visual white label do Glina; protótipo aprovado no chat.
- **Pendente / atenção:** sem alteração de models nem migrations. Banco local precisa
  estar preparado pelo humano conforme ADR 0009. Revisar a nova fachada de consultas
  de entities e as permissões por cadastro com o time. Cadastros não publicam fatos externos.
- **Autor:** Felipe Linhares + Codex

## 2026-11-27 · projeto, web, branding · portas no .env, logotipo maior, nome opcional
- **O que mudou:** o `docker-compose.yml` não tem mais porta escrita: Postgres e API escutam nas portas do `.env` (`POSTGRES_PORT`, `API_PORT`), iguais dentro e fora do container; usuário, senha e banco também vêm do `.env`. API passou para a porta 8080. O banco só aceita conexão da própria máquina. Na tela: logotipo na proporção da imagem (56px de altura), destaque do título sem invadir a linha de cima, nome da gestora opcional (só o logotipo, ou o nome padrão se também não houver logotipo).
- **Por quê:** vai rodar na máquina que já tem mcore (5433) e fidccopobras (5431); ajustes pedidos pelo Walter ao ver as telas rodando.
- **Pendente / atenção:** `.env` de quem já tinha precisa de `API_PORT=8080`. No servidor, colocar o nome ou IP de acesso em `DJANGO_ALLOWED_HOSTS` e, se o acesso for por https via proxy, o endereço em `DJANGO_CSRF_TRUSTED_ORIGINS` (variável nova).
- **Autor:** Walter (+ IA)

## 2026-11-26 · web, branding · casca das telas e Personalização
- **O que mudou:** criada a casca das telas (`src/maud/web/`): layout do protótipo aprovado, menu por permissão, entrar e sair, painel com os primeiros passos, tema claro e escuro por pessoa. Criado o módulo `branding` com a tela de Personalização (nome, cor, logotipo, ícone da aba), que muda todas as telas, inclusive a de entrar. Arquivos enviados vão para o storage padrão (pasta `media/`, volume no Docker). htmx, fonte Jost e ícones servidos pelo próprio app. Pacote novo: `pillow`.
- **Por quê:** ADR 0010: app white label, toda a operação por tela.
- **Pendente / atenção:** **gerar e aplicar a migration do `branding`** (`makemigrations branding` + `migrate`) antes de abrir as telas. Testes com banco não rodaram na máquina de quem entregou (sem Postgres); conferir no CI. Limites escolhidos sem combinar: imagem até 2 MB, contraste mínimo 4,5:1 (padrão WCAG AA). Painel ainda sem números: entram com apólices.
- **Autor:** Walter (+ IA)

## 2026-11-26 · projeto · telas white label: decisão, padrão visual e protótipo
- **O que mudou:** decidido que o app é white label, uma instalação por gestora, com toda a operação por tela em Django + htmx ([ADR 0010](adr/0010-web-screens-white-label.md)). Padrão visual em `docs/ui.md`; protótipos do cadastro de ativo (`docs/ui/asset-form.html`, aprovado) e do painel (`docs/ui/dashboard.html`).
- **Por quê:** pedido do Walter: gestoras vão operar as apólices pelo app, com o logotipo e as cores delas, e todo cadastro tem de ser feito pela tela.
- **Pendente / atenção:** a casca (`src/maud/web/`), o módulo `branding` e o storage (`media/`) ainda não existem. As telas de cadastro dependem das slices de `entities` e `assets`. Escolha da biblioteca de gráficos fica para a primeira tela com gráfico.
- **Autor:** Walter (+ IA)

## 2026-11-26 · projeto · whitenoise serve os arquivos estáticos
- **O que mudou:** o `whitenoise` (middleware logo depois do `SecurityMiddleware`) serve o `staticfiles/` que o `collectstatic` gera no build, comprimido. O admin abre com CSS em produção, sem nginx.
- **Por quê:** o gunicorn não serve arquivo estático.
- **Pendente / atenção:** armazenamento `CompressedStaticFilesStorage`, sem manifesto (o com manifesto quebra página que usa `{% static %}` quando o `collectstatic` não rodou, como nos testes).
- **Autor:** Walter (+ IA)

## 2026-11-26 · projeto · build leva as migrations e roda migrate e collectstatic
- **O que mudou:** a imagem leva as migrations da pasta do projeto (fora do git) e o build falha se algum model mudou sem migration gerada. O `collectstatic` roda no build. Novo serviço `migrate` no `docker-compose.yml`, que aplica as migrations antes da API e do Worker. Novo `.dockerignore`: `.env`, `.git` e `.venv` não entram mais na imagem.
- **Por quê:** cada ambiente tem o próprio banco e as próprias migrations; a imagem precisa levar exatamente as da pasta de quem faz o build, para o histórico do banco não se perder quando um model muda.
- **Pendente / atenção:** no servidor, o build é sempre na mesma pasta (clone novo não tem as migrations já aplicadas no banco de lá). O admin em produção precisa de quem sirva o `staticfiles/` (gunicorn não serve). Build não testado na máquina de quem entregou (sem Docker).
- **Autor:** Walter (+ IA)

## 2026-11-26 · projeto · migrations fora do git
- **O que mudou:** migration não vai mais para o git. O `.gitignore` ignora os arquivos de `migrations/` (menos o `__init__.py`); o hook `pre-commit`, o `scripts/check.py` e o CI recusam migration; as que estavam no repositório saíram do git. Os testes montam as tabelas direto dos models. A proteção dos ledgers saiu da migration 0002 e passou para o `post_migrate`, com `@append_only` no model. O hook `pre-push` ganhou permissão de execução (sem ela o git o ignorava).
- **Por quê:** combinado do time: migration nunca sobe, e o agente nunca roda `makemigrations` nem `migrate` ([ADR 0009](adr/0009-migrations-out-of-git.md)).
- **Pendente / atenção:** no próximo `git pull`, as migrations que estavam no git somem da sua pasta; o banco local não muda. Para os hooks rodarem: `git config core.hooksPath .githooks`, uma vez por clone. `pytest` não rodou na máquina de quem entregou (sem Postgres); conferir no CI.
- **Autor:** Walter (+ IA)

## 2026-11-26 · assets · ativo genérico sem código de origem
- **O que mudou:** removido `original_code` do ativo genérico.
- **Por quê:** sem uma origem associada, o código externo ficaria ambíguo entre fornecedores.
- **Pendente / atenção:** `raw_data` permanece para preservar o conteúdo recebido durante a normalização.
- **Autor:** Felipe Linhares (+ IA)

## 2026-11-26 · assets · cadastro de fundos simplificado
- **O que mudou:** removidos início, término, frequência de negociação e lockup do cadastro de fundo; o vínculo com o fundo pai foi preservado.
- **Por quê:** manter no cadastro mestre somente dados próprios do veículo e deixar regras operacionais para aplicação e resgate.
- **Pendente / atenção:** `parent_fund` continua sendo a ligação entre share classes do mesmo fundo.
- **Autor:** Felipe Linhares (+ IA)

## 2026-11-26 · assets · cadastro de equity simplificado
- **O que mudou:** removidos indústria, direito a voto, frequência de dividendos, ativo subjacente, depositary ratio e ações em circulação.
- **Por quê:** manter no MVP somente tipo e setor como detalhes próprios de equity.
- **Pendente / atenção:** relações de recibos depositários e demais dados podem voltar quando houver um caso de uso concreto.
- **Autor:** Felipe Linhares (+ IA)

## 2026-11-26 · assets · cadastro de dívida simplificado
- **O que mudou:** removidos valor de face original, frequência de cupom, spread, indicador de default e valores de emissão e resgate do cadastro de dívida.
- **Por quê:** manter no MVP somente os dados necessários ao uso atual dos instrumentos.
- **Pendente / atenção:** cálculos futuros usarão o padrão fixo de accrual em 252 dias úteis, sem configuração por instrumento.
- **Autor:** Felipe Linhares (+ IA)

## 2026-11-26 · assets · tipos de preço do MVP
- **O que mudou:** preços passaram a aceitar somente `MKT`, `MD` e `CURVE`; o horário intradiário `as_of` foi removido.
- **Por quê:** representar preço de mercado, última cotação disponível sem média ANBIMA e preço de curva para dívida sem marcação.
- **Pendente / atenção:** a escolha automática do tipo de preço será implementada nas futuras slices de precificação.
- **Autor:** Felipe Linhares (+ IA)

## 2026-11-26 · assets · eventos de mercado alinhados à Data COM
- **O que mudou:** eventos passaram a registrar Data COM, liquidação, taxa, valor pago, Preço COM (`cum_price`), fator e estado padronizado.
- **Por quê:** refletir a semântica operacional já utilizada no processamento e evitar o nome incorreto “Preço Ex”.
- **Pendente / atenção:** cálculo de fator, provisionamento e liquidação entrarão em slices próprias.
- **Autor:** Felipe Linhares (+ IA)

## 2026-11-26 · assets · modelo cadastral de ativos offshore
- **O que mudou:** criado o módulo `assets` com identidade, listagens, identificadores, detalhes por família, classificação, preços e eventos.
- **Por quê:** estabelecer o cadastro mestre de ativos que será usado posteriormente por operações, posições e custódia.
- **Pendente / atenção:** slices, endpoints, telas e migrations definitivas serão criados depois; regras que cruzam tabelas serão aplicadas nelas.
- **Autor:** Felipe Linhares (+ IA)

## 2026-11-26 · entities · modelo cadastral de pessoas e empresas
- **O que mudou:** criado o módulo `entities` com moedas, países, identidade central, detalhes de pessoa física e jurídica, endereços e contatos.
- **Por quê:** estabelecer o cadastro mestre referenciado pelo módulo de ativos do app de gestão.
- **Pendente / atenção:** slices, endpoints, telas e migrations definitivas serão criados depois.
- **Autor:** Felipe Linhares (+ IA)

## 2026-11-26 · projeto · app de gestão da arquitetura Glina
- **O que mudou:** repositório criado a partir do `maud-boilerplate` como o "App de gestão" do desenho da arquitetura Glina. Nome, banco (`maud_glina_management`) e portas próprias (API 8002, Postgres 5435); `docs/context.md`, glossário e README escritos a partir do desenho. Nenhum módulo de negócio ainda.
- **Por quê:** a arquitetura fechada com o time tem três repositórios (porteiro, app de passivo, app de gestão). A gestão é separada do passivo desde o começo porque pode ser vendida sozinha ([ADR 0008](adr/0008-management-app.md)).
- **Pendente / atenção:** escolher os nomes em inglês dos termos do glossário; criar o primeiro módulo (skill `new-module`) e depois remover o `example`.
- **Autor:** Walter (+ IA)

## 2026-11-25 · projeto · nomes em inglês e integration sem banco
- **O que mudou:** todo nome passou a ser em inglês: nomes de teste, arquivos de `docs/` (`journal.md`, `architecture.md`, `glossary.md`, `contracts/`, ADRs) e skills (`new-feature`, `new-migration`, `new-module`). Comentários, docs e mensagens continuam em português. A `integration` deixou de ser app Django (sem migrations, models, domain e api vazios).
- **Por quê:** misturar idiomas nos nomes confunde busca, revisão e agentes de IA ([ADR 0003](adr/0003-language.md)). A `integration` só fala com parceiros, não guarda dados.
- **Pendente / atenção:** o `check.py` agora recusa nome com acento (ruff `PLC2401`) e nome com palavras comuns em português (`tests/architecture/test_english_names.py`). Palavra fora da lista passa: revise nomes novos.
- **Autor:** boilerplate (+ IA)

## 2026-11-24 · projeto · criado a partir do maud-boilerplate
- **O que mudou:** estrutura base (monolito modular, `shared/`, `integration/`, `jobs/`, módulo de demonstração `example`), checagens, instruções e skills dos agentes de IA.
- **Por quê:** começar no padrão da Maud, sem reinventar a arquitetura.
- **Pendente / atenção:** seguir o "Primeiros passos" do `README.md` (nome do projeto, `docs/context.md`, glossário, primeiro módulo real e remoção do `example`).
- **Autor:** boilerplate
