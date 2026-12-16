# Ambiente de teste local (gestão + passivo)

Gestão e passivo rodando juntos na sua máquina, na mesma rede, com bancos e Redis próprios.
Serve para montar uma apólice do zero, processar dia a dia e conferir com o mcore.

**Roteiro completo do teste (gestão x mcore), passo a passo: [PROCESSING-TEST.md](PROCESSING-TEST.md).**

- **Mesmas imagens e mesmas variáveis de produção.** Só os endereços mudam (aqui os apps se
  chamam pelo nome do container; no maud-server, pelo IP do NetBird).
- **Zerar é apagar o projeto inteiro** (`./reset.sh`), nunca `DROP` num banco de alguém. Nada
  aqui toca os containers do dia a dia nem os do maud-server.
- APIs só em `127.0.0.1`: gestão **18080**, passivo **18001**. Bancos só em `127.0.0.1`
  (gestão **15435**, passivo **15434**) para você consultar.

## 1. Migrations (uma vez, e de novo quando algum model mudar)

Migration não vai para o git (ADR 0009): cada máquina gera as suas. O `./up.sh` para e avisa se
faltar alguma; o build da imagem também. Gere nos dois repositórios:

```bash
cd ~/maud/glina/maud-glina-management && POSTGRES_HOST=/nonexistent DJANGO_DEBUG=true .venv/bin/python manage.py makemigrations
```

```bash
cd ~/maud/glina/maud-glina-shareholder && POSTGRES_HOST=/nonexistent DJANGO_DEBUG=true .venv/bin/python manage.py makemigrations
```

(`POSTGRES_HOST=/nonexistent` faz o comando desistir do banco na hora, em vez de esperar: ele só lê os models.)

## 2. Subir

```bash
~/maud/glina/maud-glina-management/local-test/up.sh
```

Na primeira vez ele:
1. cria `management.env`, `shareholder.env` e `.env` a partir dos `*.env.example`, com senhas e
   chaves aleatórias (nunca aparecem na tela; ficam fora do git e fora da imagem);
2. sobe a gestão (o container `management-migrate` aplica as migrations no banco novo);
3. cria na gestão o cliente de API `shareholder`, com **leitura e escrita**, e grava a chave em
   `shareholder.env` (o passivo precisa de escrita para entregar aporte e resgate);
4. sobe o passivo.

Rodar de novo não apaga nada: só reconstrói o que mudou.

## 3. Login nas telas da gestão

```bash
cd ~/maud/glina/maud-glina-management/local-test && docker compose exec management-api python manage.py createsuperuser
```

## 4. Cadastro básico (moedas, empresas, produto pronto para operar)

O arquivo vai pela entrada padrão (a pasta `local-test/` não entra na imagem). Troque `<usuário>`
pelo login criado no passo 3; ele fica no histórico dos cadastros. Primeiro só para ver:

```bash
cd ~/maud/glina/maud-glina-management/local-test && docker compose exec -T management-api python manage.py seed_environment --file /dev/stdin --actor <usuário> < seed.json
```

Depois, para gravar, o mesmo comando com `--apply` no fim. Rodar de novo não duplica nada: só
cria o que falta e nunca altera o que existe (diferenças aparecem no relatório).

Em produção é o mesmo comando, com o arquivo de produção (seguradora e custodiante reais), que
fica no servidor e não vai para o git.

## Zerar tudo e começar de novo

```bash
~/maud/glina/maud-glina-management/local-test/reset.sh
```

Pede para digitar `APAGAR`, apaga os bancos, o Redis e os arquivos **só deste projeto**
(`glina-local-test`) e sobe de novo.

## Em produção (maud-server) é igual, com três diferenças

| | Local | Produção |
|---|---|---|
| Onde ficam as variáveis | `local-test/*.env` | `.env` de cada app |
| Gestão → passivo | `http://shareholder-api:8000` | `http://100.69.103.118:8001` |
| Passivo → gestão | `http://management-api:8080` | `http://100.69.103.118:8080` |

A chave que o passivo usa na gestão (`MANAGEMENT_API_KEY`) precisa ser de um cliente criado com
`create_api_client ... --scope read --scope write`. Uma chave do `MAUD_API_KEYS` da gestão só lê:
a entrega de aporte e resgate leva `403` e fica tentando de novo no outbox do passivo.
