# 0021: Câmbio e índices diários vêm de fontes públicas (BCB PTAX e FRED)

Status: aceito (18/12/2026)

## Contexto
O fechamento precisa da cotação USD/BRL e EUR/BRL (ADR 0020: BRL é o pivô) e de índices do
exterior como referência de retorno (o regulamento usa SOFR). Hoje tudo é digitado ou importado
por planilha. Avaliadas em 18/12/2026, com chamada real a cada fonte:

| Fonte | Entrega | Chave | Avaliação |
|---|---|---|---|
| BCB PTAX (Olinda) | USD, EUR e outras em BRL; boletim de fechamento diário | não | **escolhida**: fonte oficial do câmbio no Brasil, usada em contratos e na contabilidade |
| FRED (St. Louis Fed) | S&P 500, Nasdaq, Dow Jones, SOFR Index e milhares de séries | não (CSV) | **escolhida**: banco central dos EUA, estável há décadas, CSV simples |
| NY Fed Markets API | SOFR e SOFR Index (fonte primária) | não | boa, mas o FRED já republica o SOFR Index; uma fonte a menos |
| BCE / Frankfurter | EUR contra outras moedas | não | não precisa: EUR/USD sai do cruzamento via BRL (ADR 0020) |
| yfinance (Yahoo) | quase tudo | não | **descartada**: raspagem não oficial, quebra sem aviso, termos de uso proíbem uso comercial |
| Stooq | índices mundiais em CSV | não | **descartada**: passou a exigir desafio JavaScript (bloqueia robôs) |
| Alpha Vantage, Twelve Data, EODHD | ações e índices globais | sim | plano gratuito com limite baixo; pago se precisar de índice europeu/asiático |

## Decisão
- Um job do Worker (`integration.import_market_prices`) roda todo dia às 6h (Brasília, ADR 0022)
  e revê os últimos `MARKET_DATA_LOOKBACK_BUSINESS_DAYS` (5) dias úteis, o que cobre feriado,
  atraso de publicação e dia sem rodada. Só preenche o que falta.
- Câmbio: PTAX de **venda** do boletim de **fechamento**, gravada como preço MKT do ativo de caixa
  da moeda, cotado em BRL. EUR/USD não é gravado: sai do cruzamento via BRL.
- Índice: ativo genérico (`generic_type` INDEX) com identificador INTERNAL (SPX, CCMP, INDU,
  SOFRINDX), preço MKT na moeda do ativo. Só busca a série de quem está cadastrado.
- Grava pela slice `assets.record_market_prices`: o que falta entra; o que existe nunca é
  alterado. Diferença (revisão da fonte) vira aviso no log.
- Uma fonte fora do ar não impede a outra. Carga histórica: comando `import_market_prices`.

## Consequências
- Nenhuma tabela nova nem migration: usa `AssetPrice` e os ativos de caixa já existentes.
- O S&P 500 e o Dow Jones no FRED são licenciados pela S&P Dow Jones Indices: uso interno, sem
  redistribuir a série. O FRED guarda só os últimos 10 anos do S&P 500.
- Índices europeus e asiáticos (Euro Stoxx 50, DAX, Nikkei em JPY) não entram: exigem fonte com
  chave ou moeda nova. Entram com uma linha no catálogo quando houver fonte.
