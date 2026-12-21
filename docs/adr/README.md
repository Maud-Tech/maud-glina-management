# ADRs: decisões registradas

Uma decisão por arquivo, numerada, **imutável**. Mudou de ideia? Novo ADR que "substitui o 000X", e o antigo ganha `Status: substituído por 000Y`.
Formato: Contexto → Decisão → Consequências. Curto. Comece copiando `0000-template.md`.

As decisões 0001–0007 vêm do boilerplate e valem para todo projeto criado a partir dele. Decisões do projeto começam em 0008.

| # | Decisão | Status |
|---|---|---|
| 0001 | Monolito modular com vertical slices e domínio puro | aceito |
| 0002 | Django 5 + Django Ninja | aceito |
| 0003 | Código em inglês, docs em português, glossário obrigatório | aceito |
| 0004 | Worker sem broker (advisory lock + agendador simples) | aceito |
| 0005 | Processo caseiro: main direta, checagem automática e diário | aceito |
| 0006 | Módulos de negócio em `modules/`, separados da infraestrutura | aceito |
| 0007 | Agentes de IA: AGENTS.md e .agents/ como fonte única (Claude e Codex) | aceito |
| 0008 | Este serviço é o app de gestão da arquitetura Glina e pode ser vendido sozinho | aceito |
| 0009 | Migrations fora do git; o agente nunca roda makemigrations nem migrate | aceito |
| 0010 | Telas no próprio app, em Django, com a identidade de cada gestora (white label) | aceito |
| 0011 | Toda rota protegida e Swagger desde o começo | aceito |
| 0012 | O products pergunta ao accounts se a apólice tem conta ativa e custo da seguradora | aceito |
| 0013 | Cadastro de produtos e apólices também pela API, com chave por cliente e escopo | aceito |
| 0014 | Cada papel de prestador fica num lugar; uma tela só para todos | aceito |
| 0015 | Inativar, encerrar ou expirar pergunta ao passivo o que está em aberto | aceito |
| 0016 | Reprocessamento substitui o único resultado diário | aceito |
| 0017 | Cache em Redis, invalidado por geração a cada gravação no banco | aceito |
| 0018 | Custos são apropriados diariamente e consolidados em obrigação mensal | aceito |
| 0019 | Conversão cambial usa o preço do ativo de caixa da moeda | substituído por 0020 |
| 0020 | BRL é a moeda-pivô da conversão cambial | aceito |
| 0021 | Câmbio e índices diários vêm de fontes públicas (BCB PTAX e FRED) | aceito |
| 0022 | Jobs com horário fixo usam o CronTrigger do APScheduler | aceito |
