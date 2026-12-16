-- Teste gestão x mcore: apaga do mcore a carteira TESTE_GLINA_NOV2026 e tudo o que o
-- processamento gerou para ela. Quem roda é uma pessoa. Só mexe nos ids fixos criados por
-- create-wallet.sql. Se alguma outra tabela apontar para a carteira, dá erro e nada é apagado.
BEGIN;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM wallet
                   WHERE id = '61a00000-0000-4000-8000-202611000001' AND name = 'TESTE_GLINA_NOV2026') THEN
        RAISE EXCEPTION 'A carteira TESTE_GLINA_NOV2026 não existe no mcore. Nada a apagar.';
    END IF;
    IF EXISTS (SELECT 1 FROM wallet_and_bank_account_relationship
               WHERE bank_account_id = '61a00000-0000-4000-8000-202611000002'
                 AND wallet_id <> '61a00000-0000-4000-8000-202611000001') THEN
        RAISE EXCEPTION 'A conta de teste foi ligada a outra carteira. Nada foi apagado.';
    END IF;
END $$;

DELETE FROM certificate_transaction WHERE wallet_id = '61a00000-0000-4000-8000-202611000001';
DELETE FROM watermark_history WHERE certificate_id IN
    (SELECT id FROM certificate WHERE wallet_id = '61a00000-0000-4000-8000-202611000001');
DELETE FROM certificate WHERE wallet_id = '61a00000-0000-4000-8000-202611000001';
DELETE FROM nav WHERE wallet_id = '61a00000-0000-4000-8000-202611000001';
DELETE FROM wallet_summary WHERE wallet_id = '61a00000-0000-4000-8000-202611000001';
DELETE FROM wallet_position_history WHERE wallet_id = '61a00000-0000-4000-8000-202611000001';
DELETE FROM wallet_change_record_wallets WHERE wallet_id = '61a00000-0000-4000-8000-202611000001';
DELETE FROM transaction_ticket WHERE bank_account_id = '61a00000-0000-4000-8000-202611000002';
DELETE FROM closed_position WHERE bank_account_id = '61a00000-0000-4000-8000-202611000002';
DELETE FROM wallet_and_bank_account_relationship WHERE wallet_id = '61a00000-0000-4000-8000-202611000001';
DELETE FROM wallet WHERE id = '61a00000-0000-4000-8000-202611000001';
DELETE FROM bank_account WHERE id = '61a00000-0000-4000-8000-202611000002';

-- Conferência: tem de mostrar 0 em tudo
SELECT (SELECT count(*) FROM wallet WHERE id = '61a00000-0000-4000-8000-202611000001') AS carteira,
       (SELECT count(*) FROM transaction_ticket WHERE bank_account_id = '61a00000-0000-4000-8000-202611000002') AS boletas,
       (SELECT count(*) FROM closed_position WHERE bank_account_id = '61a00000-0000-4000-8000-202611000002') AS posicoes;

COMMIT;
