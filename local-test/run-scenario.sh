#!/usr/bin/env bash
# Roda o roteiro (scenario.json) dia a dia: passivo cria e liquida aportes/resgates, a gestão
# recebe pelo outbox, lança compras e vendas e processa o dia. Pode ser interrompido e rodado de
# novo: continua do dia aberto, sem duplicar nada.
#
#   ./run-scenario.sh <usuário da gestão>
set -euo pipefail
cd "$(dirname "$0")"

actor="${1:?uso: ./run-scenario.sh <usuário da gestão>}"
scenario="${SCENARIO:-scenario.json}"
end_date=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['end_date'])" "$scenario")

management() {
  docker compose exec -T management-api python manage.py scenario_day --file /dev/stdin "$@" < "$scenario"
}
shareholder() {
  docker compose exec -T shareholder-api python manage.py scenario_capital_movements --file /dev/stdin "$@" < "$scenario"
}

management --actor "$actor" open > /dev/null
while true; do
  read -r day status < <(management status)
  if [[ "$day" > "$end_date" ]]; then
    break
  fi
  if [[ "$status" != "OPEN" ]]; then
    echo "O dia $day está $status na gestão; esperado OPEN."
    exit 1
  fi
  if ! output=$(shareholder --date "$day" 2>&1); then
    printf '%s\n' "$output"
    exit 1
  fi
  printf '%s\n' "$output" | grep -v "nenhum aporte" || true
  management --actor "$actor" close --date "$day"
done
echo "Roteiro concluído até $end_date."
