# assets: cadastro mestre de ativos offshore

Responsável por: identidade, identificadores, listagens, detalhes por família, classificação,
preços e eventos de ativos offshore.
Não faz: clientes, contas de custódia, posições, operações, processamento de carteiras ou
cadastro mestre de pessoas e empresas.

Depende de: `entities` para moedas, países e entidades que exercem papéis no contexto do ativo.

## Invariantes
- Todo ativo possui moeda, tipo de mercado e exatamente um detalhe compatível com sua família.
- Papéis como emissor, gestor e custodiante apontam para `Entity`; a slice valida a natureza.
- Um ticker pertence a uma `AssetListing` e é único dentro da casa de negociação.
- Cada moeda possui exatamente um `CashAsset` após a sincronização; seu ativo usa a mesma
  moeda e acompanha nome e situação do cadastro da moeda.
- Identificadores externos são únicos pela combinação de tipo e valor.
- Instrumento não perpétuo possui vencimento posterior à emissão; lote mínimo, quando informado, é positivo.
- Cálculos de accrual usam o padrão fixo de 252 dias úteis; não há convenção configurável por ativo.
- Cada classe de cotas de fundo é um ativo independente e pode apontar para seu fundo pai.
- Preço é único por ativo, data e tipo (MKT, MD ou CURVE); não há cadastro de fontes.
- Evento conserva uma identidade econômica (`economic_id`) e revisões numeradas. `event_date` é
  a Data COM; reconhecimento, liquidação prevista e liquidação efetiva são datas distintas.
- Renda simples em dinheiro usa `gross_amount_per_unit`; `percentage_rate`, `amount_paid`,
  `cum_price` e `settlement_date` são preservados, mas não são reinterpretados silenciosamente.
- Escrita será feita pelas slices; o admin é somente leitura.

## Fachada (api.py)
- `asset_id_by_identifier(tipo, valor)`: o ativo dono do identificador.
- `ensure_asset(AssetData, actor)` e `ensure_prices(PriceData...)`: criam pela slice da tela o
  ativo genérico e os preços que faltam (chave: identificador; preço: ativo, data e tipo) e só
  comparam o que já existe; usadas pelo cadastro básico do ambiente. `PriceImportError` é o erro
  da importação de preços.
- `record_market_prices(MarketPrice...)`: grava preços de fontes automáticas por ID do ativo
  (câmbio no ativo de caixa, índices); cria o que falta e só compara o que existe (ADR 0021).
- `ensure_event(EventData, actor)`: cria pela slice da tela o evento liquidado que falta (chave:
  ativo, tipo e Data COM) e só compara a revisão vigente; cadastro básico do ambiente.
- `asset_views`: dados simples dos ativos pedidos, incluindo se o ativo é um fundo aberto, para
  validações de boletas sem expor o ORM.
- `search_asset_options`: busca operacional por nome, código, ticker ou identificador, com família,
  moeda e vencimento para autocompletes.
- `latest_exchange_rates`: última cotação direta, inversa ou cruzada exclusivamente via BRL entre
  pares de moedas, obtida dos preços de seus ativos de caixa (ADR 0020).
- `current_asset_events`: revisão vigente dos eventos, opcionalmente filtrada por ativos; o
  processamento usa o universo completo para preservar direitos após venda total.

## Slices
- `record_market_prices`: comando sem tela; grava câmbio e índices vindos da rotina diária de
  cotações (`integration.import_market_prices`), sem alterar preço existente.
- `list_asset_prices`: consulta autenticada por data exata, UUID e ISIN; com tipo explícito é
  estrita e, sem tipo, devolve um preço por ativo na prioridade MKT, MD e CURVE.
- `list_registrations`: consulta autenticada, busca, filtros e paginação por cadastro.
- `save_registration`: criação/edição transacional e idempotente; formulário separado
  retorna à lista do próprio cadastro. Natureza/família fixa após a criação.
  O formulário de ativo inclui identificadores opcionais, com inclusão, edição e remoção
  conforme permissões próprias, gravados na mesma transação do ativo.
- `ensure_asset`: ativo genérico pelo identificador e preços que faltam, sem alterar o que existe.
- `synchronize_currency_cash_assets`: cria ou atualiza o ativo de caixa ao gravar uma moeda
  e preenche moedas antigas de forma idempotente após `migrate`.

## Telas
`pages.py` expõe lista, novo e detalhe/edição por cadastro, com permissões Django
`view`, `add` e `change`. Vínculos também são acessíveis pelo detalhe do registro pai.
Nenhuma tela faz exclusão física.
Identificadores não aparecem como cadastro independente no menu nem como link de
lista no detalhe do ativo. As rotas anteriores são mantidas por compatibilidade.
Remoção explícita de identificador dentro do ativo exige `delete_assetidentifier`.
Caixa não é oferecido como família na criação manual: nasce pelo cadastro de moedas.

## domain/
_(vazio até a primeira slice; as regras puras serão centralizadas aqui)_
