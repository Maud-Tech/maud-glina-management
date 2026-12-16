# Teste de processamento: gestão x mcore

Roteiro para qualquer dev montar, na própria máquina, o mesmo teste: uma apólice criada do zero,
processada dia a dia em novembro de 2026, com aportes e resgates nascendo no passivo, e o
resultado comparado com uma carteira igual no mcore. **O retorno de cada dia tem de ser idêntico
nos dois.**

Tudo roda em containers do projeto `glina-local-test`, separados do resto da máquina. Nada aqui
toca o maud-server nem os bancos de produção, com uma exceção dita na etapa 5 (a carteira de
teste no mcore).

## Situação das etapas

| # | Etapa | Situação |
|---|---|---|
| 0 | Ambiente local: gestão + passivo | pronta |
| 1 | Cadastro básico: moedas, empresas, produto pronto para operar | pronta |
| 2 | Ativos e preços (tirados do mcore) | pronta |
| 3 | Roteiro das boletas do mês | em construção |
| 4 | Rodar novembro na gestão, com o passivo | em construção |
| 5 | A mesma carteira no mcore | em construção |
| 6 | Comparação dia a dia | em construção |
| 7 | Segunda rodada: taxas e câmbio | depois que a primeira bater |

As etapas em construção estão descritas abaixo como plano; os comandos entram aqui quando cada
uma ficar pronta.

## O que precisa ter na máquina

- Docker com `docker compose` (no Windows, pelo WSL).
- Os dois repositórios **lado a lado** na mesma pasta (o compose acha o passivo por
  `../../maud-glina-shareholder`):
  ```
  .../glina/maud-glina-management
  .../glina/maud-glina-shareholder
  ```
- O `.venv` de cada repositório (`uv sync`), só para gerar as migrations.
- Portas livres em `127.0.0.1`: 18080, 18001, 15435, 15434.

Os comandos abaixo supõem os repositórios em `~/maud/glina/`. Se estiverem em outro lugar, troque
o começo do caminho.

## Etapa 0: ambiente local

### 0.1 Migrations

Migration não vai para o git (ADR 0009): cada máquina gera as suas. Gere nos dois repositórios:

```bash
cd ~/maud/glina/maud-glina-management && POSTGRES_HOST=/nonexistent DJANGO_DEBUG=true .venv/bin/python manage.py makemigrations
```

```bash
cd ~/maud/glina/maud-glina-shareholder && POSTGRES_HOST=/nonexistent DJANGO_DEBUG=true .venv/bin/python manage.py makemigrations
```

`POSTGRES_HOST=/nonexistent` faz o comando desistir do banco na hora. Pode aparecer o aviso
`Got an error checking a consistent migration history`: é esperado, os arquivos saem mesmo assim.

**Se der problema aqui, veja "Problemas conhecidos" no fim** (migrations velhas na máquina são a
causa mais comum).

### 0.2 Subir

```bash
~/maud/glina/maud-glina-management/local-test/up.sh
```

Na primeira vez ele gera senhas e chaves aleatórias (em `local-test/*.env`, fora do git e da
imagem; nunca aparecem na tela), sobe a gestão, cria a chave do passivo na gestão com leitura e
escrita e sobe o passivo. Termina com `Pronto.` e os endereços. Rodar de novo não apaga nada.

### 0.3 Login nas telas da gestão

```bash
cd ~/maud/glina/maud-glina-management/local-test && docker compose exec management-api python manage.py createsuperuser
```

As telas ficam em `http://127.0.0.1:18080`.

## Etapa 1: cadastro básico

O arquivo [`seed.json`](seed.json) cadastra:

- moedas USD, EUR e BRL (o ativo de caixa de cada uma nasce junto);
- países Brasil e Estados Unidos;
- três empresas de teste e seus papéis: Maud (teste) como gestora e estruturadora, Seguradora
  Teste, Custodiante Teste;
- o produto `TESTE-NOV-2026` em USD: apólice `AP-TESTE-NOV-2026`, regulamento publicado e conta
  `TESTE-NOV-001` no custodiante, tudo valendo desde 01/11/2026, com **taxas zeradas** (seguradora
  e custodiante a 0%), produto ativo;
- a conta `TESTE-NOV-001` como conta de aporte e resgate e como conta pagadora de custos em USD;
- os quatro ativos e seus preços (etapa 2).

Simulação (mostra o que faria, não grava). Troque `SEU_USUARIO` pelo login da etapa 0.3:

