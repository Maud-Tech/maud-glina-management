-- 2026-12-08 · "Gestora de recursos" (ASSET_MANAGER) e tabela de vínculos PolicyProvider (ADR 0014)
--
-- Mudança de dado é script revisado e rodado pelo humano (ADR 0009). Rodar ANTES do makemigrations.
-- Ordem completa (docs/journal.md, 08/12):
--   1. este script
--   2. uv run python manage.py makemigrations providers accounts
--      (accounts: deve sair só "Delete model ServiceLink" + "Create model PolicyProvider")
--   3. uv run python manage.py migrate providers
--   4. uv run python manage.py migrate accounts --fake   (a tabela já foi renomeada aqui)
--
-- Por que assim: o model mudou de nome e perdeu a coluna da conta ao mesmo tempo; o Django não
-- reconhece isso como renomear e apagaria a tabela com os vínculos.

BEGIN;

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM accounts_servicelink WHERE account_id IS NOT NULL) THEN
    RAISE EXCEPTION 'Há vínculos ligados a conta. Encerre-os antes: a coluna account_id sai.';
  END IF;
END $$;

-- 1. Papel MANAGER vira ASSET_MANAGER (lista de papéis em ordem, como o app grava).
--    O histórico (append-only) fica como está; a tela mostra MANAGER como "Gestora de recursos".
UPDATE providers_serviceprovider
   SET roles = ARRAY(
         SELECT DISTINCT unnest(array_replace(roles, 'MANAGER', 'ASSET_MANAGER')) ORDER BY 1
       )
 WHERE 'MANAGER' = ANY(roles);

UPDATE accounts_servicelink SET role = 'ASSET_MANAGER' WHERE role = 'MANAGER';

-- 2. accounts_servicelink vira accounts_policyprovider, sem a coluna da conta.
DROP INDEX IF EXISTS uq_service_link_policy_open;
DROP INDEX IF EXISTS uq_service_link_account_open;
ALTER TABLE accounts_servicelink DROP COLUMN account_id;
ALTER TABLE accounts_servicelink RENAME TO accounts_policyprovider;
CREATE UNIQUE INDEX uq_policy_provider_open
    ON accounts_policyprovider (policy_id, provider_id, role)
 WHERE ended_at IS NULL;

-- 3. Tipo e permissões do Django com o nome novo (quem tinha a permissão continua tendo).
UPDATE django_content_type
   SET model = 'policyprovider'
 WHERE app_label = 'accounts' AND model = 'servicelink';

UPDATE auth_permission p
   SET codename = replace(p.codename, 'servicelink', 'policyprovider'),
       name = replace(p.name, 'service link', 'policy provider')
  FROM django_content_type ct
 WHERE p.content_type_id = ct.id
   AND ct.app_label = 'accounts'
   AND ct.model = 'policyprovider';

COMMIT;
