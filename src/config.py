import os

from dotenv import load_dotenv

load_dotenv()

TELEGRAM_TOKEN = os.environ["TELEGRAM_TOKEN"]
OPENROUTER_API_KEY = os.environ["OPENROUTER_API_KEY"]
OPENROUTER_MODELS = [
    m.strip()
    for m in os.getenv(
        "OPENROUTER_MODELS", "meta-llama/llama-3.3-70b-instruct:free"
    ).split(",")
    if m.strip()
]

GOOGLE_CREDENTIALS_FILE = os.getenv("GOOGLE_CREDENTIALS_FILE", "credentials.json")
SPREADSHEET_ID = os.environ["SPREADSHEET_ID"]
SHEET_SAIDAS = os.getenv("SHEET_SAIDAS", "Saídas")
SHEET_ENTRADAS = os.getenv("SHEET_ENTRADAS", "Entradas")

ALLOWED_USER_IDS = {
    int(x) for x in os.getenv("ALLOWED_USER_IDS", "").split(",") if x.strip()
}

TIMEZONE = "America/Sao_Paulo"

# Os valores abaixo devem ser IDÊNTICOS aos da planilha (inclusive acentos),
# especialmente se as colunas tiverem validação de dados (dropdown).
CATEGORIAS_SAIDA_DESC = {
    "Transporte": "Uber, 99, Bilhete único, Táxi, Metrô, Ônibus e etc.",
    "Alimentação": "Mercado, doces, salgados, restaurantes e etc.",
    "Moradia": "Aluguel, luz, água, reforma, móveis, eletrodomésticos e etc.",
    "Lazer": "Cinema, passeios, viagens e etc.",
    "Cuidado pessoal": "Roupas, produtos para cabelo e corpo no geral, remédios, saúde e etc.",
    "Outro": "Presentes, empréstimos, gastos com pet, doações e etc.",
    "Dízimo": "Dízimo para a igreja",
    "Oferta": "Oferta para a igreja",
}
CATEGORIAS_SAIDA = list(CATEGORIAS_SAIDA_DESC)
MODOS_PAGAMENTO = ["Crédito", "Débito", "VR"]
FONTES_ENTRADA = ["Salário", "Freelance", "VR"]