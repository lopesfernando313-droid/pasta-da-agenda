# Agenda integrada a um GPT personalizado

Este protótipo fornece uma API própria com armazenamento SQLite. Um GPT personalizado chama a API por meio de uma Action para criar, consultar, alterar e excluir compromissos. Ele não sincroniza com Google Calendar ou Outlook.

## Executar localmente

Requer Python 3.10 ou superior.

No PowerShell, nesta pasta:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:SCHEDULE_API_TOKEN = "gere-um-token-longo-e-aleatorio"
uvicorn app:app --reload
```

O banco `agenda.db` é criado automaticamente. Para escolher outro caminho, defina `SCHEDULE_DB_PATH` antes de iniciar o servidor.

Execute os testes com:

```powershell
pytest -q
```

## Conectar ao GPT

1. Publique a API em um serviço acessível pela internet com HTTPS. O servidor local não pode ser chamado pelo GPT.
2. Defina `SCHEDULE_API_TOKEN` como uma variável secreta no serviço publicado. Use um token aleatório longo; não o coloque no código nem compartilhe em conversas.
3. No arquivo `openapi.yaml`, substitua `https://SEU-DOMINIO` pela URL HTTPS pública da API.
4. No editor de GPTs do ChatGPT, crie/edite um GPT e adicione uma Action importando o conteúdo de `openapi.yaml`.
5. Configure a autenticação da Action como **API Key**, no modo **Bearer**, com o mesmo token configurado no servidor.
6. Nas instruções do GPT, diga para perguntar antes de criar, alterar ou excluir eventos e para confirmar fuso horário quando não estiver claro.
7. Teste as quatro ações no editor antes de usar a agenda.

## Comportamento e limites

- Datas devem incluir o fuso horário (por exemplo, `2026-12-29T14:00:00-03:00`). A API armazena em UTC e devolve timestamps com fuso.
- A listagem filtra pelo horário de início do evento; retorna até 100 eventos.
- SQLite serve para um protótipo em uma única instância. Para uso contínuo, configure armazenamento persistente e backups no provedor de hospedagem; para várias instâncias, migre para um banco compartilhado.
- A API guarda os dados no servidor que você escolher. Proteja o token e revise a política de privacidade/armazenamento desse provedor antes de adicionar compromissos sensíveis.
- Este starter kit ainda não foi publicado e não está conectado à sua conta do ChatGPT.
