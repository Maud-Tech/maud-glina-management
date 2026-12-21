# 0022: Jobs com horário fixo usam o CronTrigger do APScheduler

Status: aceito (21/12/2026)

## Contexto
O agendador do Worker (ADR 0004) só conhecia intervalo: o job roda ao subir e depois a cada N.
Uma rotina diária ficava presa ao horário em que o Worker subiu (deploy às 14h = rotina às 14h).
As cotações (ADR 0021) precisam rodar todo dia às 6h, depois da publicação do fechamento. O MCore
agenda as rotinas dele com o APScheduler (`CronTrigger.from_crontab`, fuso de Brasília).

## Decisão
- O `Job` aceita intervalo (`timedelta`) ou horário fixo (`CronTrigger` do APScheduler 3, a mesma
  biblioteca e o mesmo formato crontab do MCore). Atalho: `daily_at(hora, minuto)`, em
  `America/Sao_Paulo`.
- Só o cálculo da próxima execução vem do APScheduler. O laço, o advisory lock e o isolamento de
  falhas continuam os do ADR 0004: uma instância só, sem broker, sem tabela de jobs.
- O horário fica no código (`jobs/schedule.py`), não no banco: mudar é um commit.
- Job com horário fixo não roda ao subir. Se o Worker estiver parado no horário, aquela execução
  se perde; o job tem de se recuperar sozinho na próxima (as cotações reveem a última semana útil).

## Consequências
- Dependências novas: `apscheduler` 3.11 e `tzdata` (o fuso não depende do sistema da imagem).
- Jobs de intervalo não mudam de comportamento.
