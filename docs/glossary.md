# Glossário

Fonte única dos termos. **Todo nome no código é em inglês** (arquivos, classes, funções, variáveis, testes, campos, eventos); **comentários, docs e mensagens podem ser em português** ([ADR 0003](adr/0003-language.md)). A coluna "Código" é o nome que se usa no código. Termo novo entra aqui antes de entrar no código.

## Termos do negócio

Os termos já implementados têm nome em inglês definido. Os demais permanecem a definir com o time antes de entrarem no código.

| Português (negócio) | Código | Definição |
|---|---|---|
| App de gestão | este app (`maud-glina-management`) | Sabe o que existe e quanto vale. Não conhece cliente. |
| Gestora | _a definir_ | Quem usa e opera uma instalação do app (white label). Uma instalação por gestora. |
| Identidade da gestora | `branding` (módulo) | Nome, logotipo, ícone da aba e cor principal que a gestora escolhe. |
| Anexo | _a definir_ | Arquivo enviado pela tela (imagem, PDF). Fica no storage padrão do Django. |
| Apólice | `Policy` | Seguro feito com a seguradora para um produto (1:1 por enquanto). Tem vigência, status (`ACTIVE`, `EXPIRED`) e, mais adiante, fechamento por data e versão e um total conferido. |
| Seguradora | `insurer_entity` | Papel de uma `Entity` jurídica (`entity_kind = COMPANY`) na apólice. Aponta para `Entity`, nunca para `EntityCompany`. |
| Vigência | `effective_from` / `effective_until` | Período em que a apólice (ou a versão do regulamento) vale. O fim é opcional e inclusivo. |
| Itens em aberto | `open_items` (`pending_operations`, `customer_positions`, `glina_inventory`) | O que o passivo ainda tem num produto: operações aguardando liquidação, clientes com posição e estoque da Glina. Com qualquer um, não se inativa, encerra nem expira (ADR 0015). |
| Produto | `Product` | O que a Glina mostra na vitrine. Tem código, moeda-base (USD por padrão) e status. |
| Status do produto | `DRAFT` · `ACTIVE` · `INACTIVE` · `EXPIRED` · `CLOSED` | Rascunho, ativo, inativo (não recebe entradas), expirado (junto com a apólice) e encerrado (final). |
| Regulamento (apelido: mandato) | `Mandate` | Regras do produto, como um IPS: nível de risco, retorno-alvo, liquidez, prazo médio máximo, classes elegíveis, entrada e saída. Tem versões; versão publicada nunca muda e vale para todos, inclusive quem já comprou. |
| Versão do regulamento | `Mandate.version` | 1, 2, 3… por produto. Um rascunho por vez; publicar dá número e data de vigência. |
| Nível de risco | `risk_level` | Escala de 1 (menor risco) a 5. |
| Retorno-alvo | `target_return_benchmark` + `target_return_spread_pct` | Benchmark (hoje só SOFR) mais um spread em % ao ano. |
| Prazo médio máximo | `max_average_term_years` | Teto, em anos, do prazo médio da carteira da apólice. O prazo médio em si é calculado da carteira. |
| Limite de exposição | `ExposureLimit` | Mínimo e máximo em % do PL por classe de ativo, emissor, ativo único, país ou moeda. Pertence a uma versão do regulamento. |
| Documento do produto | `ProductDocument` | PDF ligado ao produto (e, se for o caso, à apólice): regulamento, lâmina, contrato. Arquivado, nunca apagado. |
| Histórico do produto | `ProductChange` | Linha append-only por alteração em produto, apólice ou documento: quem, quando, antes e depois, motivo. |
| Histórico do regulamento | `MandateChange` | Linha append-only por alteração no regulamento ou nos seus limites, do rascunho à publicação. |
| Prestador | `ServiceProvider` | Empresa (`Entity` jurídica) com os papéis que exerce para a gestora. Uma empresa, um prestador; arquivado, nunca apagado. |
| Papel do prestador | `INSURER` · `SECURITIZER` · `ASSET_MANAGER` · `STRUCTURER` · `CUSTODIAN` · `BROKER` · `ADMINISTRATOR` | Seguradora, securitizadora, gestora de recursos, estruturadora, custodiante, corretora e administradora. A seguradora de apólice ganha o papel automaticamente. Cada papel fica num lugar (ADR 0014). |
| Gestora de recursos | `ASSET_MANAGER` | Prestador que faz a gestão dos recursos da apólice. Não confundir com "gestora", quem usa o app. Até 08/12 o código era `MANAGER`. |
| Prestador vinculado (vínculo) | `PolicyProvider` (tabela `accounts_policyprovider`) | Prestador ligado à apólice num papel (securitizadora, gestora de recursos, estruturadora; um por papel). Na API: `/service-links`. Pode ter tabela de custo própria. Desvincular encerra o vínculo; o histórico fica. Conta não recebe vínculo. |
| Securitizadora | `SECURITIZER` | Prestador que securitiza a apólice. Vínculo da apólice. |
| Estruturadora | `STRUCTURER` | A empresa dona da instalação (hoje, a Glina). Só um prestador tem o papel; na apólice, só se define o custo dela. Vínculo da apólice. |
| Prestadores e custos | aba `providers` | Aba do produto com todos os papéis e o custo de cada um. Por baixo, cada papel grava no seu lugar. |
| Trocar prestador | `replace_service_provider` | Botão Alterar: encerra o vínculo atual com a data de saída e vincula o novo no mesmo papel. |
| Aceita operações | `accepts_operations` | Produto pode receber operação (qualquer uma, resgate inclusive) no dia: produto ativo, apólice ativa e vigente, regulamento vigente, pelo menos uma conta ativa e custo da seguradora (zero vale). Senão, os bloqueios dizem o porquê. Inativo é pausa; expirado e encerrado não voltam. |
| Pendência cadastral | `pendencies` | O que falta cadastrar ou corrigir numa apólice (contrato, regulamento vigente, custo da seguradora, conta ativa...). Não bloqueia operação; apólice expirada não tem. |
| BIC/SWIFT | `swift_bic` | Código do banco usado na conciliação (8 ou 11 caracteres). |
| Conta da apólice | `PolicyAccount` | Conta no custodiante onde ficam os ativos da apólice. Uma apólice tem várias. Não é a "conta corrente". |
| Número da conta | `external_id` | Identificador da conta no custodiante; único por custodiante. |
| Custodiante | `custodian` | Prestador que mantém a custódia da conta (papel `CUSTODIAN`). Um por conta. |
| Corretora principal | `broker` | Prestador que executa as operações da conta (papel `BROKER`), quando não é o custodiante. |
| Forma de operação | `executed_by` + `order_channel` | Quem executa (custodiante ou corretora) e por onde vão as ordens (SWIFT, portal, e-mail, API). |
| Dados de conciliação | `cash_account_id`, `statement_source`, `statement_frequency`, `asset_identifier` | Conta de caixa, origem e frequência do extrato e como o extrato identifica os ativos. |
| Status da conta | `DRAFT` · `ACTIVE` · `INACTIVE` · `CLOSED` | Rascunho, ativa, inativa e encerrada (final). Encerrada também quando a apólice expira. |
| Tabela de custo | `FeeSchedule` | Como o prestador cobra, em versões com vigência; nunca muda depois de gravada. Uma sequência por prestador: na apólice, a seguradora e os vinculados; na conta, custodiante, corretora e os vinculados. O processamento apropria diariamente e consolida mensalmente. |
| Apropriação diária de custo | `DailyCostAccrual` | Despesa de um prestador reconhecida num dia útil sobre o fechamento de D−1. Reduz o PL e a cota sem movimentar caixa. |
| Obrigação de custo | `CostPayable` | Soma mensal das apropriações de um prestador. Substitui o acumulado diário sem gerar nova despesa e permanece no passivo até o pagamento. |
| Conta pagadora de custos | `CostPaymentAccount` | Conta ativa escolhida por apólice e moeda para liquidar as obrigações mensais de custos. |
| Pagamento de custo | `COST_PAYMENT` | Boleta interna que quita integralmente uma `CostPayable`: reduz caixa e passivo pelo mesmo valor, sem nova despesa. |
| Custo mínimo | `minimum_amount` | Piso do custo variável: cobra o maior entre o mínimo e o variável. |
| Custo variável | `variable_rate_pct` + `rate_convention` | % ao ano sobre a base de cálculo; linear (juro simples) ou exponencial (composto). |
| Base de dias | `day_count_basis` | 252 (padrão), 360 ou 365. |
| Apropriação do custo | `DailyCostAccrual` | Sempre diária em dia útil, sobre D−1. A obrigação é consolidada mensalmente e pode ser proporcional nos meses de abertura e encerramento. |
| Histórico da conta | `AccountChange` | Linha append-only por alteração em conta ou tabela de custo; autor vazio = sistema. |
| Conta corrente | _a definir_ | _a definir com o time_ |
| Ativo | `Asset` | Identidade central de qualquer ativo offshore. |
| Boleta | `TransactionTicket` | Movimento da apólice: compra, venda, transferência, aporte ou resgate, com datas e pernas de ativo ou caixa. Editável enquanto o dia estiver aberto. |
| Perna da boleta | `TransactionLeg` | Efeito assinado da boleta sobre um ativo numa conta; moeda é um `CashAsset`. |
| Data de cotização | `quotation_date` | Data em que uma aplicação ou resgate de fundo aberto recebe preço e quantidade definitivos. |
| Origem da quantidade | `quantity_origin` | `INFORMED` quando veio na boleta; `CALCULATED` quando o processamento pode preencher e substituir no reprocessamento. |
| Posição disponível | `AvailablePosition` | Soma dos lotes de um ativo numa conta no último fechamento corrente, exibida como referência antes de uma venda. |
| Estado do processamento | `PolicyProcessingState` | Uma linha por apólice com a data corrente e estado `OPEN` ou `CLOSED`; avança sem pular datas. |
| Aporte | `CONTRIBUTION` | Boleta que aumenta o caixa da apólice e a quantidade de cotas emitidas. |
| Resgate | `REDEMPTION` | Boleta que reduz o caixa da apólice e a quantidade de cotas emitidas. |
| Posição fechada | `ClosedPosition` | Estoque diário de um lote de ativo ou caixa numa `PolicyAccount`; a apólice e o custodiante são obtidos pela conta. |
| Preço | _a definir_ | Ingerido pelo Worker. |
| PL | `net_asset_value` | Patrimônio líquido calculado no fechamento diário da apólice. |
| Custódia | _a definir_ | De onde vêm extratos, posições e preços, e contra quem a posição é conferida. |
| Extrato da apólice | `PolicyStatement` | Visão calculada dos efeitos econômicos já processados, reconhecidos na operação, cotização ou liquidação conforme a boleta. Não é o extrato externo do custodiante. |
| Fechamento diário | `DailyClosing` | Resultado corrente da apólice numa data, com PL, quantidade de cotas, cota, posições e obrigações; não mantém versões paralelas. |
| Execução de processamento | `ProcessingRun` | Pedido normal ou histórico sobre um intervalo; registra avanço, motivo e falha, mas não cria versões paralelas do fechamento. |
| Preliminar / oficial / retificado | _a definir_ | Status do fechamento. Preliminar tem pendências nomeadas; retificado é versão nova, com motivo e delta. |
| Pendência | _a definir_ | Informação que falta num fechamento preliminar. Tem nome. |
| Total conferido | _a definir_ | Total da apólice que bateu com a custódia. Só o que bateu conta. |
| Moeda | `Currency` | Moeda disponível para países e futuros ativos, identificada pelo código ISO 4217. |
| País | `Country` | País identificado pelo código ISO 3166-1 alpha-2 e sua moeda principal. |
| Entidade | `Entity` | Identidade central de uma pessoa física ou jurídica, referenciada pelos demais módulos. |
| Pessoa física | `EntityPerson` | Detalhes exclusivos de uma entidade cuja natureza é `PERSON`. |
| Pessoa jurídica | `EntityCompany` | Detalhes exclusivos de uma entidade cuja natureza é `COMPANY`. |
| Endereço da entidade | `EntityAddress` | Endereço internacional associado a uma entidade. |
| Contato da entidade | `EntityContact` | E-mail ou telefone associado a uma entidade. |
| Ativo | `Asset` | Identidade central de qualquer ativo offshore. |
| Casa de negociação | `TradingVenue` | Mercado ou bolsa em que um ativo pode possuir uma listagem. |
| Listagem do ativo | `AssetListing` | Ticker de um ativo em uma casa de negociação específica. |
| Identificador do ativo | `AssetIdentifier` | Código externo ou interno, como ISIN, CUSIP, SEDOL ou FIGI. |
| Caixa | `CashAsset` | Moeda representada como ativo único e compartilhado. |
| Renda variável | `Equity` | Ação, recibo ou unidade negociável vinculada a um ativo. |
| Instrumento de dívida | `DebtInstrument` | Bond, note ou outro instrumento que representa uma dívida. |
| Fundo | `Fund` | Classe de cotas negociável cadastrada como ativo independente. |
| Fundo aberto | `Fund.open_ended` | Fundo cuja aplicação ou resgate pode separar pedido, cotização e liquidação. |
| Ativo genérico | `GenericAsset` | Ativo temporário ainda não normalizado para uma família definitiva. |
| Classificação do ativo | `AssetClassification` | Classe estratégica, subclasse, risco e liquidez de um ativo. |
| Preço do ativo | `AssetPrice` | Preço de um ativo em uma data e tipo (MKT, MD ou CURVE), sem cadastro de fontes. |
| Preço de mercado | `AssetPrice.Type.MKT` | Preço de mercado de referência disponível para o ativo. |
| Última cotação disponível | `AssetPrice.Type.MD` | Última cotação do dia para ativo negociado sem preço médio ANBIMA. |
| Preço de curva | `AssetPrice.Type.CURVE` | Preço de dívida sem marcação a mercado. |
| Taxa de câmbio | `ExchangeRateView` | Preço do ativo de caixa da moeda de origem cotado na moeda de destino; pode ser usado diretamente, invertido ou cruzado exclusivamente via BRL (ADR 0020). |
| Evento do ativo | `AssetEvent` | Evento econômico ou societário associado a um ativo. Possui identidade econômica estável e revisões. |
| Identidade econômica do evento | `economic_id` | Identificador estável que une correções e cancelamentos do mesmo evento. |
| Data COM | `event_date` | Último dia cuja posição efetiva participa do direito econômico do evento. |
| Data de reconhecimento do evento | `recognition_date` | Data R em que o direito confirmado entra no patrimônio; na ausência, próximo útil após a Data COM. |
| Liquidação prevista do evento | `expected_settlement_date` | Data esperada do crédito, sem confirmar caixa. |
| Liquidação efetiva do evento | `effective_settlement_date` | Data confirmada em que o recebível é baixado e o ativo moeda é creditado. |
| Direito de evento em aberto | `ClosedAssetEventRight` | Recebível bruto derivado da posição na Data COM, por apólice, conta e evento. |
| Efeito de evento | `AssetEventEffect` | Memória derivada e única das etapas de reconhecimento e liquidação de um evento. |
| Preço COM | `cum_price` | Preço do ativo antes do evento, usado no cálculo do fator. |
| Item | `Item` | Registro do módulo de demonstração `example`. Apague quando o módulo sair. |
| Criação completa | `onboarding` / `product-setups` | Produto, apólice, custos, regulamento e contas cadastrados numa chamada da API, numa transação só (ADR 0013). |

