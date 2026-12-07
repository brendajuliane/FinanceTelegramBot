"""Normalização e validação do registro financeiro (Saídas / Entradas)."""
import re
import unicodedata
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from config import CATEGORIAS_SAIDA, FONTES_ENTRADA, MODOS_PAGAMENTO, TIMEZONE

TIPOS = ("saida", "entrada")
TIPO_LABELS = {"saida": "Saída", "entrada": "Entrada"}

FIELD_LABELS = {
    "tipo": "Tipo",
    "descricao": "Descrição",
    "valor": "Valor",
    "data": "Data",
    "categoria": "Categoria",
    "pagamento": "Pagamento",
    "fonte": "Fonte",
}

# Campos exibidos/editáveis para cada tipo (na ordem das colunas da planilha)
FIELDS_BY_TIPO = {
    "saida": ["tipo", "descricao", "valor", "data", "categoria", "pagamento"],
    "entrada": ["tipo", "descricao", "valor", "data", "fonte"],
}

# Campos obrigatórios para gravar
REQUIRED_BY_TIPO = {
    "saida": ["descricao", "valor", "categoria", "pagamento"],
    "entrada": ["descricao", "valor", "fonte"],
}

# Campos escolhidos por botão
CHOICES = {
    "tipo": list(TIPOS),
    "categoria": CATEGORIAS_SAIDA,
    "pagamento": MODOS_PAGAMENTO,
    "fonte": FONTES_ENTRADA,
}

ALIASES = {
    "tipo": (("receita", "entrada"), ("despesa", "saida"), ("gasto", "saida")),
    "pagamento": (("cred", "Crédito"), ("deb", "Débito"), ("vale", "VR"), ("vr", "VR")),
    "fonte": (("sal", "Salário"), ("free", "Freelance"), ("vale", "VR"), ("vr", "VR")),
}

FIELD_HINTS = {
    "valor": "Ex.: 45,90",
    "data": "Ex.: 06/12/2026, 06/12, hoje ou ontem",
    "descricao": "Texto livre",
}


def today() -> date:
    return datetime.now(ZoneInfo(TIMEZONE)).date()


def _norm(s) -> str:
    s = unicodedata.normalize("NFD", str(s or "").strip().lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def parse_choice(v, options, aliases=()) -> str | None:
    s = _norm(v)
    if not s:
        return None
    for o in options:
        if _norm(o) == s:
            return o
    for key, target in aliases:
        if key in s:
            return target
    return None


def parse_valor(v) -> float | None:
    if v is None:
        return None
    if isinstance(v, (int, float)):
        n = float(v)
    else:
        s = re.sub(r"[^\d,.\-]", "", str(v))
        if not s:
            return None
        if "," in s:
            s = s.replace(".", "").replace(",", ".")
        elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", s):  # 1.500 -> 1500
            s = s.replace(".", "")
        try:
            n = float(s)
        except ValueError:
            return None
    n = abs(n)
    return round(n, 2) if n > 0 else None


def parse_data(v) -> str | None:
    if not v:
        return None
    s = str(v).strip().lower()
    if s == "hoje":
        return today().isoformat()
    if s == "ontem":
        return (today() - timedelta(days=1)).isoformat()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            pass
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})", s)
    if m:
        try:
            return date(today().year, int(m[2]), int(m[1])).isoformat()
        except ValueError:
            return None
    return None


def set_tipo(record: dict, tipo: str) -> None:
    record["tipo"] = tipo
    if tipo == "saida" and not record.get("categoria"):
        record["categoria"] = "Outro"


def normalize_record(raw: dict) -> dict:
    """Converte o JSON (possivelmente sujo) da IA em um registro válido."""
    tipo = parse_choice(raw.get("tipo"), TIPOS, ALIASES["tipo"]) or "saida"
    record = {
        "tipo": tipo,
        "descricao": str(raw.get("descricao") or "").strip(),
        "data": parse_data(raw.get("data")) or today().isoformat(),
        "valor": parse_valor(raw.get("valor")),
        "categoria": None,
        "pagamento": None,
        "fonte": None,
    }
    if tipo == "saida":
        record["categoria"] = (
            parse_choice(raw.get("categoria"), CATEGORIAS_SAIDA) or "Outro"
        )
        record["pagamento"] = parse_choice(
            raw.get("pagamento"), MODOS_PAGAMENTO, ALIASES["pagamento"]
        )
    else:
        record["fonte"] = parse_choice(raw.get("fonte"), FONTES_ENTRADA, ALIASES["fonte"])
    return record


def missing_fields(record: dict) -> list[str]:
    """Rótulos dos campos obrigatórios ainda vazios."""
    return [
        FIELD_LABELS[f]
        for f in REQUIRED_BY_TIPO[record["tipo"]]
        if not record.get(f)
    ]


def set_field(record: dict, field: str, text: str) -> bool:
    """Aplica uma edição manual. Retorna False se o valor for inválido."""
    text = str(text).strip()
    if field == "valor":
        v = parse_valor(text)
        if v is None:
            return False
        record["valor"] = v
    elif field == "data":
        d = parse_data(text)
        if d is None:
            return False
        record["data"] = d
    elif field == "descricao":
        if not text:
            return False
        record["descricao"] = text
    elif field in CHOICES:
        v = parse_choice(text, CHOICES[field], ALIASES.get(field, ()))
        if v is None:
            return False
        if field == "tipo":
            set_tipo(record, v)
        else:
            record[field] = v
    else:
        return False
    return True