#!/usr/bin/env bash
# Apaga TUDO do ambiente de teste local (bancos, Redis, arquivos) e sobe do zero.
# Só mexe no projeto "glina-local-test": nenhum outro container ou banco é tocado.
set -euo pipefail
cd "$(dirname "$0")"
read -r -p "Apagar os bancos do ambiente de teste local e começar do zero? Digite APAGAR: " answer
[ "$answer" = "APAGAR" ] || { echo "Nada foi apagado."; exit 1; }
docker compose down -v --remove-orphans
# A chave do passivo morava no banco da gestão que acabou de ser apagado: será criada de novo.
sed -i 's/^MANAGEMENT_API_KEY=.*/MANAGEMENT_API_KEY=/' shareholder.env 2>/dev/null || true
exec ./up.sh
