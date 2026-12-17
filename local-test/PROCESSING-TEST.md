# Teste de processamento: gestão x mcore

Roteiro para qualquer dev montar, na própria máquina, o mesmo teste: uma apólice criada do zero,
processada dia a dia em novembro de 2026, com aportes e resgates nascendo no passivo, e o
resultado comparado com uma carteira igual no mcore. **Sem custo, o retorno de cada dia tem de ser
idêntico nos dois.** Com custo há uma diferença conhecida de regra, e ela precisa fechar sem sobra
(etapa 7).

Tudo roda em containers do projeto `glina-local-test`, separados do resto da máquina. Nada aqui
toca o maud-server nem os bancos de produção, com uma exceção dita na etapa 5 (a carteira de
teste no mcore).

## Situação das etapas

| # | Etapa | Situação |
|---|---|---|
| 0 | Ambiente local: gestão + passivo | pronta |
| 1 | Cadastro básico: moedas, empresas, produto pronto para operar | pronta |
| 2 | Ativos e preços (tirados do mcore) | pronta |
| 3 | Roteiro das boletas do mês | pronta |
| 4 | Rodar novembro na gestão, com o passivo | pronta |
| 5 | A mesma carteira no mcore | pronta |
| 6 | Comparação dia a dia, em Excel | pronta |
| 7 | Os dois testes de custo (0,6% e 0,2% + 0,2% + 0,2%) | pronta |
| 8 | Câmbio | não começou |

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
- o produto `202611999901` em USD (o passivo só aceita código com 12 dígitos): apólice `AP-202611999901`, regulamento publicado e conta
  `CUST-202611999901` no custodiante, tudo valendo desde 01/11/2026, com **taxas zeradas** (seguradora
  e custodiante a 0%), produto ativo;
- a conta `CUST-202611999901` como conta de aporte e resgate e como conta pagadora de custos em USD;
- os quatro ativos, seus preços e seus eventos (etapa 2);
- os produtos `202611999902` e `202611999903`, iguais ao primeiro e com custo (etapa 7).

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
evento QQQ_US DIVIDEND 2026-10-08: criado
ativo BRAZIL_6625_105756CL2: criado
ativo PIMCO_GIS_PGINC: criado
evento PIMCO_GIS_PGINC DIVIDEND 2026-09-29: criado
evento PIMCO_GIS_PGINC DIVIDEND 2026-10-29: criado
evento PIMCO_GIS_PGINC DIVIDEND 2026-11-27: criado
ativo GENERAL_ATLANTIC: criado
preços: 12 novos, 0 já existiam
produto 202611999901: criado, situação ACTIVE
produto 202611999901: conta de aporte e resgate em USD = CUST-202611999901
produto 202611999901: conta pagadora de custos em USD = CUST-202611999901
produto 202611999901: aceita operação
... (as mesmas linhas para 202611999902 e 202611999903, mais o vínculo e o custo da Maud)
Gravado.
```

A linha que importa é `produto 202611999901: aceita operação`. Rodando de novo, tudo sai como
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
cd ~/maud/glina/maud-glina-management/local-test && docker compose exec -T shareholder-api python -c "import os,urllib.request as u; r=u.Request(os.environ['MANAGEMENT_API_URL']+'/api/v1/products/202611999901/price?on=2026-11-03&currency=USD', headers={'X-Api-Key': os.environ['MANAGEMENT_API_KEY']}); print(u.urlopen(r).read().decode())"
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

**Eventos.** O mesmo arquivo traz os dividendos desses ativos no mcore. Só um cai no período: PIMCO,
Data COM 27/11/2026, pago em 30/11/2026, US$ 0,04959991 por cota. Quem tem o ativo no fim da Data
COM recebe; o valor entra no PL no dia útil seguinte e vira caixa no pagamento
([regras](../docs/asset-events.md)).

Para refazer a cópia dos preços a partir do mcore (só leitura), esta é a consulta usada:

```sql
select f.id, f.ticker, f.name, f.type, f.currency, p.date, p.close_price
from financial_instrument_generic f join close_price p on p.object_id = f.id
where f.ticker in ('QQQ_US','BRAZIL_6625_105756CL2','PIMCO_GIS_PGINC','GENERAL_ATLANTIC')
  and p.date in ('2026-09-30','2026-10-30','2026-11-30')
