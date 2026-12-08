# 0014: Cada papel de prestador fica num lugar; uma tela só para todos

Status: aceito (08/12/2026). Protótipo aprovado: `docs/ui/providers-by-place-preview.html`.

## Contexto
Os prestadores eram vinculados na aba Contas, na apólice ou em qualquer conta, e qualquer papel
cabia em qualquer lugar. O negócio não é assim: cada papel tem o seu lugar, e o modelo de custo
depende de onde ele está. Securitizadora, gestora e Glina são da apólice; o custodiante é da
conta. A equipe também quer uma tela só para ver e alterar todos.

## Decisão
- **O papel decide onde gravar** (`accounts/domain/placement.py`):
  - **Seguradora:** campo da apólice (`products`), alterada na tela da apólice.
  - **Securitizadora, gestora de recursos e estruturadora:** vínculo da apólice
    (`PolicyProvider`, tabela `accounts_policyprovider`), **um por papel**. Os papéis
    `SECURITIZER` e `STRUCTURER` são novos em `providers`; a gestora virou `ASSET_MANAGER`
    ("Gestora de recursos"), porque "gestora" no projeto é quem usa o app (glossário).
  - **Estruturadora** é a empresa dona da instalação (hoje, a Glina). O nome é do papel, não da
    empresa, para o app continuar vendável a outra gestora (ADR 0008). **Só um prestador ativo
    tem o papel** (`409 provider_structurer_taken` no cadastro de prestadores). Por isso ela não se
    escolhe: na apólice, só se define o custo dela.
  - **Administradora:** papel antigo, aceito como vínculo da apólice; a tela só mostra quando
    existe.
  - **Custodiante e corretora:** campos da conta, alterados na tela da conta.
  - **Conta não recebe vínculo.** A tabela de vínculos não tem mais a coluna da conta, e a rota
    de vincular na conta saiu.
  - Fora do lugar: `422 provider_role_wrong_place`. Papel já ocupado na apólice:
    `409 service_link_role_taken`.
- **Trocar (botão Alterar)** encerra o vínculo atual com a data de saída e vincula o novo no mesmo
  papel, numa transação (`replace_service_provider`; tela e `POST /service-links/{id}/replace`).
  Sem regra nova: chama as slices de vincular e desvincular.
- **Uma tela centralizadora, a aba "Prestadores e custos" do produto.** Mostra cada papel como um
  campo, com Adicionar ou Alterar e o custo de cada um. A linha da estruturadora já mostra a
  empresa dona e só tem "Cadastrar custo" (que vincula e segue para o custo). A tela não diz onde o dado mora; por baixo,
  cada papel vai para o seu lugar.
  - Seções: produto (seguradora e papéis da apólice) e uma por conta (custodiante e corretora).
  - Números: prestadores informados, custos cadastrados e custo fixo por mês por moeda.
  - A aba Contas deixa de ter o bloco de prestadores e aponta para a nova aba.

## Consequências
- O choices de `ServiceProvider.Role` mudou: a migration de `providers` é do humano (ADR 0009).
- Os dados de dev já respeitam a regra: não há papel repetido na apólice nem vínculo em conta.
  O custodiante que estava vinculado a uma apólice aparece na aba como linha extra, com Remover.
- O papel faltando aparece como aviso na aba, mas **não é pendência** da apólice. Ainda não sabemos
  se é obrigatório.
- **Em aberto** (`perguntas-da-sprint.md`, itens 10 a 15):
  - o assessor (por cliente ou por apólice);
  - se securitizadora, gestora e estruturadora são obrigatórias;
  - o futuro da administradora;
  - formas de custo além de mínimo, fixo e % (faixas, performance);
  - saída com data futura.
