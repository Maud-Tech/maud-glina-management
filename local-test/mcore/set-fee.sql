-- Teste gestão x mcore: coloca a taxa de gestão de 0,6% a.a. na carteira TESTE_GLINA_NOV2026 e
-- volta a data de processamento para 03/11/2026, para processar novembro de novo com a taxa.
-- Quem roda é uma pessoa. Só altera essa carteira. Para voltar a zero, troque 0.006 por 0.0.
BEGIN;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM wallet
                   WHERE id = '61a00000-0000-4000-8000-202611000001'
                     AND name = 'TESTE_GLINA_NOV2026') THEN
        RAISE EXCEPTION 'A carteira TESTE_GLINA_NOV2026 não existe. Rode antes o create-wallet.sql.';
    END IF;
END $$;

UPDATE wallet
SET rates_if_is_no_contract = jsonb_set(rates_if_is_no_contract::jsonb, '{fee}', '0.006'),
    processing_date = '2026-11-03',
    reconciliation_date = '2026-11-30'
WHERE id = '61a00000-0000-4000-8000-202611000001';

-- Conferência: uma linha, com fee 0.006 e as datas 2026-11-03 e 2026-11-30
SELECT name, rates_if_is_no_contract -> 'fee' AS fee, processing_date, reconciliation_date
FROM wallet
WHERE id = '61a00000-0000-4000-8000-202611000001';

COMMIT;
