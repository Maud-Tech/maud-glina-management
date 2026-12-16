-- Teste gestão x mcore: cria no mcore a carteira TESTE_GLINA_NOV2026, a conta e as boletas
-- do roteiro (local-test/scenario.json). Quem roda é uma pessoa. Só insere linhas novas, com
-- ids fixos; delete-wallet.sql apaga tudo. Se algo não bater, dá erro e nada é gravado.
BEGIN;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM wallet
               WHERE id = '61a00000-0000-4000-8000-202611000001' OR name = 'TESTE_GLINA_NOV2026') THEN
        RAISE EXCEPTION 'A carteira TESTE_GLINA_NOV2026 já existe. Rode antes o delete-wallet.sql.';
    END IF;
    IF (SELECT count(*) FROM financial_instrument_generic
        WHERE ticker IN ('QQQ_US', 'BRAZIL_6625_105756CL2', 'PIMCO_GIS_PGINC', 'GENERAL_ATLANTIC')) <> 4 THEN
        RAISE EXCEPTION 'Os 4 ativos do roteiro não estão no mcore (ou há ticker repetido).';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM entity_company WHERE id = 'a0efcb93-b765-462e-a774-3e58bc87deb1') THEN
        RAISE EXCEPTION 'Instituição financeira da conta (Morgan Stanley) não encontrada.';
    END IF;
END $$;

-- Carteira offshore, sem contrato e sem nenhuma taxa. Já sai pronta para processar:
-- de 03/11/2026 (processamento) até 30/11/2026 (batimento).
INSERT INTO wallet (id, name, created_at, is_active, wallet_type, processing_date,
                    reconciliation_date, rates_if_is_no_contract)
VALUES ('61a00000-0000-4000-8000-202611000001', 'TESTE_GLINA_NOV2026', now(), true, 'offshore',
        '2026-11-03', '2026-11-30',
        '{"fee": 0.0, "pfee": 0.0, "min_fee": 0.0, "percent": 0.0, "benchmark": "", "spreadover": 0.0, "tax_person_type": "PJ"}');

INSERT INTO bank_account (id, currency, branch, number, country, financial_institution_id)
VALUES ('61a00000-0000-4000-8000-202611000002', 'USD', '0000', 'TESTE-GLINA-NOV2026', '248',
        'a0efcb93-b765-462e-a774-3e58bc87deb1');

INSERT INTO wallet_and_bank_account_relationship
    (id, created_at, bank_account_id, wallet_id, is_billing_account, booking_mode)
VALUES ('61a00000-0000-4000-8000-202611000003', now(), '61a00000-0000-4000-8000-202611000002',
        '61a00000-0000-4000-8000-202611000001', false, 'manual');

-- Aportes e resgate (sem ativo, preço 1)
INSERT INTO transaction_ticket
    (id, transaction_type, quantity, price, financial_amount, date_op, date_liq, quotation_date,
     created_at, bank_account_id, observation, commission_payment_details, booking_origin,
     source_key, source_locator, source_metadata, source_payload_hash, source_provider)
SELECT t.id::uuid, t.type, t.amount, 1, t.amount, t.day::date, t.day::date, t.day::date,
       now(), '61a00000-0000-4000-8000-202611000002', 'Teste gestão x mcore', '{}', 'manual',
       '', '', '{}', '', ''
FROM (VALUES
    ('61a00000-0000-4000-8000-202611000011', 'contribution', 1000000.00, '2026-11-03'),
    ('61a00000-0000-4000-8000-202611000012', 'contribution',  200000.00, '2026-11-12'),
    ('61a00000-0000-4000-8000-202611000013', 'redemption',    150000.00, '2026-11-18')
) AS t(id, type, amount, day);

-- Compras e vendas, liquidadas no mesmo dia; financeiro = quantidade x preço, em centavos
INSERT INTO transaction_ticket
    (id, transaction_type, quantity, price, financial_amount, date_op, date_liq, quotation_date,
     created_at, bank_account_id, content_type_id, object_id, observation,
     commission_payment_details, booking_origin,
     source_key, source_locator, source_metadata, source_payload_hash, source_provider)
SELECT t.id::uuid, t.type, t.quantity, t.price, round(t.quantity * t.price, 2),
       t.day::date, t.day::date, t.day::date,
       now(), '61a00000-0000-4000-8000-202611000002',
       (SELECT id FROM django_content_type
        WHERE app_label = 'common' AND model = 'financialinstrumentgeneric'),
       f.id, 'Teste gestão x mcore', '{}', 'manual', '', '', '{}', '', ''
FROM (VALUES
    ('61a00000-0000-4000-8000-202611000021', 'buy',  'QQQ_US',                   400, 690.49,     '2026-11-04'),
    ('61a00000-0000-4000-8000-202611000022', 'buy',  'BRAZIL_6625_105756CL2',   3000, 98.85,      '2026-11-04'),
    ('61a00000-0000-4000-8000-202611000023', 'buy',  'PIMCO_GIS_PGINC',        20000, 9.05999996, '2026-11-04'),
    ('61a00000-0000-4000-8000-202611000024', 'buy',  'GENERAL_ATLANTIC',      100000, 1.24448163, '2026-11-04'),
    ('61a00000-0000-4000-8000-202611000025', 'sell', 'QQQ_US',                   100, 690.49,     '2026-11-13'),
    ('61a00000-0000-4000-8000-202611000026', 'sell', 'PIMCO_GIS_PGINC',         5000, 9.05999996, '2026-11-25')
) AS t(id, type, ticker, quantity, price, day)
JOIN financial_instrument_generic f ON f.ticker = t.ticker;

-- Conferência: tem de mostrar 9 boletas
SELECT t.date_op AS dia, t.transaction_type AS tipo, f.ticker AS ativo, t.quantity AS quantidade,
       t.price AS preco, t.financial_amount AS financeiro
FROM transaction_ticket t
LEFT JOIN financial_instrument_generic f ON f.id = t.object_id
WHERE t.bank_account_id = '61a00000-0000-4000-8000-202611000002'
ORDER BY t.date_op, t.id;

COMMIT;