```bash
cd ~/maud/glina/maud-glina-management/local-test && docker compose exec -T management-api python manage.py seed_environment --file /dev/stdin --actor SEU_USUARIO < seed.json
```

Para gravar, o mesmo comando com `--apply` no fim:

```bash
cd ~/maud/glina/maud-glina-management/local-test && docker compose exec -T management-api python manage.py seed_environment --file /dev/stdin --actor SEU_USUARIO --apply < seed.json
```

Saída esperada na primeira vez (a ordem é esta):

```
moeda USD: criado
moeda EUR: criado
moeda BRL: criado
país BR: criado
país US: criado
empresa Maud (teste): criado
empresa Maud (teste): prestador criado (ASSET_MANAGER, STRUCTURER)
empresa Seguradora Teste: criado
empresa Seguradora Teste: prestador criado (INSURER)
empresa Custodiante Teste: criado
empresa Custodiante Teste: prestador criado (CUSTODIAN)
ativo QQQ_US: criado
ativo BRAZIL_6625_105756CL2: criado
ativo PIMCO_GIS_PGINC: criado
ativo GENERAL_ATLANTIC: criado
preços: 12 novos, 0 já existiam
produto TESTE-NOV-2026: criado, situação ACTIVE
produto TESTE-NOV-2026: conta de aporte e resgate em USD = TESTE-NOV-001
produto TESTE-NOV-2026: conta pagadora de custos em USD = TESTE-NOV-001
produto TESTE-NOV-2026: aceita operação
Gravado.
```

A linha que importa é `produto TESTE-NOV-2026: aceita operação`. Rodando de novo, tudo sai como
`já existe` e nada é criado.

Regras do comando (valem também em produção):

- só cria o que falta; nunca altera nem apaga. Se algo existe diferente do arquivo, a linha diz
  `DIFERENTE do arquivo (não mexi)` e mostra a diferença;
- papel de prestador que falta é acrescentado; papel a mais fica;
- tudo numa transação: um erro no meio não deixa nada gravado.

**Em produção** é o mesmo comando, com um arquivo próprio (seguradora e custodiante reais) que fica
no servidor e não vai para o git.

### Conferência da etapa 1 (opcional)

O passivo enxerga o produto pela API da gestão, com a chave dele:

```bash
cd ~/maud/glina/maud-glina-management/local-test && docker compose exec -T shareholder-api python -c "import os,urllib.request as u; r=u.Request(os.environ['MANAGEMENT_API_URL']+'/api/v1/products/TESTE-NOV-2026/price?on=2026-11-03&currency=USD', headers={'X-Api-Key': os.environ['MANAGEMENT_API_KEY']}); print(u.urlopen(r).read().decode())"
```

Esperado: `"unit_price": "100.000000000000"` e `"is_default": true`. É o primeiro preço padrão,
igual à cota inicial 100 da gestão (`DEFAULT_POLICY_PRICE=100` em `management.env`).

## Etapa 2: ativos e preços

Já vem no mesmo [`seed.json`](seed.json) da etapa 1 (seção `assets`) e entra pelo mesmo comando.
Se a etapa 1 foi feita antes desta seção existir, rode o comando da etapa 1 de novo, com
`--apply`: ele só acrescenta os ativos e preços.

Quatro ativos reais da carteira `CHAMBANOMASOFFSHOREXXX` do mcore, todos em USD:

| Ativo (identificador `INTERNAL`) | O que é | 30/09/2026 | 30/10/2026 | 30/11/2026 |
|---|---|---|---|---|
| `QQQ_US` | ETF de ações (Invesco QQQ) | 739,77 | 690,49 | 658,15 |
| `BRAZIL_6625_105756CL2` | Título do governo brasileiro, 2035 | 97,651 | 98,85 | 99,206 |
| `PIMCO_GIS_PGINC` | Fundo (Pimco Income) | 8,93 | 9,05999996 | 9,0200001 |
| `GENERAL_ATLANTIC` | Private equity | 1,244481605 | 1,24448163 | 1,35801145 |

- Os preços foram copiados do mcore (tabela `close_price`, fonte `maud`) com todas as casas, só
  com leitura. Estão no arquivo, que vai para o git: ninguém precisa acessar o mcore para montar
  a gestão.
- Na gestão os quatro são **ativo genérico** (família `GENERIC`), com o tipo do mcore em
  "Tipo genérico". É a mesma conta do mcore para esses ativos: valor = quantidade × preço.
- Só existe preço no último dia útil de cada mês. Nos dias do meio, os dois sistemas usam o
  último preço; o retorno de preço de novembro aparece todo em 30/11.

Saída esperada (trecho):

