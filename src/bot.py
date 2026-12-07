"""Assistente financeiro no Telegram: texto -> IA (JSON) -> confirmação -> Google Sheets."""
import asyncio
import html
import logging
import uuid
from functools import wraps

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.constants import ChatAction, ParseMode
from telegram.error import BadRequest
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from ai import categorize
from config import ALLOWED_USER_IDS, TELEGRAM_TOKEN
from models import (
    CHOICES,
    FIELD_HINTS,
    FIELD_LABELS,
    TIPO_LABELS,
    expand_parcelas,
    fields_for,
    missing_fields,
    primeira_parcela,
    set_field,
    today,
)
from sheets import append_records

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.INFO
)
log = logging.getLogger("bot")

MAX_PENDING = 20
OPTION_LABELS = {"saida": "🔴 Saída", "entrada": "🟢 Entrada"}
BUTTONS_PER_ROW = {"tipo": 2, "categoria": 2, "pagamento": 3, "fonte": 3}


# ----------------------------------------------------------------- helpers
def authorized(func):
    @wraps(func)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        user = update.effective_user
        if ALLOWED_USER_IDS and (not user or user.id not in ALLOWED_USER_IDS):
            log.warning("Acesso negado: %s", user.id if user else None)
            return
        return await func(update, context)

    return wrapper


def fmt_valor(v) -> str:
    if v is None:
        return "—"
    s = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def fmt_data(iso: str) -> str:
    y, m, d = iso.split("-")
    return f"{d}/{m}/{y}"


def card_text(r: dict, footer: str = "As informações estão corretas?") -> str:
    e = html.escape
    emoji = "🔴" if r["tipo"] == "saida" else "🟢"
    credito = r["tipo"] == "saida" and r["pagamento"] == "Crédito"
    data_line = (
        f"📅 1ª parcela: {primeira_parcela(today()).strftime('%d/%m/%Y')}"
        if credito
        else f"📅 Data: {fmt_data(r['data'])}"
    )
    lines = [
        f"{emoji} <b>{TIPO_LABELS[r['tipo']]}</b>",
        f"📝 Descrição: {e(r['descricao'] or '—')}",
        data_line,
        f"💰 Valor: <b>{fmt_valor(r['valor'])}</b>",
    ]
    if r["tipo"] == "saida":
        lines.append(f"🏷️ Categoria: {e(r['categoria'] or '—')}")
        lines.append(f"💳 Pagamento: {e(r['pagamento'] or '—')}")
        if credito:
            lines.append(f"🔢 Parcelas: {r.get('parcelas') or 1}x")
    else:
        lines.append(f"📥 Fonte: {e(r['fonte'] or '—')}")
    return "\n".join(lines) + f"\n\n{footer}"


def main_kb(pid: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✅ Confirmar", callback_data=f"ok:{pid}"),
                InlineKeyboardButton("✏️ Editar", callback_data=f"edit:{pid}"),
            ],
            [InlineKeyboardButton("❌ Cancelar", callback_data=f"cancel:{pid}")],
        ]
    )


def edit_kb(pid: str, record: dict) -> InlineKeyboardMarkup:
    fields = fields_for(record)
    rows = [
        [
            InlineKeyboardButton(FIELD_LABELS[f], callback_data=f"f:{pid}:{f}")
            for f in fields[i : i + 3]
        ]
        for i in range(0, len(fields), 3)
    ]
    rows.append([InlineKeyboardButton("⬅️ Voltar", callback_data=f"back:{pid}")])
    return InlineKeyboardMarkup(rows)


def choice_kb(pid: str, field: str) -> InlineKeyboardMarkup:
    btns = [
        InlineKeyboardButton(OPTION_LABELS.get(opt, opt), callback_data=f"v:{pid}:{field}:{i}")
        for i, opt in enumerate(CHOICES[field])
    ]
    n = BUTTONS_PER_ROW.get(field, 2)
    rows = [btns[i : i + n] for i in range(0, len(btns), n)]
    rows.append([InlineKeyboardButton("⬅️ Voltar", callback_data=f"edit:{pid}")])
    return InlineKeyboardMarkup(rows)


async def safe_edit(bot, p: dict, text: str, kb: InlineKeyboardMarkup | None):
    try:
        await bot.edit_message_text(
            chat_id=p["chat_id"],
            message_id=p["message_id"],
            text=text,
            reply_markup=kb,
            parse_mode=ParseMode.HTML,
        )
    except BadRequest as e:
        if "not modified" not in str(e).lower():
            raise


async def show_card(bot, pid: str, p: dict):
    await safe_edit(bot, p, card_text(p["record"]), main_kb(pid))


# ---------------------------------------------------------------- commands
@authorized
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 Sou seu assistente financeiro!\n\n"
        "Me conte uma saída ou entrada em linguagem natural, por exemplo:\n"
        "• <i>almoço 45,90 no débito</i>\n"
        "• <i>uber 23 ontem no crédito</i>\n"
        "• <i>dízimo 300</i>\n"
        "• <i>recebi 3500 de salário</i>\n\n"
        "Eu organizo, você confirma e eu lanço na planilha.",
        parse_mode=ParseMode.HTML,
    )


