# 0017: cache em Redis, invalidado por geração a cada gravação no banco

Status: aceito (15/12/2026)

## Contexto
Algumas leituras se repetem muito com o mesmo resultado (ex.: preços do período, pedidos pela
posição da Glina). Cache com limpeza manual erra: alguém grava e esquece de limpar, e o app devolve
dado velho. Em operações isso não pode acontecer nunca. Um cache na memória de cada processo também
erra: a API roda em vários processos e um não sabe o que o outro gravou.

## Decisão
- **Um Redis por app**, no próprio compose (`redis:7.4-alpine`). O porteiro não tem cache.
- **Segurança:** sem porta publicada (só a rede do compose), usuário `default` desligado,
  usuário `app` com senha do `.env` (`REDIS_PASSWORD`, `openssl rand -hex 32`), comandos
  perigosos proibidos (`-@dangerous`: CONFIG, FLUSHALL, KEYS...), sem disco (`--save ''`,
  `--appendonly no`, sistema de arquivos só leitura), sem root, 128 MB com `allkeys-lru`.
- **Geração:** toda chave leva um código aleatório (a geração). Um detector em toda conexão do
  banco (`maud/shared/cache.py`) vê qualquer INSERT/UPDATE/DELETE que mudou linha e troca a geração
  logo depois do commit, venha da API, da tela, do admin, do Worker ou do `manage.py shell`. Tudo
  o que estava em cache deixa de valer de uma vez. Transação desfeita não troca.
- **Fora do app** (SQL direto no banco, `migrate`): `python manage.py clear_cache`. O compose roda
  depois de todo `migrate`.
- **Rede de segurança:** TTL de 5 minutos (`CACHE_TTL_SECONDS`).
- **Redis fora do ar:** lê direto do banco (fail-open), avisa no log, fica 30 s sem tentar
  (`REDIS_RETRY_SECONDS`) e, quando volta, troca a geração antes de ler qualquer coisa.
- **JSON, nunca pickle:** o que vem do Redis não executa código.
- **Sem `REDIS_URL`** (desenvolvimento, testes): nada é guardado.
- **Nunca em cache:** saldo, reserva, operação, o que decide se algo pode ser feito agora (ex.:
  `accepts_operations`), dado lido de outro app (a gravação lá não troca a geração daqui) e dado
  que depende de quem chama. Dado que depende da data de hoje leva a data na chave.
- **Uso hoje:** só `GET /policies/{código}/daily-prices` (preços do período que o passivo pede para a posição). A consulta de um dia (`/price`), que o passivo usa para criar operação, **não** usa cache.

## Consequências
- Ninguém precisa lembrar de limpar cache ao gravar pelo app.
- Toda gravação invalida tudo; numa tela de cadastro movimentada o cache rende pouco. É o preço de
  nunca devolver dado velho.
- Pior caso com Redis instável (cai no meio de uma troca de geração): dado velho por até 5 minutos.
  Por isso, nada que decide operação usa cache.
- Descartado: limpar chave por chave a cada gravação (fácil esquecer uma); cache na memória do
  processo (um processo não vê o que o outro gravou); Redis como fila do Worker (ADR 0004 continua
  valendo: o Redis é só cache).
