# 0011: Toda rota protegida e Swagger desde o começo

Status: aceito (30/11/2026)

## Contexto
Rota sem autenticação, mesmo esquecida, é uma porta aberta. E o contrato da API precisa estar
visível para o time desde a primeira rota, não no fim.

## Decisão
- **Toda rota da API exige chave** (`auth=ApiKey()` no `NinjaAPI`). Nenhuma rota com `auth=None`.
- **Toda tela exige login** (`login_required` na `page.py`).
- **Swagger desde já:** `/api/v1/docs` (tela) e `/api/v1/openapi.json` (schema), só com login de staff do admin. Para testar rota pela tela, o botão "Authorize" recebe a chave.
- Rota pública só com motivo escrito em `PUBLIC_ROUTES` (hoje: `health`, entrar, sair e as imagens da gestora).

## Consequências
- `tests/architecture/test_security.py` trava a regra: operação sem segurança, chamada sem chave que não volta 401, tela que abre sem login (GET e POST) e Swagger sem login.
- Tela ou rota nova entra no teste sozinha; não precisa lembrar de escrever teste de acesso.
- Swagger aberto ao público: descartado, mostraria o contrato inteiro para quem passasse.
