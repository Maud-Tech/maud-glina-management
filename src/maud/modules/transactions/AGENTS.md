# transactions: boletas da apólice

Responsável por: movimentos de ativos e caixa das apólices, incluindo compra, venda,
transferência, aporte e resgate, e pela única linha de estado corrente do processamento.

Não faz: posição diária, fechamento econômico, custos, clientes ou negociação secundária de cotas.

Depende de `products` para a apólice, `accounts` para as contas e `assets` para os ativos.
`positions` poderá consumir as pernas pela fachada `api.py`.

## Invariantes
- Toda boleta pertence a uma apólice; todas as contas de suas pernas pertencem a ela.
- Caixa é um `CashAsset`, nunca ativo nulo.
- Compra e venda têm uma perna de ativo e uma de caixa; transferência tem o mesmo ativo em contas
  diferentes e quantidades opostas.
- Aporte e resgate são tipos da boleta: uma perna de caixa e `policy_share_quantity` positiva; o
  tipo define se caixa e cotas aumentam ou diminuem.
- Uma única `PolicyProcessingState` por apólice segue `OPEN X → CLOSED X → OPEN X+1`.
- Boleta só é criada ou editada com processamento aberto e data igual ou posterior ao dia corrente.
- Boletas são editadas diretamente nesta fase; não há tabela de revisão.
- Escritas externas são idempotentes e publicam evento no outbox.

## Fachada
- `posted_legs_through`: pernas liquidadas até uma data para o futuro processamento de posições.

## Slices
- `create_ticket`: registra boleta e pernas.
- `update_ticket`: edita diretamente uma boleta ainda aberta.
- `list_tickets`: lista e filtra boletas.
- `get_ticket`: consulta uma boleta com suas pernas.
- `change_processing_state`: abre ou fecha o dia corrente da apólice.

## Telas
- `/transactions/`: seleciona a apólice, mostra o dia corrente, filtra as boletas e permite abrir
  ou fechar o processamento conforme a permissão.
- `/transactions/new/` e o detalhe da boleta: criam, consultam e editam pelo mesmo handler da API;
  dia fechado ou ausência da permissão de alteração deixa o formulário somente para leitura.

## domain/
- `ticket.py`: tipos, formatos e validações puras de boletas e transições do processamento.
