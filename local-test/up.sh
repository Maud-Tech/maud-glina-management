#!/usr/bin/env bash
# Sobe o ambiente de teste local (gestão + passivo). Pode rodar de novo: não apaga nada.
# Primeira vez: gera as configurações com senhas e chaves aleatórias (nunca mostradas na tela),
# sobe a gestão, cria a chave do passivo na gestão e sobe o passivo.
set -euo pipefail
cd "$(dirname "$0")"
SHAREHOLDER_DIR=../../maud-glina-shareholder

# 1. Migrations: não vão para o git; cada máquina gera as suas (ADR 0009). Sem elas o build para.
missing=""
for app_dir in ../src/maud/shared ../src/maud/modules/* "$SHAREHOLDER_DIR"/src/maud/shared "$SHAREHOLDER_DIR"/src/maud/modules/*; do
  [ -f "$app_dir/models.py" ] && grep -q "(models.Model)" "$app_dir/models.py" || continue
  ls "$app_dir"/migrations/0*.py >/dev/null 2>&1 || missing="$missing $app_dir"
done
if [ -n "$missing" ]; then
  echo "Faltam migrations em:$missing"
  echo "Gere na sua máquina (veja o README, passo 1) e rode de novo."
  exit 1
fi

# 2. Configurações (só na primeira vez). Cada __ALEATORIO__ vira um valor diferente.
if [ ! -f management.env ] || [ ! -f shareholder.env ] || [ ! -f .env ]; then
  python3 - <<'PY'
import secrets
from pathlib import Path

shared = secrets.token_hex(32)  # chave da gestão no passivo: vai nos dois arquivos
for name in ("management", "shareholder"):
    text = Path(f"{name}.env.example").read_text().replace("__CHAVE_DA_GESTAO_NO_PASSIVO__", shared)
    while "__ALEATORIO__" in text:
        text = text.replace("__ALEATORIO__", secrets.token_hex(32), 1)
    Path(f"{name}.env").write_text(text)
    Path(f"{name}.env").chmod(0o600)

def redis_password(name: str) -> str:
    line = next(l for l in Path(f"{name}.env").read_text().splitlines() if l.startswith("REDIS_PASSWORD="))
    return line.split("=", 1)[1]

Path(".env").write_text(
    f"MANAGEMENT_REDIS_PASSWORD={redis_password('management')}\n"
    f"SHAREHOLDER_REDIS_PASSWORD={redis_password('shareholder')}\n"
)
Path(".env").chmod(0o600)
print("Configurações criadas: management.env, shareholder.env e .env (senhas aleatórias).")
PY
fi

# 3. Gestão.
docker compose up -d --build management-db management-redis management-migrate management-api management-worker
echo -n "Esperando a gestão responder"
for _ in $(seq 1 60); do
  code=$(curl -s -o /dev/null -w '%{http_code}' -m 2 http://127.0.0.1:18080/api/v1/docs || true)
  [ "$code" != "000" ] && break
  echo -n "."; sleep 2
done
echo

# 4. Chave do passivo na gestão (leitura + escrita), uma vez só.
if grep -q '^MANAGEMENT_API_KEY=$' shareholder.env; then
  output=$(docker compose exec -T management-api python manage.py create_api_client shareholder --scope read --scope write)
  key=$(printf '%s\n' "$output" | tail -n 1)
  case "$key" in
    mgk_*) ;;
    *) echo "Não consegui criar a chave do passivo na gestão:"; printf '%s\n' "$output" | head -n 1; exit 1 ;;
  esac
  KEY="$key" python3 - <<'PY'
import os
from pathlib import Path
path = Path("shareholder.env")
path.write_text(path.read_text().replace("MANAGEMENT_API_KEY=\n", f"MANAGEMENT_API_KEY={os.environ['KEY']}\n"))
PY
  echo "Chave do passivo criada na gestão e gravada em shareholder.env."
fi

# 5. Passivo.
docker compose up -d --build shareholder-db shareholder-redis shareholder-migrate shareholder-api shareholder-worker

echo
echo "Pronto."
echo "  Gestão:  http://127.0.0.1:18080   (telas e /api/v1/docs; crie um login: veja o README)"
echo "  Passivo: http://127.0.0.1:18001/api/v1/docs"
echo "  Bancos (só leitura, para conferir): gestão 127.0.0.1:15435, passivo 127.0.0.1:15434"
