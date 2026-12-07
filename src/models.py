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
    "parcelas": "Parcelas",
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
    "parcelas": "Ex.: 3 (de 1 a 24)",
}

MAX_PARCELAS = 24
DIA_VENCIMENTO = 18
DIA_CORTE = 15  # a partir deste dia, a 1ª parcela vai para o mês seguinte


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


def parse_parcelas(v) -> int | None:
    """Número de parcelas (1..24) a partir de int, float inteiro ou texto ("3x")."""
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, float):
        n = int(v) if v.is_integer() else None
    elif isinstance(v, int):
        n = v
    else:
        m = re.search(r"\d+", str(v))
        n = int(m[0]) if m else None
    return n if n is not None and 1 <= n <= MAX_PARCELAS else None


def _is_credito(record: dict) -> bool:
    return record.get("tipo") == "saida" and record.get("pagamento") == "Crédito"


def _add_months(d: date, k: int) -> date:
    idx = d.year * 12 + (d.month - 1) + k
    return date(idx // 12, idx % 12 + 1, d.day)


def primeira_parcela(hoje: date) -> date:
    """Dia 18 deste mês se hoje < dia 15; senão, dia 18 do mês seguinte."""
    base = date(hoje.year, hoje.month, DIA_VENCIMENTO)
    return base if hoje.day < DIA_CORTE else _add_months(base, 1)


def expand_parcelas(record: dict, hoje: date | None = None) -> list[dict]:
    """Expande uma saída no crédito em N registros (um por parcela)."""
    if not _is_credito(record):
        return [record]
    n = record.get("parcelas") or 1
    primeira = primeira_parcela(hoje or today())
    cents = round(record["valor"] * 100)
    base = cents // n
    rows = []
    for i in range(n):
        c = base if i < n - 1 else cents - base * (n - 1)
        rows.append(
            {
                **record,
                "descricao": f"{record['descricao']} (parcela {i + 1})" if n > 1 else record["descricao"],
                "data": _add_months(primeira, i).isoformat(),
                "valor": c / 100,
            }
        )
    return rows


def fields_for(record: dict) -> list[str]:
    """Campos editáveis; no crédito a data é calculada, então sai e entra Parcelas."""
    if _is_credito(record):
        return ["tipo", "descricao", "valor", "categoria", "pagamento", "parcelas"]
    return FIELDS_BY_TIPO[record["tipo"]]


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
        "parcelas": parse_parcelas(raw.get("parcelas")) if tipo == "saida" else None,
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
    missing = [
        FIELD_LABELS[f]
        for f in REQUIRED_BY_TIPO[record["tipo"]]
        if not record.get(f)
    ]
    n = record.get("parcelas") or 1
    if _is_credito(record) and record.get("valor") and round(record["valor"] * 100) < n:
        missing.append(FIELD_LABELS["parcelas"])  # centavos insuficientes
    return missing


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
    elif field == "parcelas":
        n = parse_parcelas(text)
        if n is None:
            return False
        record["parcelas"] = n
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