order by f.ticker, p.date;
```

## Etapa 3: roteiro das boletas

O arquivo [`scenario.json`](scenario.json) diz o que acontece em cada dia de novembro. Ele comanda
a gestão e o passivo, e é a lista para lançar as mesmas boletas no mcore (etapa 5).

| Dia | O quê | Onde nasce |
|---|---|---|
| 03/11 | Aporte de US$ 1.000.000,00 | passivo |
| 04/11 | Compra: 400 QQQ_US a 690,49; 3.000 BRAZIL_6625_105756CL2 a 98,85; 20.000 PIMCO_GIS_PGINC a 9,05999996; 100.000 GENERAL_ATLANTIC a 1,24448163 | gestão |
| 12/11 | Aporte de US$ 200.000,00 | passivo |
| 13/11 | Venda de 100 QQQ_US a 690,49 | gestão |
| 18/11 | Resgate de US$ 150.000,00 | passivo |
| 25/11 | Venda de 5.000 PIMCO_GIS_PGINC a 9,05999996 | gestão |
| 30/11 | Preços novos de fim de mês (já cadastrados na etapa 2) | |

- Compras e vendas usam o preço de 30/10, o que os dois sistemas enxergam no dia: a boleta não
  cria ganho nem perda.
- Liquidação no mesmo dia. Financeiro = quantidade × preço, arredondado em centavos (a gestão
  confere assim). Por isso o PL de 04/11 fica 0,0022 acima do aporte: Pimco vale 181.199,9992 e
  foi pago 181.200,00; General Atlantic vale 124.448,163 e foi pago 124.448,16.

## Etapa 4: rodar novembro na gestão, com o passivo

```bash
~/maud/glina/maud-glina-management/local-test/run-scenario.sh SEU_USUARIO
```

O que ele faz, dia a dia, de 03/11 a 30/11 (19 dias úteis; 02/11 e 20/11 são feriados nos dois
calendários):

1. abre o primeiro dia do roteiro na gestão (só na primeira vez);
2. no passivo, cria e liquida os aportes e resgates da Glina do dia, **com o relógio parado no
   dia** (comando `scenario_capital_movements`). A liquidação entrega à gestão pelo outbox, como
   em produção;
3. na gestão (comando `scenario_day close`), espera até 120 s esses aportes e resgates chegarem,
   lança as compras e vendas do dia e fecha e processa o dia, como o menu de Processamento.

Pode ser interrompido e rodado de novo: continua do dia aberto, sem duplicar boleta nem operação.
Relógio parado só existe neste teste; em produção os dias passam de verdade. Por isso as operações
do passivo não são feitas pelo Insomnia.

Saída esperada (trecho; uma linha por dia):

```
2026-11-03 CONTRIBUTION 1000000.00 liquidado: 10000.00000000 cotas a 100.000000000000 (preço de 2026-11-03, padrão)
2026-11-03 fechado: PL 1000000.00 | cotas 10000.00000000 | cota 100.00000000 | aportes/resgates 1 | boletas novas 0
2026-11-04 fechado: PL 1000000.00 | cotas 10000.00000000 | cota 100.00000022 | aportes/resgates 0 | boletas novas 4 | avisos: 4
...
2026-11-12 CONTRIBUTION 200000.00 liquidado: 1999.99999560 cotas a 100.000000220000 (preço de 2026-11-12)
...
2026-11-18 REDEMPTION 150000.00 liquidado: 1499.99999670 cotas a 100.000000220000 (preço de 2026-11-18)
...
2026-11-30 fechado: PL 1052862.98 | cotas 10499.99999890 | cota 100.27266444 | aportes/resgates 0 | boletas novas 0
Roteiro concluído até 2026-11-30.
```

- `avisos: 4` de 04/11 a 27/11: os quatro ativos usam o preço de 30/10 (não há preço diário).
- O passivo usa o preço do dia que a gestão informa (o fechamento de D-1); no primeiro dia, o
  padrão 100. As cotas emitidas no passivo (10.499,9999989 em 30/11) são as mesmas da gestão.
- Conferência do PL de 30/11: QQQ 300 × 658,15 = 197.445,00; Brazil 3.000 × 99,206 = 297.618,00;
  Pimco 15.000 × 9,0200001 = 135.300,0015; General Atlantic 100.000 × 1,35801145 = 135.801,145;
  caixa 286.698,83 (285.954,84 mais o dividendo: 15.000 × 0,04959991 = 743,99). Total
  1.052.862,9765.

## Etapa 5: a mesma carteira no mcore

Os ativos, os preços e os eventos já existem no mcore. Falta só a carteira. **Quem roda o SQL é uma
pessoa.** Hoje ela é criada no mcore de produção e apagada depois do teste.

1. Rode [`mcore/create-wallet.sql`](mcore/create-wallet.sql) no banco do mcore. Cria a carteira
   `TESTE_GLINA_NOV2026`, a conta e as 9 boletas do roteiro, tudo numa transação; no fim lista as 9
   boletas. Se a carteira já existir ou faltar algum ativo, dá erro e não grava nada.
2. No mcore, menu **Processamento** (`/wallet_page/unified-processing/`): processe **só** a
   `TESTE_GLINA_NOV2026`. As datas já estão no cadastro (03/11 a 30/11).
3. Depois da comparação, rode [`mcore/delete-wallet.sql`](mcore/delete-wallet.sql). Apaga a carteira
   e o que o processamento gerou.

Ela nasce com taxa zero, para a comparação da etapa 6. A taxa entra só na etapa 7.

A carteira fica **ativa** (a tela só lista ativas). Enquanto ela existir, não a inclua em envio ao
portal do cliente.

## Etapa 6: comparação em Excel

```bash
cd ~/maud/glina/maud-glina-management/local-test && ../.venv/bin/python compare.py --mcore-env ~/maud/mcore/.env
```

`--mcore-env` é o arquivo com o acesso ao banco do mcore (`DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER`,
`DB_PASSWORD`). O script só lê, com a sessão em modo somente leitura. Grava
`local-test/output/gestao-x-mcore-<produto>.xlsx` (fora do git), com as abas:

| Aba | O que mostra |
|---|---|
| Resumo | PL, cota e retorno do período nos dois, de onde vem a diferença e o resultado por ativo |
| Dia a dia | PL, cota, retorno do dia e acumulado nos dois, e quanto da diferença vem de eventos e de custo |
| Custos | custo de cada dia por prestador na gestão e o total do mcore |
| Posições | quantidade, preço, data do preço e valor de cada ativo e do caixa, por dia |
| Boletas | as boletas dos dois, lado a lado |
| Passivo | aportes, resgates e cotas do passivo contra os da gestão |

Linha laranja = diferença sem explicação; amarela = diferença explicada por eventos ou custo. Saída
esperada, com a carteira do mcore ainda sem taxa:

```
Produto 202611999901 x carteira TESTE_GLINA_NOV2026
Dias comparados: 19
  com alguma diferença:  nenhum
  sem explicação:        nenhum
