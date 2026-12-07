"""Gravação no Google Sheets (abas "Saídas" e "Entradas") via conta de serviço."""
from functools import lru_cache

import gspread

from config import (
    GOOGLE_CREDENTIALS_FILE,
    SHEET_ENTRADAS,
    SHEET_SAIDAS,
    SPREADSHEET_ID,
)


@lru_cache(maxsize=1)
def _spreadsheet() -> gspread.Spreadsheet:
    gc = gspread.service_account(filename=GOOGLE_CREDENTIALS_FILE)
    return gc.open_by_key(SPREADSHEET_ID)


@lru_cache(maxsize=2)
def _worksheet(title: str) -> gspread.Worksheet:
    return _spreadsheet().worksheet(title)


def _row(record: dict) -> list:
    """Linha na ordem das colunas.

    Saídas:   Descrição | Data | Valor | Categoria | Modo de pagamento
    Entradas: Descrição | Data | Valor | Fonte
    """
    base = [record["descricao"], record["data"], record["valor"]]
    if record["tipo"] == "saida":
        return base + [record["categoria"], record["pagamento"]]
    return base + [record["fonte"]]


def append_records(records: list[dict]) -> str:
    """Adiciona os registros (todos do mesmo tipo) de uma só vez e devolve o nome da aba.

    Função bloqueante: chame com asyncio.to_thread.
    """
    title = SHEET_SAIDAS if records[0]["tipo"] == "saida" else SHEET_ENTRADAS
    ws = _worksheet(title)
    ws.append_rows(
        [_row(r) for r in records], value_input_option="USER_ENTERED", table_range="A1"
    )
    return ws.title