# ---------------------------------------------------------------- messages
@authorized
async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (update.message.text or "").strip()
    if not text:
        return
    pendings: dict = context.user_data.setdefault("pending", {})

    # 1) Usuário está editando um campo: o texto é o novo valor
    editing = context.user_data.get("editing")
    if editing:
        pid = editing["pid"]
        p = pendings.get(pid)
        if p:
            if not set_field(p["record"], editing["field"], text):
                hint = FIELD_HINTS.get(editing["field"], "")
                await update.message.reply_text(f"⚠️ Valor inválido. {hint}".strip())
                return
            context.user_data.pop("editing", None)
            await show_card(context.bot, pid, p)
            try:
                await update.message.delete()
            except BadRequest:
                pass
            return
        context.user_data.pop("editing", None)  # pendência expirou

    # 2) Nova mensagem: categorizar com IA
    await context.bot.send_chat_action(update.effective_chat.id, ChatAction.TYPING)
    msg = await update.message.reply_text("⏳ Analisando...")
    try:
        record = await categorize(text)
    except Exception:
        log.exception("Falha ao categorizar")
        await msg.edit_text(
            "😕 Não consegui interpretar agora. Tente reformular ou envie de novo em instantes."
        )
        return

    pid = uuid.uuid4().hex[:8]
    while len(pendings) >= MAX_PENDING:
        pendings.pop(next(iter(pendings)))
    pendings[pid] = {
        "record": record,
        "chat_id": msg.chat_id,
        "message_id": msg.message_id,
        "original": text,
    }
    await msg.edit_text(
        card_text(record), reply_markup=main_kb(pid), parse_mode=ParseMode.HTML
    )


# --------------------------------------------------------------- callbacks
@authorized
async def on_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    parts = q.data.split(":")
    action, pid = parts[0], parts[1]
    pendings: dict = context.user_data.setdefault("pending", {})
    p = pendings.get(pid)

    if not p:
        await q.answer("Esse lançamento expirou. Envie de novo.", show_alert=True)
        try:
            await q.edit_message_reply_markup(None)
        except BadRequest:
            pass
        return

    bot = context.bot
    record = p["record"]
    editing = context.user_data.get("editing")

    if action == "ok":
        missing = missing_fields(record)
        if missing:
            await q.answer(
                f"Preencha antes de confirmar: {', '.join(missing)}.", show_alert=True
            )
            return
        await q.answer("Salvando...")
        try:
            rows = expand_parcelas(record)
            sheet = await asyncio.to_thread(append_records, rows)
        except Exception:
            log.exception("Falha ao gravar na planilha")
            await q.answer("Erro ao gravar na planilha. Tente de novo.", show_alert=True)
            return
        pendings.pop(pid, None)
        if editing and editing["pid"] == pid:
            context.user_data.pop("editing", None)
        await safe_edit(
            bot,
            p,
            card_text(
                record,
                f"✅ <b>Registrado em “{html.escape(sheet)}”!</b>"
                + (f" ({len(rows)} linhas)" if len(rows) > 1 else ""),
            ),
            None,
        )

    elif action == "cancel":
        await q.answer("Cancelado")
        pendings.pop(pid, None)
        if editing and editing["pid"] == pid:
            context.user_data.pop("editing", None)
        await safe_edit(bot, p, "❌ Lançamento cancelado.", None)

    elif action == "edit":
        await q.answer()
        context.user_data.pop("editing", None)
        await safe_edit(
            bot, p, card_text(record, "O que você quer editar?"), edit_kb(pid, record)
        )

    elif action == "back":
        await q.answer()
        context.user_data.pop("editing", None)
        await show_card(bot, pid, p)

    elif action == "f":  # escolher o campo a editar
        field = parts[2]
        await q.answer()
        if field in CHOICES:
            await safe_edit(
                bot,
                p,
                card_text(record, f"Escolha: <b>{FIELD_LABELS[field]}</b>"),
                choice_kb(pid, field),
            )
        else:
            context.user_data["editing"] = {"pid": pid, "field": field}
            hint = FIELD_HINTS.get(field, "")
            back = InlineKeyboardMarkup(
                [[InlineKeyboardButton("⬅️ Voltar", callback_data=f"edit:{pid}")]]
            )
            await safe_edit(
                bot,
                p,
                card_text(
                    record,
                    f"✏️ Envie o novo valor para <b>{FIELD_LABELS[field]}</b>.\n<i>{html.escape(hint)}</i>",
                ),
                back,
            )

    elif action == "v":  # valor escolhido por botão
        field, idx = parts[2], int(parts[3])
        await q.answer()
        set_field(record, field, CHOICES[field][idx])
        await show_card(bot, pid, p)


async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE):
    log.error("Erro não tratado", exc_info=context.error)


def main():
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler(["start", "help"], start))
    app.add_handler(CallbackQueryHandler(on_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    app.add_error_handler(on_error)
    log.info("Bot iniciado.")
    app.run_polling()


if __name__ == "__main__":
    main()