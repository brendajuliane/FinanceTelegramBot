"""Categorização da mensagem via OpenRouter (modelos gratuitos)."""
import json
import logging
import re
from datetime import timedelta

from openai import AsyncOpenAI

from config import (
    CATEGORIAS_SAIDA_DESC,
    FONTES_ENTRADA,
    MODOS_PAGAMENTO,
    OPENROUTER_API_KEY,
    OPENROUTER_MODELS,
)
from models import normalize_record, today

log = logging.getLogger(__name__)

_client = AsyncOpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=OPENROUTER_API_KEY,
)


def _system_prompt() -> str:
    hoje = today()
    ontem = hoje - timedelta(days=1)
    categorias = "\n".join(f"- {k}: {v}" for k, v in CATEGORIAS_SAIDA_DESC.items())
    return f"""Você extrai lançamentos financeiros de mensagens em português.
Responda APENAS com um objeto JSON, sem markdown e sem texto extra.

Primeiro defina "tipo": "saida" (gasto/pagamento) ou "entrada" (dinheiro recebido).

Formato para SAÍDA:
{{"tipo":"saida","descricao":"texto curto","data":"AAAA-MM-DD","valor":número,"categoria":"...","pagamento":"...","parcelas":inteiro ou null}}

Formato para ENTRADA:
{{"tipo":"entrada","descricao":"texto curto","data":"AAAA-MM-DD","valor":número,"fonte":"..."}}

Categorias de saída (use exatamente um destes nomes):
{categorias}

Modos de pagamento (saída): {", ".join(MODOS_PAGAMENTO)}. Se a mensagem não citar nenhum deles (ex.: pix, dinheiro) ou não citar forma de pagamento, use null.
Fontes de entrada: {", ".join(FONTES_ENTRADA)}. Se não der para saber, use null.

Regras:
- "parcelas" só se o pagamento for Crédito e a mensagem citar parcelamento (ex.: "em 3x", "parcelei em 5"); caso contrário null.
- "valor" é SEMPRE o total da compra, nunca o valor de cada parcela.
- Hoje é {hoje.isoformat()} e ontem foi {ontem.isoformat()}. Se a data não for citada, use hoje.
- "valor" é número positivo com ponto decimal; se não houver valor, use null. Nunca invente valores.
- Se nenhuma categoria se encaixar, use "Outro".
- "descricao" é curta e sem o valor (ex.: "Almoço", "Uber para o trabalho", "Salário de dezembro").

Exemplos:
"paguei 45,90 de almoço no débito ontem" ->
{{"tipo":"saida","descricao":"Almoço","data":"{ontem.isoformat()}","valor":45.9,"categoria":"Alimentação","pagamento":"Débito","parcelas":null}}
"dízimo 300 no crédito" ->
{{"tipo":"saida","descricao":"Dízimo","data":"{hoje.isoformat()}","valor":300,"categoria":"Dízimo","pagamento":"Crédito","parcelas":null}}
"calça jeans 300 em 3x no crédito" ->
{{"tipo":"saida","descricao":"Calça jeans","data":"{hoje.isoformat()}","valor":300,"categoria":"Cuidado pessoal","pagamento":"Crédito","parcelas":3}}
"recebi 3500 de salário" ->
{{"tipo":"entrada","descricao":"Salário","data":"{hoje.isoformat()}","valor":3500,"fonte":"Salário"}}"""


def _extract_json(content: str) -> dict:
    content = re.sub(r"<think>.*?</think>", "", content, flags=re.S)
    start, end = content.find("{"), content.rfind("}")
    if start == -1 or end <= start:
        raise ValueError(f"Resposta sem JSON: {content[:200]!r}")
    return json.loads(content[start : end + 1])


async def categorize(text: str) -> dict:
    """Tenta cada modelo configurado até um responder com JSON válido."""
    last_error: Exception | None = None
    for model in OPENROUTER_MODELS:
        try:
            resp = await _client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": _system_prompt()},
                    {"role": "user", "content": text},
                ],
                temperature=0,
                max_tokens=400,
                timeout=45,
            )
            content = resp.choices[0].message.content or ""
            return normalize_record(_extract_json(content))
        except Exception as e:  # modelo indisponível, limite, JSON ruim...
            log.warning("Modelo %s falhou: %s", model, e)
            last_error = e
    raise RuntimeError("Todos os modelos falharam") from last_error