```
ativo QQQ_US: criado
ativo BRAZIL_6625_105756CL2: criado
ativo PIMCO_GIS_PGINC: criado
ativo GENERAL_ATLANTIC: criado
preços: 12 novos, 0 já existiam
```

Rodando de novo: `ativo ...: já existe` e `preços: 0 novos, 12 já existiam`.

Para refazer a cópia a partir do mcore (só leitura), esta é a consulta usada:

```sql
select f.id, f.ticker, f.name, f.type, f.currency, p.date, p.close_price
from financial_instrument_generic f join close_price p on p.object_id = f.id
where f.ticker in ('QQQ_US','BRAZIL_6625_105756CL2','PIMCO_GIS_PGINC','GENERAL_ATLANTIC')
  and p.date in ('2026-09-30','2026-10-30','2026-11-30')
order by f.ticker, p.date;
```

## Etapa 3: roteiro das boletas (em construção)

Um arquivo único com o que acontece em cada dia (aportes, compras, vendas, resgates). Ele comanda
a gestão e o passivo, e é a lista para lançar as mesmas boletas no mcore.

## Etapa 4: rodar novembro na gestão, com o passivo (em construção)

Dia a dia, de 03/11 a 30/11 (19 dias úteis; 02/11 e 20/11 são feriados no calendário da gestão
e no do mcore):

1. abre o dia na gestão;
2. aporte ou resgate do dia: criado e liquidado **no passivo**, que entrega à gestão pelo outbox,
   como em produção;
3. compras e vendas do dia na gestão;
4. fecha e processa o dia.

O passivo grava a operação com a data de hoje. Para simular novembro, o roteiro roda o passivo
com o relógio parado no dia do roteiro. Isso só existe no teste; em produção os dias passam de
verdade. Por isso as operações do passivo não são feitas pelo Insomnia.

## Etapa 5: a mesma carteira no mcore (em construção)

SQL que cria a carteira de teste, a conta e as boletas do roteiro no mcore. Os ativos e os preços
já existem lá. **Quem roda o SQL é uma pessoa, não o script.** Hoje a carteira é criada no mcore
de produção e apagada depois do teste.

## Etapa 6: comparação (em construção)

Script só de leitura que monta, por dia: patrimônio, retorno do dia e retorno acumulado na gestão
e no mcore, e a diferença. Confere também o passivo: aportes e resgates iguais aos da gestão.

Compara-se o **retorno**, não o valor da cota: a gestão começa a cota em 100.

## Zerar e começar de novo

```bash
~/maud/glina/maud-glina-management/local-test/reset.sh
```

Pede para digitar `APAGAR` e apaga só o projeto `glina-local-test` (bancos, Redis, arquivos).
Depois sobe de novo; refaça a etapa 0.3 e a etapa 1.

## Problemas conhecidos

**`makemigrations` parado, sem mostrar nada.** Use exatamente `POSTGRES_HOST=/nonexistent`. Com
`POSTGRES_PORT=1`, no WSL a conexão não é recusada: fica esperando sem fim.

**`makemigrations` pergunta um valor padrão** (`It is impossible to add a non-nullable field`).
As migrations da sua máquina são de uma versão antiga dos models. Responda `2` (sair), tire as
migrations velhas do lugar e gere de novo do zero. Exemplo para o passivo, guardando as antigas
em `~/migrations-velhas-passivo`:

```bash
cd ~/maud/glina/maud-glina-shareholder && mkdir -p ~/migrations-velhas-passivo && for f in src/maud/shared/migrations/0*.py src/maud/modules/*/migrations/0*.py; do mv "$f" ~/migrations-velhas-passivo/$(echo "$f" | tr / _); done
```

Na gestão é o mesmo comando, dentro de `maud-glina-management` e com outra pasta de destino.
Depois, `makemigrations` de novo e `reset.sh`. O banco de desenvolvimento antigo da sua máquina
(fora deste projeto) deixa de bater com as migrations novas; o teste não usa esse banco.

**`management-migrate` falha com `constraint ... does not exist`.** Mesmo caso: migrations velhas
misturadas com novas (ex.: `assets/0001` antiga e `0002` nova). Gere do zero como acima e rode
`reset.sh`.

**O compose recusa subir pedindo `rode ./up.sh`.** Faltam os arquivos de senha; rode o `up.sh`, não
o `docker compose up` direto.

**Aporte ou resgate parado no outbox do passivo com `403`.** A chave do passivo na gestão não tem
escrita. No teste local o `up.sh` já cria a chave certa; em produção, veja o README.
