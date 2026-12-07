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


def append_record(record: dict) -> str:
    """Adiciona o registro na aba correta e devolve o nome da aba.

    Função bloqueante: chame com asyncio.to_thread.
    Ordem das colunas:
      Saídas:   Descrição | Data | Valor | Categoria | Modo de pagamento
      Entradas: Descrição | Data | Valor | Fonte
    """
    if record["tipo"] == "saida":
        title = SHEET_SAIDAS
        row = [
            record["descricao"],
            record["data"],
            record["valor"],
            record["categoria"],
            record["pagamento"],
        ]
    else:
        title = SHEET_ENTRADAS
        row = [
            record["descricao"],
            record["data"],
            record["valor"],
            record["fonte"],
        ]
    ws = _worksheet(title)
    ws.append_row(row, value_input_option="USER_ENTERED", table_range="A1")
    return ws.title