## Termos da arquitetura (vêm do boilerplate)

| Português | Código | Definição |
|---|---|---|
| Módulo | `src/maud/modules/<módulo>/` | Contexto de negócio. Só importa módulos abaixo dele, e só pelo `api.py`. |
| Fachada | `api.py` | Única parte de um módulo que outros módulos podem importar. Mudar é mudar contrato. |
| Slice / caso de uso | `features/<verbo_substantivo>/` | Um comando ou uma consulta, com handler, schemas, endpoint e teste juntos. |
| Comando / consulta | `<Acao>Command` / `<Acao>Query` | Entrada de uma slice que muda dados / que só lê. |
| Domínio | `domain/` | Regras puras do módulo: sem Django, sem banco, sem relógio. |
| Data-base | `base_date` | Dia a que um número se refere (não confundir com quando foi calculado). |
| Dinheiro | `Money` | Valor + moeda, em Decimal. Moedas diferentes não operam; arredondar é explícito. |
| Cota | `Shares` | Quantidade de cotas, em Decimal com até 8 casas. Excesso de casas é recusado. |
| Outbox | `OutboxEvent` | Fila de eventos para fora, gravada na mesma transação do fato; o Worker entrega. |
| Chave de idempotência | `Idempotency-Key` | Identificador do pedido; repetir não duplica o efeito. |
| Cliente da API | `ApiClient` | Sistema que chama a API, com chave própria (só o hash é guardado), escopos e um usuário de serviço que assina o histórico (ADR 0013). |
| Escopo | `read` / `write` | O que a chave pode fazer: ler, ou ler e cadastrar. Sem o escopo: 403 `forbidden`. |
| Ensaio | `dry_run` | Comando que confere e executa tudo e desfaz no fim: mostra o resultado sem gravar. |
| Ledger | `append_only(...)` | Tabela de lançamentos só com INSERT. Correção é estorno, nunca UPDATE/DELETE. |
| Estorno | `reversal` | Lançamento que anula outro, referenciando-o. O original nunca é apagado. |