PL final gestão: 1,052,862.9765 | retorno 0.2727%
PL final mcore: 1,052,862.9765 | retorno 0.2727%
Diferença no PL final (mcore - gestão): 0.0000
  por dividendos/eventos:                0.0000
  por custo:                             0.0000
  sem explicação:                        0.0000
Passivo x gestão: igual
```

**Se a diferença for de 743,99 por dividendos/eventos**, a gestão foi processada antes de o evento
estar cadastrado. Reprocesse a apólice a partir de 27/11/2026 no menu Processamento.

**Regra diferente:** aporte e resgate usam a cota do próprio dia no mcore e a de D-1 na gestão. Sem
custo dá o mesmo valor, porque nenhum preço muda em 12/11 e 18/11; com custo (etapa 7) a quantidade
de cotas muda um pouco.

### Ver nas telas

Não há tela que junte os dois sistemas; cada um mostra o seu lado:

| O quê | Gestão local (`http://127.0.0.1:18080`) | mcore |
|---|---|---|
| PL, cota e retorno por dia | Análise > Métricas | Resumo de Carteiras (`/wallet_page/summary/`) |
| Retorno do período | Análise > Métricas | Retornos / Infos Carteiras (`/wallet-returns/`) |
| Posição de um dia | Análise > Posições | Posição (`/closed_position_page/list/`) |
| Movimentos | Análise > Extrato | boletas da carteira |

