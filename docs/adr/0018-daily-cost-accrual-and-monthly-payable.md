# 0018: Custos são apropriados diariamente e consolidados em obrigação mensal

Status: aceito (15/12/2026)

## Contexto
As tabelas contratuais de seguradora, gestora, custodiante e outros prestadores já eram
versionadas, mas não afetavam o patrimônio. O custo precisa reduzir a cota por competência sem
reduzir o caixa antes do pagamento. O MCore separa apropriação, obrigação e pagamento, porém usa
o patrimônio do próprio dia; para a Glina foi escolhida uma base anterior mais previsível.

## Decisão
- Cada dia útil apropria os custos usando o fechamento de D−1; o primeiro dia não tem custo.
- Custo da apólice usa seu PL de D−1; custo da conta usa o patrimônio dessa conta em D−1.
- Convenção linear: `base × taxa anual / base de dias`; exponencial:
  `base × ((1 + taxa anual)^(1/base de dias) − 1)`.
- Todos os prestadores usam a mesma base anterior; a ordem dos custos não altera o cálculo.
- A apropriação reduz PL e cota, mas não o caixa. No último útil do mês, o acumulado é substituído
  por uma obrigação, sem nova despesa.
- Cada apólice escolhe uma conta pagadora por moeda. A consolidação falha com causa explícita se
  ela não estiver configurada.
- Reprocessamento substitui apropriações e obrigações não pagas. Competência com pagamento é
  bloqueada até existir uma rotina explícita de ajuste.
- O pagamento integral é agendado pelo usuário em dia útil aberto e cria uma boleta interna de
  caixa. No processamento, caixa e obrigação diminuem pelo mesmo valor, sem nova despesa.
- Reabrir o dia do pagamento desfaz a baixa; ao processá-lo novamente, a mesma boleta a reaplica
  uma vez. Reprocessar a competência com pagamento agendado ou realizado é bloqueado.

## Consequências
- A memória diária guarda tabela, base, taxa, fator e componentes utilizados no cálculo.
- Alterar uma tabela por nova vigência não muda silenciosamente os dias anteriores.
- O pagamento é uma ação financeira separada, rastreável no extrato pelo prestador e competência.
- A primeira entrega não implementa conversão cambial de custos; moeda diferente da apólice
  continua exigindo a futura taxa de câmbio.
