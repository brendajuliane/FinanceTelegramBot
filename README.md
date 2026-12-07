# Assistente financeiro no Telegram

Fluxo: mensagem no Telegram → IA (OpenRouter, modelo gratuito) gera o JSON → card de confirmação
(✅ Confirmar / ✏️ Editar / ❌ Cancelar) → linha adicionada no Google Sheets.

## Estrutura
- `bot.py` – handlers do Telegram (card, botões, edição de campos)
- `ai.py` – chamada ao OpenRouter, com fallback entre modelos
- `models.py` – validação/normalização do registro (valor, data, categoria...)
- `sheets.py` – gravação no Google Sheets (gspread), nas abas Saídas e Entradas
- `config.py` – variáveis de ambiente e listas de categorias, modos de pagamento e fontes

## Configuração
1. **Telegram**: fale com o `@BotFather`, rode `/newbot` e copie o token. Descubra seu ID com o `@userinfobot`.
2. **OpenRouter**: crie uma chave em https://openrouter.ai/keys e escolha modelos com sufixo `:free`
   em https://openrouter.ai/models?max_price=0 (a lista muda com frequência; ajuste `OPENROUTER_MODELS`).
3. **Google Sheets**:
   - No Google Cloud Console, crie um projeto e ative a **Google Sheets API** e a **Google Drive API**.
   - Crie uma **Service Account**, gere uma chave JSON e salve como `credentials.json` nesta pasta.
   - Crie a planilha e **compartilhe com o e-mail da service account** (perfil Editor).
   - Copie o ID da planilha (trecho entre `/d/` e `/edit` na URL) para `SPREADSHEET_ID`.
4. Copie `.env.example` para `.env` e preencha.

## Rodar
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python src/bot.py
```

## Planilha
O bot **não cria nem altera** abas/cabeçalhos; elas devem existir com estas colunas, nesta ordem:

| Aba | Colunas |
|---|---|
| `Saídas` | Descrição, Data, Valor, Categoria, Modo de pagamento |
| `Entradas` | Descrição, Data, Valor, Fonte |

- Categorias (Saídas): Transporte, Alimentação, Moradia, Lazer, Cuidado pessoal, Outro, Dízimo, Oferta
- Modo de pagamento: Crédito, Débito, VR
- Fontes (Entradas): Salário, Freelance, VR

Para mudar essas listas, edite `config.py` (os nomes devem ser idênticos aos da planilha).
A data é gravada como `AAAA-MM-DD` e o Sheets a reconhece como data; formate a coluna como Data para exibir `dd/mm/aaaa`.

## Notas
- Pendências ficam em memória: se o bot reiniciar, cards antigos mostram "expirou".
- Modelos gratuitos têm limite de requisições e podem falhar; por isso `OPENROUTER_MODELS` aceita vários.
- `ALLOWED_USER_IDS` restringe o uso só a você — mantenha preenchido.