Na gestão, escolha a apólice `AP-202611999901` e o período de 03/11/2026 a 30/11/2026.

## Etapa 7: os dois testes de custo

O mesmo roteiro, com custo. Cada teste é um produto do `seed.json`; no mcore é a mesma carteira, com
taxa de 0,6% ao ano.

| Teste | Produto na gestão | Maud | Seguradora | Custodiante | mcore |
|---|---|---|---|---|---|
| 1 | `202611999902` | 0,6% | 0% | 0% | 0,6% |
| 2 | `202611999903` | 0,2% | 0,2% | 0,2% | 0,6% |

Todos exponenciais, base 252, como o mcore.

1. Faça antes a comparação da etapa 6: ela precisa da carteira do mcore sem taxa.
2. Rode novembro nos dois produtos:

```bash
~/maud/glina/maud-glina-management/local-test/run-scenario.sh SEU_USUARIO 202611999902
```

```bash
~/maud/glina/maud-glina-management/local-test/run-scenario.sh SEU_USUARIO 202611999903
```

3. No mcore, uma pessoa roda [`mcore/set-fee.sql`](mcore/set-fee.sql). Ele coloca a taxa na carteira
   `TESTE_GLINA_NOV2026` e volta a data de processamento para 03/11. Depois processe **só** essa
   carteira, como na etapa 5.
4. Compare cada um:

```bash
cd ~/maud/glina/maud-glina-management/local-test && ../.venv/bin/python compare.py --mcore-env ~/maud/mcore/.env --product 202611999902
```

```bash
cd ~/maud/glina/maud-glina-management/local-test && ../.venv/bin/python compare.py --mcore-env ~/maud/mcore/.env --product 202611999903
```

Resultado esperado em 30/11, sempre com `sem explicação: 0.0000`:

| | Custo no mês (US$) | PL (US$) | Retorno |
|---|---|---|---|
| mcore, 0,6% | 479,4875 | 1.052.383,4890 | 0,2274% |
| Teste 1: 0,6% só Maud | 454,5047 | 1.052.408,4718 | 0,2300% |
| Teste 2: 0,2% + 0,2% + 0,2% | 455,4382 | 1.052.407,5383 | 0,2299% |

**Por que não é idêntico.** O mcore cobra cada dia sobre o PL do próprio dia, desde o primeiro. A
gestão cobra sobre o PL do dia anterior, e o primeiro dia não tem custo
([ADR 0018](../docs/adr/0018-daily-cost-accrual-and-monthly-payable.md)). No teste 1 os valores são
os mesmos, um dia útil depois: a diferença de US$ 24,98 é o custo do último dia no mcore.

**Por que o teste 2 custa US$ 0,93 a mais que o teste 1.** A taxa é composta: três taxas de 0,2%
por dia somam um pouco mais que uma de 0,6%. Além disso, o custodiante cobra sobre o patrimônio da
conta, que não desconta os custos ainda não pagos; os outros dois cobram sobre o PL.

**Passivo x gestão sai `DIFERENTE` nos dois testes**, por arredondamento: até 0,00000001 cota por
movimento, com os valores em dinheiro iguais. O passivo corta a quantidade de cotas em 8 casas; a
gestão recalcula a quantidade com 12 casas e arredonda. Sem custo não aparece, porque a conta dá
exata. Está em aberto qual regra vale para os dois.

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
