"""
SoftClub / Hrcontrol — мантиқи бот.

Таҷрибаи корбар:
  1. /start → интихоби вазъият (1 пахш)
  2. сабаб → тугмаҳои тайёр ё матни худӣ (1 пахш)
  3. вақт → тугмаҳои тайёр ё рақами худӣ (1 пахш)
  4. пешнамоиш → «Фиристодан»

Ҳеҷ гоҳ маҷбур намекунад матн нависад — вале ҳамеша имкон медиҳад.
"""

from __future__ import annotations

import html
import logging
import time
from datetime import date, timedelta

from telebot.async_telebot import AsyncTeleBot
from telebot.types import (
    BotCommand,
    BotCommandScopeChat,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    ReplyKeyboardMarkup,
    KeyboardButton,
    LinkPreviewOptions,
    MenuButtonCommands,
    MenuButtonWebApp,
    WebAppInfo,
)

import config as cfg
import database as db

log = logging.getLogger("SoftClubBot")

GROUP_ID = cfg.GROUP_ID
MINUTES_MAX = cfg.MINUTES_MAX


# ══════════════════════════════════════════════════════════════════════════
#  Луғати вазъиятҳо
# ══════════════════════════════════════════════════════════════════════════

TYPES: dict[str, dict] = {
    "late": {
        "emoji": "🕰",
        "self": "Дер мекунам",
        "third": "Дер мекунад",
        "ask_time": True,
        "ask_date": False,
        "reason_q": "Чаро дер мекунед? Сабабро интихоб кунед ё худатон нависед:",
        "time_q": "Тақрибан чанд дақиқа дер мекунед?",
        "time_word": "дер мекунад",
        "reasons": [
            "Мушкилии нақлиёт",
            "Роҳбандӣ",
            "Кори шахсӣ",
            "Аҳволам хуб нест",
            "Ба духтур рафтам",
        ],
    },
    "absent": {
        "emoji": "🌿",
        "self": "Имрӯз намеоям",
        "third": "Имрӯз намеояд",
        "ask_time": False,
        "ask_date": False,
        "reason_q": "Чаро имрӯз намеоед? Сабабро интихоб кунед ё худатон нависед:",
        "time_q": None,
        "time_word": "",
        "reasons": [
            "Бемор шудам",
            "Кори оилавӣ",
            "Ба духтур меравам",
            "Сафари корӣ",
            "Кори ногаҳонӣ",
        ],
    },
    "future_absent": {
        "emoji": "📅",
        "self": "Рӯзи дигар намеоям",
        "third": "Рӯзи дигар намеояд",
        "ask_time": False,
        "ask_date": True,
        "date_q": "Кадом рӯз омада наметавонед? Санаро интихоб кунед ё худатон нависед:",
        "reason_q": "Чаро он рӯз намеоед? Сабабро интихоб кунед ё худатон нависед:",
        "time_q": None,
        "time_word": "",
        "reasons": [
            "Кори оилавӣ",
            "Ба духтур меравам",
            "Сафари корӣ",
            "Маърака / тӯй",
            "Кори шахсӣ",
            "Рухсатии якрӯза",
        ],
    },
    "at_work_waiting": {
        "emoji": "☕",
        "self": "Иҷозат мепурсам",
        "third": "Иҷозат мепурсад",
        "ask_time": True,
        "ask_date": False,
        "reason_q": "Барои чӣ иҷозат мепурсед? Интихоб кунед ё худатон нависед:",
        "time_q": "Барои чанд дақиқа меравед?",
        "time_word": "иҷозат мепурсад",
        "reasons": [
            "Кори шахсӣ",
            "Ба бонк / идора",
            "Ба духтур",
            "Кори оилавӣ",
            "Хӯроки нисфирӯзӣ",
        ],
    },
    "leaving_early": {
        "emoji": "🌅",
        "self": "Барвақт меравам",
        "third": "Барвақт меравад",
        "ask_time": True,
        "ask_date": False,
        "reason_q": "Чаро барвақт меравед? Интихоб кунед ё худатон нависед:",
        "time_q": "Пас аз чанд дақиқа меравед?",
        "time_word": "барвақт меравад",
        "reasons": [
            "Кори шахсӣ",
            "Аҳволам хуб нест",
            "Кори оилавӣ",
            "Ба духтур",
            "Меҳмон дорам",
        ],
    },
}

TYPE_ORDER = ("late", "absent", "future_absent", "at_work_waiting", "leaving_early")

# Барои мутобиқат бо коди кӯҳна (admin_server ва ғ.)
TYPE_LABELS = {k: (v["emoji"], v["third"]) for k, v in TYPES.items()}

QUICK_MINUTES = [10, 15, 20, 30, 45, 60, 90, 120]
QUICK_EXTRA_MINUTES = [5, 10, 15, 20, 30, 45]

# Давомот: сабабҳо ва вақтҳои тайёр (корманд бояд ҳарчи камтар нависад)
ATT_REASONS = [
    "🚗 Дар роҳ ҳастам",
    "🤒 Бемор ҳастам",
    "🏥 Ба духтур рафтам",
    "👨‍👩‍👧 Кори оилавӣ",
    "📄 Кори шахсӣ",
]
ATT_ETA = [
    ("30", "30 дақиқа баъд"),
    ("60", "1 соат баъд"),
    ("120", "2 соат баъд"),
    ("noon", "Баъди нисфирӯзӣ"),
    ("today", "Имрӯз намеоям"),
    ("tomorrow", "Пагоҳ меоям"),
]
WEEKDAYS = ["душанбе", "сешанбе", "чоршанбе", "панҷшанбе", "ҷумъа", "шанбе", "якшанбе"]
WEEKDAYS_SHORT = ["Дш", "Сш", "Чш", "Пш", "Ҷм", "Шб", "Яш"]
MONTHS_GEN = ["январ", "феврал", "март", "апрел", "май", "июн", "июл", "август",
              "сентябр", "октябр", "ноябр", "декабр"]

ARRIVE_BUTTON = "✅ Ман омадам"
LEFT_BUTTON = "🚪 Ман рафтам"
PLAN_BUTTON = "🗓 Реҷаи кори ман"

STATUS_WORD = {
    "pending": "⏳ Интизори ҷавоб",
    "accepted": "✅ Иҷозат дода шуд",
    "rejected": "✋ Рад шуд",
    "cancelled": "🚫 Бекор шуд",
}


# ══════════════════════════════════════════════════════════════════════════
#  Ёрдамчиҳо
# ══════════════════════════════════════════════════════════════════════════

def _private(message) -> bool:
    """Фармонҳо танҳо дар чати шахсӣ кор мекунанд."""
    return getattr(message.chat, "type", None) == "private"


def _esc(value) -> str:
    """Ҳатмист: матни корбар бе escape parse_mode=HTML-ро вайрон мекунад."""
    return html.escape(str(value or ""), quote=False)


def _display_name(user) -> str:
    name = (user.first_name or "").strip()
    if user.last_name:
        name = f"{name} {user.last_name.strip()}".strip()
    name = name or "Ҳамкор"
    if user.username:
        return f"{name} (@{user.username})"
    return name


def _official_name(user) -> str:
    """Номи расмӣ (аз Google Sheet ё панел) + @username; набошад — номи Telegram."""
    try:
        emp = db.get_employee(user.id)
    except Exception:
        emp = None
    official = ((emp or {}).get("alias") or "").strip() or ((emp or {}).get("sheet_name") or "").strip()
    if not official:
        return _display_name(user)
    return f"{official} (@{user.username})" if user.username else official


def _short_name(full: str) -> str:
    return full.split(" (@")[0].strip() or full


def _clock(value: str | None) -> str:
    dt = cfg.parse_dt(value)
    return dt.strftime("%H:%M") if dt else "—"


def _stamp(value: str | None) -> str:
    dt = cfg.parse_dt(value)
    return dt.strftime("%d.%m · %H:%M") if dt else "—"


def _human_minutes(minutes: int) -> str:
    if minutes <= 0:
        return "—"
    if minutes < 60:
        return f"{minutes} дақ."
    hours, rest = divmod(minutes, 60)
    return f"{hours} соат" if rest == 0 else f"{hours} соат {rest} дақ."


async def _safe(coro):
    """Ҳар садои Telegram метавонад хато диҳад — набояд ҳалқаро кушад."""
    try:
        return await coro
    except Exception as exc:
        text = str(exc)
        if "message is not modified" in text or "query is too old" in text:
            log.debug("Telegram API: %s", text)
        else:
            log.warning("Telegram API: %s", text[:300])
        return None


def _from_group(call: CallbackQuery) -> bool:
    """Қарори роҳбарият танҳо аз паёми гурӯҳи корӣ қабул мешавад."""
    return bool(call.message) and call.message.chat.id == GROUP_ID


# ══════════════════════════════════════════════════════════════════════════
#  Клавиатураҳо
# ══════════════════════════════════════════════════════════════════════════

def _main_reply_kb(admin: bool = False) -> ReplyKeyboardMarkup:
    kb = ReplyKeyboardMarkup(resize_keyboard=True, input_field_placeholder="Интихоб кунед…")
    if admin:
        kb.row(KeyboardButton("🛡 Панели идора", web_app=WebAppInfo(url=cfg.WEBAPP_URL)))
    if cfg.ATTENDANCE:
        kb.row(KeyboardButton(ARRIVE_BUTTON), KeyboardButton(LEFT_BUTTON))
        kb.row(KeyboardButton(PLAN_BUTTON), KeyboardButton("📝 Дархости нав"))
    else:                                   # реҷаи «танҳо дархостҳо»
        kb.row(KeyboardButton("📝 Дархости нав"))
    kb.row(KeyboardButton("📋 Дархостҳои ман"), KeyboardButton("ℹ️ Кӯмак"))
    return kb


def _kb_home() -> InlineKeyboardMarkup:
    """Паёми /start: омадам/рафтам ва реҷа — дар боло, дархостҳо — дар поён."""
    kb = InlineKeyboardMarkup()
    kb.row(InlineKeyboardButton(ARRIVE_BUTTON, callback_data="me:in"),
           InlineKeyboardButton(LEFT_BUTTON, callback_data="me:out"))
    kb.row(InlineKeyboardButton(PLAN_BUTTON, callback_data="me:plan"))
    buttons = [InlineKeyboardButton(f"{TYPES[k]['emoji']} {TYPES[k]['self']}", callback_data=f"t:{k}")
               for k in TYPE_ORDER]
    for i in range(0, len(buttons), 2):
        kb.row(*buttons[i:i + 2])
    return kb


def _days_words(days: list[int]) -> str:
    """[0..5] → «Душанбе – Шанбе»; дигар — рӯйхат."""
    days = sorted(set(days or []))
    if not days:
        return "—"
    if len(days) > 2 and days == list(range(days[0], days[-1] + 1)):
        return f"{WEEKDAYS[days[0]].capitalize()} – {WEEKDAYS[days[-1]].capitalize()}"
    return ", ".join(WEEKDAYS[d] for d in days).capitalize()


def _today_line(user_id: int) -> str:
    rec = db.get_today_attendance(user_id)
    if not rec or rec["status"] == "pending":
        return "⏳ Имрӯз омадани шумо ҳанӯз қайд нашудааст"
    if rec["status"] == "present":
        out = (f" · 🚪 рафтед <b>{_clock(rec['left_at'])}</b>" if rec.get("left_at")
               else " · 🚪 ҳанӯз нарафтаед")
        return f"✅ Имрӯз омадед <b>{_clock(rec['arrived_at'])}</b>{_late_note(rec)}{out}"
    if rec["status"] == "leave":
        return "🌴 Имрӯз шумо дар рухсатӣ ҳастед"
    return "❌ Имрӯз «наомадам» қайд шудааст" + (f" — {_esc(rec['reason'])}" if rec.get("reason") else "")


def _plan_text(user_id: int) -> str:
    """Реҷаи кори корманд аз ҷадвали Google: кай биёяд, кай равад, кадом рӯзҳо + имрӯз ва ин моҳ."""
    emp = db.get_employee(user_id)
    if not emp:
        return "ℹ️ Аввал /start-ро пахш кунед."
    sch = db.get_schedule()
    es = db.emp_schedule(emp, sch)
    lines = ["🗓 <b>Реҷаи кори шумо</b>", "", f"👤 {_esc(_short_name(emp['display']))}"]
    if es.get("branch"):
        try:
            import gsheet
            branch = next((b["name"] for b in gsheet.get_books() if b["id"] == es["branch"]), "")
        except Exception:
            branch = ""
        lines += [f"🏢 Филиал: <b>{_esc(branch or 'ҷадвали Google')}</b>", "",
                  f"🕘 Омадан: <b>{_esc(es.get('sheet_time') or es['time'] or '—')}</b>",
                  f"🕕 Рафтан: <b>{_esc(es.get('sheet_leave') or '—')}</b>",
                  f"📅 Рӯзҳои кор: <b>{_esc(_days_words(es['days']))}</b>",
                  "", "<i>Вақтҳо аз ҷадвали корхона гирифта мешаванд. Агар нодуруст бошад — ба роҳбар гӯед.</i>"]
    else:
        lines += ["", "ℹ️ Шумо ҳанӯз ба ҷадвали ягон филиал пайваст нестед.",
                  f"ID-и Telegram-и шумо: <code>{user_id}</code> — онро ба роҳбар ё HR диҳед."]
        if not sch.get("sheet_only") and sch.get("time"):
            lines.append(f"🕘 Ҳоло вақти умумӣ: <b>{_esc(es['time'])}</b> · {_esc(_days_words(es['days']))}")
    lines += ["", _today_line(user_id)]
    today = cfg.now().date()
    recs = [r for r in db.attendance_between(today.replace(day=1).isoformat(), today.isoformat())
            if r["user_id"] == user_id]
    if recs:
        states = [db.att_state(r, sch["grace"]) for r in recs]
        came = sum(1 for x in states if x in ("on_time", "late"))
        late = states.count("late")
        absent = states.count("absent")
        lines.append(f"📊 <b>Ин моҳ:</b> {came} рӯз омадед · {late} бор дер · {absent} наомад")
    return "\n".join(lines)


_admin_cache: dict[int, tuple[float, bool]] = {}
_menu_cache: dict[int, tuple[float, bool]] = {}


def base_commands() -> list[BotCommand]:
    """Фармонҳои меню барои ҳамаи кормандон."""
    return [
        BotCommand("start", "🚀 Оғоз — омадам, рафтам, дархост" if cfg.ATTENDANCE else "🚀 Оғоз — дархости нав"),
        *([BotCommand("reja", "🗓 Реҷаи кори ман (аз ҷадвал)")] if cfg.ATTENDANCE else []),
        BotCommand("darkhost", "📋 Дархостҳои ман"),
        BotCommand("bekor", "❌ Бекор кардан"),
        BotCommand("kumak", "ℹ️ Бот чӣ кор мекунад"),
    ]


def admin_commands() -> list[BotCommand]:
    """Фармонҳои меню барои админҳои гурӯҳ."""
    return base_commands() + [
        BotCommand("admin", "🛡 Панели роҳбарият"),
    ]


async def is_group_admin(bot: AsyncTeleBot, user_id: int) -> bool:
    """Оё корбар админи гурӯҳи роҳбарият (ё дар ADMIN_IDS) аст? (5 дақиқа кэш)."""
    if user_id in cfg.ADMIN_IDS:
        return True
    hit = _admin_cache.get(user_id)
    if hit and time.time() - hit[0] < 300:
        return hit[1]
    ok = False
    try:
        member = await bot.get_chat_member(cfg.GROUP_ID, user_id)
        ok = getattr(member, "status", "") in ("creator", "administrator")
    except Exception as exc:
        log.debug("get_chat_member: %s", exc)
    _admin_cache[user_id] = (time.time(), ok)
    return ok


async def sync_user_menu(
    bot: AsyncTeleBot,
    user_id: int,
    admin: bool | None = None,
    force: bool = False,
) -> bool:
    """Барои админҳо — тугмаи «Панел», барои дигарон — менюи оддии бот."""
    if admin is None:
        admin = await is_group_admin(bot, user_id)
    hit = _menu_cache.get(user_id)
    if not force and hit and hit[1] == admin and time.time() - hit[0] < 300:
        return admin
    if admin:
        await _safe(bot.set_chat_menu_button(
            chat_id=user_id,
            menu_button=MenuButtonWebApp(text="Панел", web_app=WebAppInfo(url=cfg.WEBAPP_URL)),
        ))
        await _safe(bot.set_my_commands(
            admin_commands(),
            scope=BotCommandScopeChat(chat_id=user_id),
        ))
    else:
        await _safe(bot.set_chat_menu_button(
            chat_id=user_id,
            menu_button=MenuButtonCommands(),
        ))
        await _safe(bot.delete_my_commands(
            scope=BotCommandScopeChat(chat_id=user_id),
        ))
    _menu_cache[user_id] = (time.time(), admin)
    return admin


async def sync_all_admin_menus(bot: AsyncTeleBot) -> None:
    """Дар оғози бот: менюи умумӣ барои кормандон ва «Панел» барои админҳо."""
    await bot.set_my_commands(base_commands())
    await _safe(bot.set_chat_menu_button(menu_button=MenuButtonCommands()))
    admin_ids = set(cfg.ADMIN_IDS)
    try:
        admins = await bot.get_chat_administrators(cfg.GROUP_ID)
        for m in admins or []:
            u = getattr(m, "user", None)
            if u and not getattr(u, "is_bot", False):
                admin_ids.add(u.id)
    except Exception as exc:
        log.debug("get_chat_administrators: %s", exc)
    now_ts = time.time()
    for uid in admin_ids:
        _admin_cache[uid] = (now_ts, True)
        await sync_user_menu(bot, uid, admin=True, force=True)


def _kb_types() -> InlineKeyboardMarkup:
    kb = InlineKeyboardMarkup(row_width=1)
    for key in TYPE_ORDER:
        meta = TYPES[key]
        kb.add(InlineKeyboardButton(f"{meta['emoji']}  {meta['self']}", callback_data=f"t:{key}"))
    return kb


def _kb_future_dates() -> InlineKeyboardMarkup:
    """Санаҳои наздики оянда (6 рӯз) + имкони навиштани санаи дигар."""
    kb = InlineKeyboardMarkup(row_width=2)
    today = cfg.now().date()
    buttons = []
    for offset in range(1, 7):
        d = today + timedelta(days=offset)
        if offset == 1:
            label = f"Пагоҳ · {d:%d.%m} ({WEEKDAYS_SHORT[d.weekday()]})"
        elif offset == 2:
            label = f"Пасфардо · {d:%d.%m} ({WEEKDAYS_SHORT[d.weekday()]})"
        else:
            label = f"{d.day} {MONTHS_GEN[d.month - 1][:3]} · {WEEKDAYS_SHORT[d.weekday()]}"
        buttons.append(InlineKeyboardButton(label, callback_data=f"dt:{d.isoformat()}"))
    for i in range(0, len(buttons), 2):
        kb.row(*buttons[i:i + 2])
    kb.row(InlineKeyboardButton("✍️ Санаи дигар менависам", callback_data="dt:x"))
    kb.row(InlineKeyboardButton("‹ Бозгашт", callback_data="f:back_type"),
           InlineKeyboardButton("❌ Бекор", callback_data="f:cancel"))
    return kb


def _kb_reasons(req_type: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardMarkup(row_width=2)
    reasons = TYPES[req_type]["reasons"]
    buttons = [InlineKeyboardButton(r, callback_data=f"r:{i}") for i, r in enumerate(reasons)]
    for i in range(0, len(buttons), 2):
        kb.row(*buttons[i:i + 2])
    kb.row(InlineKeyboardButton("✍️ Худам менависам", callback_data="r:x"))
    back_cb = "f:back_date" if TYPES[req_type].get("ask_date") else "f:back_type"
    kb.row(InlineKeyboardButton("‹ Бозгашт", callback_data=back_cb),
           InlineKeyboardButton("❌ Бекор", callback_data="f:cancel"))
    return kb


def _kb_minutes() -> InlineKeyboardMarkup:
    kb = InlineKeyboardMarkup(row_width=4)
    buttons = [InlineKeyboardButton(str(m), callback_data=f"m:{m}") for m in QUICK_MINUTES]
    for i in range(0, len(buttons), 4):
        kb.row(*buttons[i:i + 4])
    kb.row(InlineKeyboardButton("✍️ Вақти дигар", callback_data="m:x"))
    kb.row(InlineKeyboardButton("‹ Бозгашт", callback_data="f:back_reason"),
           InlineKeyboardButton("❌ Бекор", callback_data="f:cancel"))
    return kb


def _kb_extra_minutes() -> InlineKeyboardMarkup:
    kb = InlineKeyboardMarkup(row_width=3)
    buttons = [InlineKeyboardButton(str(m), callback_data=f"am:{m}") for m in QUICK_EXTRA_MINUTES]
    for i in range(0, len(buttons), 3):
        kb.row(*buttons[i:i + 3])
    kb.row(InlineKeyboardButton("✍️ Вақти дигар", callback_data="am:x"))
    return kb


def _kb_confirm() -> InlineKeyboardMarkup:
    kb = InlineKeyboardMarkup(row_width=1)
    kb.add(InlineKeyboardButton("✅ Фиристодан", callback_data="f:send"))
    kb.row(InlineKeyboardButton("✏️ Аз нав", callback_data="f:back_type"),
           InlineKeyboardButton("❌ Бекор", callback_data="f:cancel"))
    return kb


def _kb_cancel_only() -> InlineKeyboardMarkup:
    kb = InlineKeyboardMarkup()
    kb.add(InlineKeyboardButton("❌ Бекор кардан", callback_data="f:cancel"))
    return kb


# Префикси «att:» — ҷудо аз «w:» (ёдовариҳои дархост), вагарна ҷавоби давомот
# ба handler-и нодуруст меафтод.

def _kb_att_prompt(attendance_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardMarkup(row_width=2)
    kb.row(
        InlineKeyboardButton("✅ Омадам", callback_data=f"att:y:{attendance_id}"),
        InlineKeyboardButton("❌ Наомадам", callback_data=f"att:n:{attendance_id}"),
    )
    return kb


def _kb_att_reasons(attendance_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardMarkup(row_width=2)
    buttons = [InlineKeyboardButton(r, callback_data=f"atr:{i}") for i, r in enumerate(ATT_REASONS)]
    for i in range(0, len(buttons), 2):
        kb.row(*buttons[i:i + 2])
    kb.row(InlineKeyboardButton("✍️ Сабаби дигар", callback_data="atr:x"))
    kb.row(InlineKeyboardButton("‹ Бозгашт", callback_data=f"att:back:{attendance_id}"))
    return kb


def _kb_att_eta(attendance_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardMarkup(row_width=2)
    buttons = [InlineKeyboardButton(label, callback_data=f"ate:{key}") for key, label in ATT_ETA]
    for i in range(0, len(buttons), 2):
        kb.row(*buttons[i:i + 2])
    kb.row(InlineKeyboardButton("✍️ Худам менависам", callback_data="ate:x"))
    kb.row(InlineKeyboardButton("‹ Бозгашт", callback_data=f"att:back:{attendance_id}"))
    return kb


def _kb_att_back(attendance_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardMarkup()
    kb.add(InlineKeyboardButton("‹ Бозгашт", callback_data=f"att:back:{attendance_id}"))
    return kb


def _kb_att_arrived(attendance_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardMarkup()
    kb.add(InlineKeyboardButton("✅ Ман омадам", callback_data=f"att:arr:{attendance_id}"))
    return kb


def _kb_att_left(attendance_id: int) -> InlineKeyboardMarkup:
    """Пас аз «омадам»: вақте ки аз кор меравед — як пахш (сутуни «Рафт» дар ҷадвал)."""
    kb = InlineKeyboardMarkup()
    kb.add(InlineKeyboardButton(LEFT_BUTTON, callback_data=f"att:out:{attendance_id}"))
    return kb


def _left_text(rec: dict) -> str:
    clock = _clock(rec.get("left_at"))
    return (f"🚪 <b>Қайд шуд.</b> Соати <b>{clock}</b> аз кор рафтед.\n\n"
            "Ташаккур барои кор! То пагоҳ 👋")


def _kb_admin_decision(req_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardMarkup(row_width=2)
    kb.row(InlineKeyboardButton("✅ Иҷозат", callback_data=f"d:a:{req_id}"),
           InlineKeyboardButton("✋ Рад кардан", callback_data=f"d:r:{req_id}"))
    return kb


def _kb_admin_after(req_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardMarkup()
    kb.add(InlineKeyboardButton("💬 Паём ба корманд", callback_data=f"fb:{req_id}"))
    return kb


# ══════════════════════════════════════════════════════════════════════════
#  Матнҳо
# ══════════════════════════════════════════════════════════════════════════

def _date_full(day: str | None) -> str:
    """«15 декабр, сешанбе (15.12.2026)»"""
    d = cfg.parse_dt(day)
    if not d:
        return day or "—"
    return f"{d.day} {MONTHS_GEN[d.month - 1]}, {WEEKDAYS[d.weekday()]} ({d:%d.%m.%Y})"


def _date_short(day: str | None) -> str:
    d = cfg.parse_dt(day)
    return d.strftime("%d.%m.%Y") if d else (day or "—")


def _welcome(first_name: str) -> str:
    return (
        f"👋 Салом, <b>{_esc(first_name)}</b>!\n\n"
        "Ин боти кории <b>SoftClub</b> аст.\n"
        "Агар дер мекунед, имрӯз ё ягон рӯзи дигар намеоед, ё иҷозат мепурсед — ҳамин ҷо хабар диҳед.\n"
        "Роҳбарият дарҳол мебинад ва ҷавобаш ба шумо меояд. 👇"
    )


def _preview(req_type: str, reason: str, minutes: int, target_date: str | None = None) -> str:
    meta = TYPES[req_type]
    lines = [
        "🔎 <b>Дархости шумо</b>",
        "",
        f"{meta['emoji']} <b>{meta['self']}</b>",
    ]
    if target_date:
        lines.append(f"📆 Сана: <b>{_esc(_date_full(target_date))}</b>")
    lines.append(f"📝 {_esc(reason)}")
    if minutes > 0:
        until = (cfg.now() + timedelta(minutes=minutes)).strftime("%H:%M")
        lines.append(f"⏳ {_human_minutes(minutes)} · то соати <b>{until}</b>")
    lines += ["", "<i>Ҳамааш дуруст аст?</i>"]
    return "\n".join(lines)


def _group_text(rec: dict) -> str:
    meta = TYPES.get(rec["type"], {"emoji": "📋", "third": "Дархост"})
    status = rec.get("status", "pending")

    lines = [
        f"🔔 <b>Дархост</b> · <code>#{rec['id']}</code>",
        "",
        f"👤 <b>{_esc(rec['name'])}</b>",
    ]

    row = f"{meta['emoji']} {meta['third']}"
    if rec.get("minutes"):
        row += f" — <b>{_human_minutes(rec['minutes'])}</b>"
        if rec.get("deadline_at"):
            row += f" · то <b>{_clock(rec['deadline_at'])}</b>"
    lines.append(row)
    if rec.get("target_date"):
        lines.append(f"📆 Барои санаи: <b>{_esc(_date_full(rec['target_date']))}</b>")

    lines.append(f"📝 <i>{_esc(rec['reason'])}</i>")
    lines.append(f"🕒 {_stamp(rec.get('created_at'))}")
    lines.append("")

    if status == "pending":
        lines.append("⏳ <i>Интизори қарори роҳбарият…</i>")
    else:
        head = STATUS_WORD.get(status, status)
        if status == "cancelled":
            lines.append(f"🚫 <b>Корманд худаш бекор кард</b> · {_clock(rec.get('decided_at')) if rec.get('decided_at') else ''}".rstrip(" ·"))
        else:
            who = _short_name(rec.get("decided_by") or "")
            tail = f" · {_esc(who)}" if who else ""
            lines.append(f"<b>{head}</b>{tail}")

    confirmed = rec.get("worker_confirmed")
    if confirmed == "yes":
        lines.append("✅ Корманд тасдиқ кард: ҳамааш хуб")
    elif confirmed == "no":
        lines.append("⚠️ Корманд хабар дод: ҳанӯз мушкил дорад")

    return "\n".join(lines)


def _worker_receipt(rec: dict) -> str:
    meta = TYPES.get(rec["type"], {"emoji": "📋", "self": "Дархост"})
    lines = [
        "✅ <b>Дархост фиристода шуд</b>",
        "",
        f"{meta['emoji']} {meta['self']}",
    ]
    if rec.get("target_date"):
        lines.append(f"📆 Сана: <b>{_esc(_date_full(rec['target_date']))}</b>")
    lines.append(f"📝 {_esc(rec['reason'])}")
    if rec.get("minutes"):
        lines.append(f"⏳ {_human_minutes(rec['minutes'])} · то <b>{_clock(rec.get('deadline_at'))}</b>")
    lines += [
        f"🔖 Рақам: <code>#{rec['id']}</code>",
        "",
        "<i>Вақте роҳбарият ҷавоб диҳад, ба шумо хабар медиҳам.</i>",
    ]
    return "\n".join(lines)


def _help_text(admin: bool = False) -> str:
    if not cfg.ATTENDANCE:
        return _help_requests(admin)
    return (
        "ℹ️ <b>Бот чӣ кор мекунад</b>\n\n"
        "<b>1. Давомот</b>\n"
        "Ҳар рӯзи корӣ, вақте кор сар мешавад, бот мепурсад: «Ба кор омадед?»\n"
        "• <b>✅ Омадам</b> — вақти омадан қайд мешавад\n"
        "• <b>❌ Наомадам</b> — мегӯед чаро ва кай меоед\n"
        f"• <b>{ARRIVE_BUTTON}</b> / <b>{LEFT_BUTTON}</b> — ҳар вақт пахш кунед; ҳар кадом як бор дар рӯз\n"
        f"• <b>{PLAN_BUTTON}</b> — вақти омадан ва рафтани шумо аз ҷадвал\n"
        "Рӯзҳои истироҳат савол намеояд.\n\n"
        "<b>2. Дархост ба роҳбарият</b>\n"
        "«📝 Дархости нав»-ро пахш кунед ва интихоб кунед:\n"
        "🕰 <b>Дер мекунам</b> — каме дертар меоям\n"
        "🌿 <b>Имрӯз намеоям</b> — имрӯз омада наметавонам\n"
        "📅 <b>Рӯзи дигар намеоям</b> — барои ягон рӯзи оянда пешакӣ иҷозат пурсед\n"
        "☕ <b>Иҷозат мепурсам</b> — бояд каме равам ва баргардам\n"
        "🌅 <b>Барвақт меравам</b> — имрӯз пештар меравам\n\n"
        "Сабабро интихоб кунед ё худатон нависед. "
        "Ҷавоби роҳбарият ҳамин ҷо меояд.\n\n"
        "<b>Ёдовариҳо</b>\n"
        f"• {cfg.REMINDER_LEAD} дақиқа пеш аз вақти дархост огоҳ мекунам\n"
        "• Агар «Дер мекунам» фиристед, дар вақти гуфтаатон мепурсам, ки расидед ё не\n\n"
        "<b>Фармонҳо</b>\n"
        "/start — оғоз\n"
        "/darkhost — дархостҳои ман\n"
        "/reja — реҷаи кори ман\n"
        "/bekor — бекор кардан\n"
        "/kumak — ҳамин дастур\n"
        + ("/admin — панели роҳбарият\n" if admin else "")
        + "\n"
        "<i>То ҷавоби роҳбарият дархостро бекор карда метавонед.</i>"
    )


def _help_requests(admin: bool = False) -> str:
    """Реҷаи «танҳо дархостҳо»: бот дархостро ба роҳбарият мебарад ва ҷавобро меорад."""
    return (
        "ℹ️ <b>Бот чӣ кор мекунад</b>\n\n"
        "Дархостатонро ба роҳбарият мерасонад ва ҷавобро ҳамин ҷо меорад.\n\n"
        "«📝 Дархости нав»-ро пахш кунед ва интихоб кунед:\n"
        "🕰 <b>Дер мекунам</b> — каме дертар меоям\n"
        "🌿 <b>Имрӯз намеоям</b> — имрӯз омада наметавонам\n"
        "📅 <b>Рӯзи дигар намеоям</b> — барои ягон рӯзи оянда пешакӣ иҷозат пурсед\n"
        "☕ <b>Иҷозат мепурсам</b> — бояд каме равам ва баргардам\n"
        "🌅 <b>Барвақт меравам</b> — имрӯз пештар меравам\n\n"
        "Сабабро интихоб кунед ё худатон нависед. Ҷавоби роҳбарият ҳамин ҷо меояд.\n\n"
        "<b>Ёдовариҳо</b>\n"
        f"• {cfg.REMINDER_LEAD} дақиқа пеш аз вақти дархост огоҳ мекунам\n"
        "• Агар «Дер мекунам» фиристед, дар вақти гуфтаатон мепурсам, ки расидед ё не\n\n"
        "<b>Фармонҳо</b>\n"
        "/start — оғоз\n"
        "/darkhost — дархостҳои ман\n"
        "/bekor — бекор кардан\n"
        "/kumak — ҳамин дастур\n"
        + ("/admin — панели роҳбарият\n" if admin else "")
        + "\n"
        "<i>То ҷавоби роҳбарият дархостро бекор карда метавонед.</i>"
    )


def _my_requests_text(rows: list[dict]) -> str:
    if not rows:
        return (
            "📋 <b>Дархостҳои ман</b>\n\n"
            "Ҳоло дархост надоред.\n"
            "«📝 Дархости нав»-ро пахш кунед."
        )
    lines = ["📋 <b>Дархостҳои охирини шумо</b>", ""]
    for rec in rows:
        meta = TYPES.get(rec["type"], {"emoji": "📋", "third": "Дархост"})
        extra = ""
        if rec.get("target_date"):
            extra = f" · {_date_short(rec['target_date'])}"
        elif rec.get("minutes"):
            extra = f" · {_human_minutes(rec['minutes'])}"
        lines.append(
            f"<code>#{rec['id']}</code> {meta['emoji']} {meta['third']}{extra}"
        )
        lines.append(f"    {STATUS_WORD.get(rec['status'], rec['status'])} · {_stamp(rec['created_at'])}")
        lines.append("")
    return "\n".join(lines).strip()


# ── Давомот ─────────────────────────────────────────────────────────────

def _date_words(day: str | None = None) -> str:
    """«30 сентябр, сешанбе»"""
    d = cfg.parse_dt(day) if day else cfg.now()
    d = d or cfg.now()
    return f"{d.day} {MONTHS_GEN[d.month - 1]}, {WEEKDAYS[d.weekday()]}"


def _late_note(rec: dict) -> str:
    """«(17 дақ. дер)» ё холӣ — нисбат ба вақти оғози кор ва муҳлати иловагӣ."""
    arrived, planned = cfg.parse_dt(rec.get("arrived_at")), cfg.parse_dt(rec.get("scheduled_at"))
    if not arrived or not planned:
        return ""
    late = int((arrived - planned).total_seconds() // 60)
    if late <= db.get_schedule()["grace"]:
        return ""
    return f" ({_human_minutes(late)} дер)"


def _att_prompt_text(name: str, clock: str, reminder: bool = False) -> str:
    first = _esc(_short_name(name).split()[0]) if name else ""
    if reminder:
        return (
            "⏰ <b>Ёдоварӣ</b>\n\n"
            f"{first}, шумо ҳанӯз ҷавоб надодед.\n"
            "<b>Ба кор омадед?</b>"
        )
    return (
        f"☀️ <b>Рӯз ба хайр, {first}!</b>\n\n"
        f"Вақти кор шуд — соати {clock}.\n"
        "<b>Ба кор омадед?</b>"
    )


def _att_eta_text(key: str) -> str:
    now = cfg.now()
    if key.isdigit():
        return f"тақрибан соати {(now + timedelta(minutes=int(key))).strftime('%H:%M')}"
    return {
        "noon": "баъди нисфирӯзӣ",
        "today": "имрӯз намеояд",
        "tomorrow": "пагоҳ меояд",
    }.get(key, key)


def _att_group_absent(rec: dict) -> str:
    return (
        f"🔴 <b>{_esc(_short_name(rec['name']))}</b> ҳанӯз ба кор наомадааст\n"
        f"📝 Сабаб: <i>{_esc(rec.get('reason') or '—')}</i>\n"
        f"🕐 Кай меояд: <b>{_esc(rec.get('eta') or '—')}</b>"
    )


def daily_report_text(day: dict) -> str:
    """Ҳисоботи давомоти рӯз барои гурӯҳи роҳбарият."""
    groups: dict[str, list[dict]] = {k: [] for k in ("on_time", "late", "absent", "leave", "pending")}
    for item in day["items"]:
        cell = item.get("cell")
        if cell and cell["s"] in groups:
            groups[cell["s"]].append({**item, **cell})

    def names(rows, fmt, limit=25):
        out = [fmt(r) for r in rows[:limit]]
        if len(rows) > limit:
            out.append(f"   … ва боз {len(rows) - limit} нафар")
        return out

    s = day["summary"]
    lines = [
        f"📋 <b>Давомоти имрӯз</b> · {_date_words(day['date'])}",
        f"Оғози кор: <b>{day['schedule']['time']}</b>"
        + (" (баъзеҳо вақти дигар доранд)" if any(it.get("custom") for it in day["items"]) else ""),
        "",
        f"✅ Сари вақт омаданд: <b>{s['on_time']}</b>",
    ]
    if groups["late"]:
        lines.append(f"⏰ Дер омаданд: <b>{len(groups['late'])}</b>")
        lines += names(sorted(groups["late"], key=lambda r: -r["late"]), lambda r:
                       f"   • {_esc(_short_name(r['name']))} — {r['t']} (+{_human_minutes(r['late'])})")
    if groups["absent"]:
        lines.append(f"🔴 Наомаданд: <b>{len(groups['absent'])}</b>")
        lines += names(groups["absent"], lambda r:
                       f"   • {_esc(_short_name(r['name']))} — {_esc(r['reason'] or 'сабаб нагуфт')}"
                       + (f" · {_esc(r['eta'])}" if r["eta"] else ""))
    if groups["leave"]:
        lines.append(f"🌴 Дар рухсатӣ: <b>{len(groups['leave'])}</b>")
        lines += names(groups["leave"], lambda r: f"   • {_esc(_short_name(r['name']))}")
    if groups["pending"]:
        lines.append(f"❔ Ҷавоб надоданд: <b>{len(groups['pending'])}</b>")
        lines.append("   " + ", ".join(_esc(_short_name(r["name"])) for r in groups["pending"][:40]))
    # Онҳое, ки вақти кориашон баъдтар сар мешавад (масалан, аз 14:00)
    now_clock = cfg.now().strftime("%H:%M")
    later = sorted((it for it in day["items"] if not it.get("cell") and it.get("active")
                    and it.get("works") and (it.get("start") or "") > now_clock),
                   key=lambda it: it["start"])
    if later:
        lines.append(f"🕑 Кори онҳо дертар сар мешавад: <b>{len(later)}</b>")
        lines += names(later, lambda r: f"   • {_esc(_short_name(r['name']))} — аз {r['start']}")
    return "\n".join(lines)


# ══════════════════════════════════════════════════════════════════════════
#  Амалҳои муштарак (бот + панели веб онҳоро истифода мебаранд)
# ══════════════════════════════════════════════════════════════════════════

async def apply_decision(bot: AsyncTeleBot, req_id: int, decision: str, admin_name: str) -> tuple[bool, str]:
    """
    Қарори роҳбарият. Ҳам аз тугмаи гурӯҳ, ҳам аз панели веб даъват мешавад.
    Бармегардонад: (муваффақ, паём).
    """
    rec = db.get_request(req_id)
    if rec is None:
        return False, "Дархост ёфт нашуд."

    if rec["status"] != "pending":
        return False, f"Ба ин дархост аллакай ҷавоб дода шуд: {STATUS_WORD.get(rec['status'], rec['status'])}"

    if not db.update_status(req_id, decision, admin_name):
        return False, "Каси дигар ҳозир ба ин дархост ҷавоб дод."

    rec = db.get_request(req_id) or rec

    # 1. Паёми гурӯҳро нав мекунем
    if rec.get("group_msg_id"):
        await _safe(bot.edit_message_text(
            _group_text(rec), chat_id=GROUP_ID, message_id=rec["group_msg_id"],
            reply_markup=_kb_admin_after(req_id),
        ))

    # 2. Тугмаи «бекор кардан»-ро аз паёми ҳамкор мегирем
    if rec.get("worker_msg_id"):
        await _safe(bot.edit_message_reply_markup(
            chat_id=rec["user_id"], message_id=rec["worker_msg_id"], reply_markup=None,
        ))

    # 3. Ба ҳамкор хабар медиҳем
    await _safe(bot.send_message(rec["user_id"], _decision_text(rec, decision, admin_name)))

    # 4. Барои «дер мекунам» — санҷиши омадан таъин мекунем
    if decision == "accepted" and rec["type"] == "late" and rec.get("deadline_at"):
        try:
            db.create_arrival_check(req_id, rec["user_id"], rec["deadline_at"])
        except Exception as exc:
            log.error("❌ Arrival check сохта нашуд (#%d): %s", req_id, exc)

    # 5. Барои «рӯзи дигар намеоям» (агар давомот фаъол бошад) — рухсатӣ қайд мешавад
    if decision == "accepted" and rec["type"] == "future_absent" and rec.get("target_date") and cfg.ATTENDANCE:
        try:
            db.admin_set_attendance(rec["user_id"], rec["target_date"], "leave", reason=rec.get("reason"))
        except Exception as exc:
            log.error("❌ Рухсатии оянда дар давомот сабт нашуд (#%d): %s", req_id, exc)

    return True, "Иҷозат дода шуд" if decision == "accepted" else "Рад карда шуд"


def _decision_text(rec: dict, decision: str, admin_name: str) -> str:
    who = _esc(_short_name(admin_name))

    if decision == "rejected":
        date_note = (f" (барои санаи <b>{_esc(_date_full(rec.get('target_date')))}</b>)"
                     if rec.get("target_date") else "")
        return (
            "✋ <b>Дархост рад шуд</b>\n\n"
            f"<b>{who}</b> ба дархости <code>#{rec['id']}</code>{date_note} иҷозат надод.\n"
            "Барои тафсилот бо роҳбарият гап занед."
        )

    lines = [
        "🎉 <b>Иҷозат дода шуд!</b>",
        "",
        f"<b>{who}</b> дархости <code>#{rec['id']}</code>-ро қабул кард.",
    ]

    req_type = rec["type"]
    until = _clock(rec.get("deadline_at"))

    if req_type == "absent":
        lines += ["", "🌿 Роҳбарият медонад, ки имрӯз намеоед.", "Ҳамааш хуб шавад! 🙏"]
    elif req_type == "future_absent":
        lines += [
            "",
            f"📅 Роҳбарият медонад, ки санаи <b>{_esc(_date_full(rec.get('target_date')))}</b> намеоед.",
            "Ҳамааш хуб шавад! 🙏",
        ]
    elif rec.get("minutes") and rec.get("deadline_at"):
        if req_type == "late":
            lines += ["", f"🕰 Интизорем, ки то соати <b>{until}</b> меоед.",
                      "🔔 Ҳамон вақт мепурсам, ки расидед ё не."]
        elif req_type == "leaving_early":
            lines += ["", f"🌅 Соати <b>{until}</b> метавонед равед.",
                      f"🔔 {cfg.REMINDER_LEAD} дақиқа пеш хабар медиҳам."]
        elif req_type == "at_work_waiting":
            lines += ["", f"☕ То соати <b>{until}</b> вақт доред ({_human_minutes(rec['minutes'])}).",
                      f"🔔 {cfg.REMINDER_LEAD} дақиқа пеш хабар медиҳам."]

    return "\n".join(lines)


async def send_worker_message(bot: AsyncTeleBot, req_id: int, text: str, admin_name: str) -> tuple[bool, str]:
    """Паёми озод аз роҳбарият ба ҳамкор (аз гурӯҳ ё аз панели веб)."""
    rec = db.get_request(req_id)
    if not rec:
        return False, "Дархост ёфт нашуд."

    body = (
        "💬 <b>Паём аз роҳбарият</b>\n\n"
        f"👤 <b>{_esc(_short_name(admin_name))}</b>\n\n"
        f"{_esc(text)}"
    )
    ok = await _safe(bot.send_message(rec["user_id"], body))
    if ok is None:
        return False, "Паём нарасид — шояд корманд ботро бастааст."
    return True, "Паём фиристода шуд"


# ══════════════════════════════════════════════════════════════════════════
#  Ба қайд гирифтани handler-ҳо
# ══════════════════════════════════════════════════════════════════════════

def register_handlers(bot: AsyncTeleBot) -> None:

    # ── дохилиҳо ────────────────────────────────────────────────────────

    async def show_menu(chat_id: int, user, greet: bool = True) -> None:
        db.touch_employee(user.id, _display_name(user), user.username)
        admin = await sync_user_menu(bot, user.id)
        if greet:
            await _safe(bot.send_message(
                chat_id, _welcome(user.first_name or "ҳамкор"), reply_markup=_main_reply_kb(admin)))
        if cfg.ATTENDANCE:
            await _safe(bot.send_message(
                chat_id, f"{_today_line(user.id)}\n\n<b>Чӣ кор мекунем?</b> Интихоб кунед:",
                reply_markup=_kb_home()))
        else:
            await _safe(bot.send_message(
                chat_id, "<b>Чӣ дархост доред?</b>\nЯкеро интихоб кунед:", reply_markup=_kb_types()))

    async def not_available(chat_id: int, user) -> None:
        """Тугмаи кӯҳна (омадам/рафтам/реҷа) дар реҷаи «танҳо дархостҳо» — клавиатураи нав."""
        db.clear_state(user.id)
        admin = await sync_user_menu(bot, user.id)
        await _safe(bot.send_message(
            chat_id,
            "ℹ️ Ин тугма дигар кор намекунад — ҳозирӣ дар ҷадвали корхона гузошта мешавад.\n"
            "Бот барои дархост ба роҳбарият аст.",
            reply_markup=_main_reply_kb(admin)))
        await _safe(bot.send_message(chat_id, "<b>Чӣ дархост доред?</b>\nЯкеро интихоб кунед:",
                                     reply_markup=_kb_types()))

    # ── «Ман омадам» / «Ман рафтам» / «Реҷаи кори ман» (тугмаи доимӣ ва inline) ──

    async def do_arrive(chat_id: int, user) -> None:
        uid = user.id
        db.clear_state(uid)
        db.touch_employee(uid, _display_name(user), user.username)
        result, rec = db.attendance_self_arrive(uid)
        if result in ("ok", "late_ok") and rec:
            clock = _clock(rec["arrived_at"])
            late = _late_note(rec)
            text_ok = (f"✅ <b>Қайд шуд.</b> Соати <b>{clock}</b> ба кор омадед{late}.\n\nКори хуб! ☀️\n"
                       f"<i>Вақте аз кор меравед, «{LEFT_BUTTON}»-ро пахш кунед.</i>")
            if rec.get("msg_id"):            # саволи субҳ ҳам буд — тугмаҳояш дигар лозим нест
                await _safe(bot.edit_message_reply_markup(chat_id=uid, message_id=rec["msg_id"], reply_markup=None))
            await _safe(bot.send_message(chat_id, text_ok, reply_markup=_kb_att_left(rec["id"])))
            if result == "late_ok":
                await _safe(bot.send_message(
                    GROUP_ID, f"🟢 <b>{_esc(_short_name(rec['name']))}</b> ба кор омад — <b>{clock}</b>{late}"))
        elif result == "already" and rec:
            await _safe(bot.send_message(
                chat_id,
                f"ℹ️ Омадани шумо имрӯз соати <b>{_clock(rec.get('arrived_at'))}</b> қайд шуда буд.\n"
                "Дар як рӯз як бор қайд мешавад."))
        elif result == "leave":
            await _safe(bot.send_message(chat_id, "🌴 Шумо имрӯз дар рухсатӣ ҳастед."))
        else:
            await _safe(bot.send_message(chat_id, "⚠️ Хато шуд. /start-ро пахш кунед ва аз нав кӯшиш кунед."))

    async def do_leave(chat_id: int, user) -> None:
        uid = user.id
        db.clear_state(uid)
        result, rec = db.attendance_mark_left(uid)
        if result == "ok":
            await _safe(bot.send_message(chat_id, _left_text(rec)))
        elif result == "already":
            await _safe(bot.send_message(
                chat_id,
                f"ℹ️ Рафтани шумо имрӯз соати <b>{_clock(rec.get('left_at'))}</b> қайд шуда буд.\n"
                "Дар як рӯз як бор қайд мешавад."))
        else:
            await _safe(bot.send_message(
                chat_id,
                "ℹ️ Имрӯз омадани шумо ба кор қайд нашудааст.\n"
                f"Аввал «{ARRIVE_BUTTON}»-ро пахш кунед.", reply_markup=_kb_home()))

    async def do_plan(chat_id: int, user) -> None:
        db.touch_employee(user.id, _display_name(user), user.username)
        await _safe(bot.send_message(chat_id, _plan_text(user.id)))

    @bot.callback_query_handler(func=lambda c: c.data in ("me:in", "me:out", "me:plan"))
    async def cb_me(call: CallbackQuery):
        await _safe(bot.answer_callback_query(call.id))
        if not cfg.ATTENDANCE:
            await _safe(bot.edit_message_reply_markup(
                chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=None))
            await not_available(call.message.chat.id, call.from_user)
            return
        action = {"me:in": do_arrive, "me:out": do_leave, "me:plan": do_plan}[call.data]
        await action(call.message.chat.id, call.from_user)

    @bot.message_handler(commands=["reja", "jadval"], func=_private)
    async def cmd_plan(message: Message):
        if not cfg.ATTENDANCE:
            await not_available(message.chat.id, message.from_user)
            return
        await do_plan(message.chat.id, message.from_user)

    async def ask_future_date(chat_id: int, message_id: int | None = None) -> None:
        meta = TYPES["future_absent"]
        text = f"{meta['emoji']} <b>{meta['self']}</b>\n\n{meta['date_q']}"
        if message_id:
            edited = await _safe(bot.edit_message_text(
                text, chat_id=chat_id, message_id=message_id, reply_markup=_kb_future_dates()))
            if edited is not None:
                return
        await _safe(bot.send_message(chat_id, text, reply_markup=_kb_future_dates()))

    async def ask_reason(chat_id: int, req_type: str, message_id: int | None = None,
                         target_date: str | None = None) -> None:
        meta = TYPES[req_type]
        head = f"{meta['emoji']} <b>{meta['self']}</b>"
        if target_date:
            head += f"\n📆 Сана: <b>{_esc(_date_full(target_date))}</b>"
        text = f"{head}\n\n{meta['reason_q']}"
        if message_id:
            edited = await _safe(bot.edit_message_text(
                text, chat_id=chat_id, message_id=message_id, reply_markup=_kb_reasons(req_type)))
            if edited is not None:
                return
        await _safe(bot.send_message(chat_id, text, reply_markup=_kb_reasons(req_type)))

    async def ask_minutes(chat_id: int, req_type: str, message_id: int | None = None) -> None:
        meta = TYPES[req_type]
        text = (
            f"{meta['emoji']} <b>{meta['self']}</b>\n\n"
            f"⏳ {meta['time_q']}\n"
            "<i>Дақиқаро интихоб кунед:</i>"
        )
        if message_id:
            edited = await _safe(bot.edit_message_text(
                text, chat_id=chat_id, message_id=message_id, reply_markup=_kb_minutes()))
            if edited is not None:
                return
        await _safe(bot.send_message(chat_id, text, reply_markup=_kb_minutes()))

    async def ask_confirm(chat_id: int, state: dict, message_id: int | None = None) -> None:
        text = _preview(state["type"], state["reason"], state.get("minutes", 0), state.get("target_date"))
        if message_id:
            edited = await _safe(bot.edit_message_text(
                text, chat_id=chat_id, message_id=message_id, reply_markup=_kb_confirm()))
            if edited is not None:
                return
        await _safe(bot.send_message(chat_id, text, reply_markup=_kb_confirm()))

    async def advance_after_reason(chat_id: int, user_id: int, state: dict,
                                   message_id: int | None = None) -> None:
        if TYPES[state["type"]]["ask_time"]:
            state["step"] = "minutes"
            db.set_state(user_id, state)
            await ask_minutes(chat_id, state["type"], message_id)
        else:
            state["step"] = "confirm"
            state["minutes"] = 0
            db.set_state(user_id, state)
            await ask_confirm(chat_id, state, message_id)

    async def submit(chat_id: int, user, state: dict) -> None:
        req_type = state["type"]
        reason = state.get("reason", "—")
        minutes = int(state.get("minutes", 0))
        target_date = state.get("target_date")
        db.touch_employee(user.id, _display_name(user), user.username)
        name = _official_name(user)                 # дар гурӯҳ — номи расмӣ
        req_id = db.add_request(user.id, name, req_type, reason, minutes, target_date=target_date)
        rec = db.get_request(req_id)
        if not rec:
            await _safe(bot.send_message(chat_id, "⚠️ Хато шуд. Боз як бор кӯшиш кунед."))
            return

        sent = await _safe(bot.send_message(
            GROUP_ID, _group_text(rec), reply_markup=_kb_admin_decision(req_id)))

        if sent is None:
            db.cancel_request(req_id)
            await _safe(bot.send_message(
                chat_id,
                "⚠️ <b>Дархост ба роҳбарият нарасид</b>\n\n"
                "Дархост ба гурӯҳи роҳбарият фиристода нашуд. Лутфан ба маъмурият хабар диҳед.",
            ))
            log.error("❌ Ба гурӯҳ %s фиристода нашуд (дархост #%d)", GROUP_ID, req_id)
            return

        db.update_group_msg_id(req_id, sent.message_id)
        rec = db.get_request(req_id) or rec

        kb = InlineKeyboardMarkup()
        kb.add(InlineKeyboardButton("❌ Бекор кардани дархост", callback_data=f"c:{req_id}"))
        receipt = await _safe(bot.send_message(chat_id, _worker_receipt(rec), reply_markup=kb))
        if receipt is not None:
            db.update_worker_msg_id(req_id, receipt.message_id)

        # «Намеоям / дер мекунам» → давомоти имрӯз худкор «наомад» бо ҳамин сабаб;
        # саволи субҳ (агар фиристода шуда бошад) дигар лозим нест.
        try:
            att = (db.attendance_from_request(user.id, req_type, reason, rec.get("deadline_at"))
                   if cfg.ATTENDANCE else None)
        except Exception as exc:
            att = None
            log.error("Давомот аз дархост #%d сабт нашуд: %s", req_id, exc)
        if att and att.get("msg_id"):
            await _safe(bot.edit_message_text(
                "📝 <b>Қайд шуд.</b>\n\nСабабро аз дархостатон гирифтем. "
                "Вақте ба кор омадед, тугмаи поёнро пахш кунед.",
                chat_id=user.id, message_id=att["msg_id"],
                reply_markup=_kb_att_arrived(att["id"]),
            ))

    # ── фармонҳо ────────────────────────────────────────────────────────

    @bot.message_handler(commands=["start"], func=_private)
    async def cmd_start(message: Message):
        db.clear_state(message.from_user.id)
        await show_menu(message.chat.id, message.from_user)

    @bot.message_handler(commands=["help", "kumak"], func=_private)
    async def cmd_help(message: Message):
        admin = await sync_user_menu(bot, message.from_user.id)
        await _safe(bot.send_message(message.chat.id, _help_text(admin), reply_markup=_main_reply_kb(admin)))

    @bot.message_handler(commands=["darkhost", "holat", "status", "my"], func=_private)
    async def cmd_status(message: Message):
        await sync_user_menu(bot, message.from_user.id)
        rows = db.get_user_requests(message.from_user.id, 5)
        await _safe(bot.send_message(message.chat.id, _my_requests_text(rows)))

    @bot.message_handler(commands=["bekor", "cancel"], func=_private)
    async def cmd_cancel(message: Message):
        had = db.clear_state(message.from_user.id)
        text = ("❌ Бекор карда шуд." if had
                else "ℹ️ Ҳозир ягон дархости нотамом нест.")
        await _safe(bot.send_message(message.chat.id, f"{text}\n\nБарои оғози нав /start-ро пахш кунед."))

    @bot.message_handler(commands=["admin", "panel"], func=_private)
    async def cmd_admin(message: Message):
        db.clear_state(message.from_user.id)
        is_admin = await sync_user_menu(bot, message.from_user.id, force=True)

        if not is_admin:
            kb = InlineKeyboardMarkup(row_width=1)
            kb.add(InlineKeyboardButton("🌐 Кушодан дар браузер", url=cfg.WEBAPP_URL))
            await _safe(bot.send_message(
                message.chat.id,
                "🔐 <b>Панели роҳбарият</b>\n\n"
                "Ин бахш танҳо барои админҳои гурӯҳ ва роҳбарият аст.\n"
                "Агар логин ва рамзи панел дошта бошед, аз браузер ворид шавед:\n"
                f"<i>{_esc(cfg.WEBAPP_URL)}</i>",
                reply_markup=kb,
                link_preview_options=LinkPreviewOptions(is_disabled=True),
            ))
            return

        kb = InlineKeyboardMarkup(row_width=1)
        kb.add(InlineKeyboardButton("📱 Кушодан дар Telegram", web_app=WebAppInfo(url=cfg.WEBAPP_URL)))
        kb.add(InlineKeyboardButton("🌐 Кушодан дар браузер", url=cfg.WEBAPP_URL))
        scope_line = ("Давомот, дархостҳо, кормандон ва омор — дар як ҷо."
                      if cfg.ATTENDANCE else "Дархостҳо, кормандон ва омор — дар як ҷо.")

        await _safe(bot.send_message(
            message.chat.id,
            "🛡 <b>Панели роҳбарият</b>\n\n"
            f"{scope_line}\n\n"
            "📱 <b>Telegram</b> — ҳамин ҷо мекушояд.\n"
            "🌐 <b>Браузер</b> — барои компютер ва планшет.\n\n"
            "✅ Шумо админ ҳастед — воридшавӣ <b>бидуни рамз</b>.\n"
            "Тугмаи <b>«Панел»</b> дар поёни чат низ фаъол аст.\n\n"
            f"<i>Суроға: {_esc(cfg.WEBAPP_URL)}</i>",
            reply_markup=kb,
            link_preview_options=LinkPreviewOptions(is_disabled=True),
        ))

    # ── тугмаҳо: интихоби вазъият ───────────────────────────────────────

    @bot.callback_query_handler(func=lambda c: c.data.startswith("t:") or c.data.startswith("type_"))
    async def cb_type(call: CallbackQuery):
        req_type = call.data.split(":", 1)[1] if call.data.startswith("t:") else call.data[5:]
        if req_type not in TYPES:
            await _safe(bot.answer_callback_query(call.id, "Чунин интихоб нест"))
            return

        open_reqs = db.get_open_requests(call.from_user.id)
        if len(open_reqs) >= cfg.MAX_OPEN_REQUESTS:
            rec = open_reqs[0]
            kb = InlineKeyboardMarkup()
            kb.add(InlineKeyboardButton("❌ Дархости пешинаро бекор кардан",
                                        callback_data=f"c:{rec['id']}"))
            await _safe(bot.answer_callback_query(call.id, "Дархости интизори ҷавоб доред"))
            await _safe(bot.send_message(
                call.message.chat.id,
                f"⏳ <b>Дархости <code>#{rec['id']}</code> ҳанӯз ҷавоб нагирифтааст.</b>\n\n"
                "Интизор шавед ё онро бекор кунед.",
                reply_markup=kb,
            ))
            return

        if TYPES[req_type].get("ask_date"):
            db.set_state(call.from_user.id, {"step": "date", "type": req_type})
            await _safe(bot.answer_callback_query(call.id))
            await ask_future_date(call.message.chat.id, call.message.message_id)
            return

        db.set_state(call.from_user.id, {"step": "reason", "type": req_type})
        await _safe(bot.answer_callback_query(call.id))
        await ask_reason(call.message.chat.id, req_type, call.message.message_id)

    # ── тугмаҳо: санаи оянда ────────────────────────────────────────────

    @bot.callback_query_handler(func=lambda c: c.data.startswith("dt:"))
    async def cb_future_date(call: CallbackQuery):
        state = db.get_state(call.from_user.id)
        if not state or state.get("step") not in ("date", "date_text"):
            await _safe(bot.answer_callback_query(call.id, "Ин амал аллакай тамом шуд. /start-ро пахш кунед"))
            return

        choice = call.data.split(":", 1)[1]
        await _safe(bot.answer_callback_query(call.id))

        if choice == "x":
            state["step"] = "date_text"
            db.set_state(call.from_user.id, state)
            kb = InlineKeyboardMarkup()
            kb.row(InlineKeyboardButton("‹ Бозгашт", callback_data="f:back_date"),
                   InlineKeyboardButton("❌ Бекор", callback_data="f:cancel"))
            await _safe(bot.edit_message_text(
                "✍️ <b>Санаро нависед:</b>\n\n"
                "Масалан: <code>15.12</code> ё <code>15.12.2026</code>\n"
                "<i>Фақат санаи ояндаро нависед.</i>",
                chat_id=call.message.chat.id, message_id=call.message.message_id,
                reply_markup=kb,
            ))
            return

        iso, err = _parse_future_date(choice)
        if not iso:
            await _safe(bot.answer_callback_query(call.id, err or "Сана нодуруст аст"))
            return

        state["target_date"] = iso
        state["step"] = "reason"
        db.set_state(call.from_user.id, state)
        await ask_reason(call.message.chat.id, state["type"], call.message.message_id, target_date=iso)

    # ── тугмаҳо: сабаб ──────────────────────────────────────────────────

    @bot.callback_query_handler(func=lambda c: c.data.startswith("r:"))
    async def cb_reason(call: CallbackQuery):
        state = db.get_state(call.from_user.id)
        if not state or state.get("step") != "reason":
            await _safe(bot.answer_callback_query(call.id, "Ин амал аллакай тамом шуд. /start-ро пахш кунед"))
            return

        choice = call.data.split(":", 1)[1]
        await _safe(bot.answer_callback_query(call.id))

        if choice == "x":
            state["step"] = "reason_text"
            db.set_state(call.from_user.id, state)
            await _safe(bot.edit_message_text(
                "✍️ <b>Сабабро кӯтоҳ нависед:</b>",
                chat_id=call.message.chat.id, message_id=call.message.message_id,
                reply_markup=_kb_cancel_only(),
            ))
            return

        try:
            state["reason"] = TYPES[state["type"]]["reasons"][int(choice)]
        except (ValueError, IndexError, KeyError):
            await _safe(bot.answer_callback_query(call.id, "Сабаб ёфт нашуд"))
            return

        await advance_after_reason(call.message.chat.id, call.from_user.id,
                                   state, call.message.message_id)

    # ── тугмаҳо: дақиқа ─────────────────────────────────────────────────

    @bot.callback_query_handler(func=lambda c: c.data.startswith("m:"))
    async def cb_minutes(call: CallbackQuery):
        state = db.get_state(call.from_user.id)
        if not state or state.get("step") != "minutes":
            await _safe(bot.answer_callback_query(call.id, "Ин амал аллакай тамом шуд. /start-ро пахш кунед"))
            return

        choice = call.data.split(":", 1)[1]
        await _safe(bot.answer_callback_query(call.id))

        if choice == "x":
            state["step"] = "minutes_text"
            db.set_state(call.from_user.id, state)
            await _safe(bot.edit_message_text(
                f"✍️ <b>Чанд дақиқа?</b>\n<i>Танҳо рақам нависед (1–{MINUTES_MAX}).</i>",
                chat_id=call.message.chat.id, message_id=call.message.message_id,
                reply_markup=_kb_cancel_only(),
            ))
            return

        state["minutes"] = int(choice)
        state["step"] = "confirm"
        db.set_state(call.from_user.id, state)
        await ask_confirm(call.message.chat.id, state, call.message.message_id)

    # ── тугмаҳо: идоракунии раванд ──────────────────────────────────────

    @bot.callback_query_handler(func=lambda c: c.data.startswith("f:") or c.data == "cancel_flow")
    async def cb_flow(call: CallbackQuery):
        action = call.data.split(":", 1)[1] if call.data.startswith("f:") else "cancel"
        uid = call.from_user.id
        chat_id = call.message.chat.id
        mid = call.message.message_id

        if action == "cancel":
            db.clear_state(uid)
            await _safe(bot.answer_callback_query(call.id, "❌ Бекор шуд"))
            await _safe(bot.edit_message_text(
                "❌ <b>Бекор шуд.</b>\n\nБарои дархости нав /start-ро пахш кунед.",
                chat_id=chat_id, message_id=mid,
            ))
            return

        if action == "back_type":
            db.clear_state(uid)
            await _safe(bot.answer_callback_query(call.id))
            await _safe(bot.edit_message_text(
                "<b>Интихоб кунед:</b>",
                chat_id=chat_id, message_id=mid, reply_markup=_kb_types(),
            ))
            return

        state = db.get_state(uid)
        if not state:
            await _safe(bot.answer_callback_query(call.id, "Ин амал аллакай тамом шуд. /start-ро пахш кунед"))
            return

        if action == "back_date":
            state["step"] = "date"
            state.pop("target_date", None)
            state.pop("reason", None)
            db.set_state(uid, state)
            await _safe(bot.answer_callback_query(call.id))
            await ask_future_date(chat_id, mid)
            return

        if action == "back_reason":
            state["step"] = "reason"
            state.pop("minutes", None)
            db.set_state(uid, state)
            await _safe(bot.answer_callback_query(call.id))
            await ask_reason(chat_id, state["type"], mid, target_date=state.get("target_date"))
            return

        if action == "send":
            if state.get("step") != "confirm":
                await _safe(bot.answer_callback_query(call.id, "Аввал ҳамаи бандҳоро пур кунед"))
                return
            db.clear_state(uid)
            await _safe(bot.answer_callback_query(call.id, "📤 Фиристода шуд"))
            await _safe(bot.edit_message_reply_markup(
                chat_id=chat_id, message_id=mid, reply_markup=None))
            await submit(chat_id, call.from_user, state)

    # ── бекор кардани дархости фиристодашуда ────────────────────────────

    @bot.callback_query_handler(func=lambda c: c.data.startswith("c:") or c.data.startswith("cancel_req_"))
    async def cb_cancel_request(call: CallbackQuery):
        raw = call.data.split(":", 1)[1] if call.data.startswith("c:") else call.data[len("cancel_req_"):]
        try:
            req_id = int(raw)
        except ValueError:
            await _safe(bot.answer_callback_query(call.id, "Дархост ёфт нашуд"))
            return

        rec = db.get_request(req_id)
        if not rec:
            await _safe(bot.answer_callback_query(call.id, "Дархост ёфт нашуд"))
            return

        if rec["user_id"] != call.from_user.id:
            await _safe(bot.answer_callback_query(call.id, "Ин дархости шумо нест"))
            return

        if not db.cancel_request(req_id):
            await _safe(bot.answer_callback_query(
                call.id, f"Аллакай: {STATUS_WORD.get(rec['status'], rec['status'])}"))
            return

        await _safe(bot.answer_callback_query(call.id, "✅ Бекор шуд"))
        await _safe(bot.edit_message_text(
            f"🚫 <b>Дархости <code>#{req_id}</code> бекор карда шуд.</b>\n\n"
            "Барои дархости нав /start-ро пахш кунед.",
            chat_id=call.message.chat.id, message_id=call.message.message_id,
        ))

        rec = db.get_request(req_id)
        if rec and rec.get("group_msg_id"):
            await _safe(bot.edit_message_text(
                _group_text(rec), chat_id=GROUP_ID,
                message_id=rec["group_msg_id"], reply_markup=None,
            ))

    # ── қарори роҳбарият ────────────────────────────────────────────────

    @bot.callback_query_handler(
        func=lambda c: c.data.startswith("d:") or c.data.startswith("accept_") or c.data.startswith("reject_")
    )
    async def cb_decision(call: CallbackQuery):
        if not _from_group(call):
            await _safe(bot.answer_callback_query(call.id, "Танҳо дар гурӯҳи роҳбарият"))
            return

        if call.data.startswith("d:"):
            _, action, raw = call.data.split(":", 2)
            decision = "accepted" if action == "a" else "rejected"
        else:
            action, raw = call.data.split("_", 1)
            decision = "accepted" if action == "accept" else "rejected"

        try:
            req_id = int(raw)
        except ValueError:
            await _safe(bot.answer_callback_query(call.id, "Дархост ёфт нашуд"))
            return

        ok, msg = await apply_decision(bot, req_id, decision, _display_name(call.from_user))
        await _safe(bot.answer_callback_query(call.id, msg[:200]))

        if not ok:
            rec = db.get_request(req_id)
            if rec and rec.get("group_msg_id"):
                await _safe(bot.edit_message_text(
                    _group_text(rec), chat_id=GROUP_ID, message_id=rec["group_msg_id"],
                    reply_markup=_kb_admin_after(req_id) if rec["status"] != "cancelled" else None,
                ))

    # ── паём аз роҳбарият ба ҳамкор ─────────────────────────────────────

    @bot.callback_query_handler(func=lambda c: c.data.startswith("fb:") or c.data.startswith("feedback_"))
    async def cb_feedback(call: CallbackQuery):
        if not _from_group(call):
            await _safe(bot.answer_callback_query(call.id, "Танҳо дар гурӯҳи роҳбарият"))
            return

        raw = call.data.split(":", 1)[1] if call.data.startswith("fb:") else call.data[len("feedback_"):]
        try:
            req_id = int(raw)
        except ValueError:
            await _safe(bot.answer_callback_query(call.id, "Дархост ёфт нашуд"))
            return

        rec = db.get_request(req_id)
        if not rec:
            await _safe(bot.answer_callback_query(call.id, "Дархост ёфт нашуд"))
            return

        db.set_state(call.from_user.id, {
            "step": "admin_feedback",
            "req_id": req_id,
            "worker_id": rec["user_id"],
            "worker_name": rec["name"],
        })
        await _safe(bot.answer_callback_query(call.id, "✍️ Паёматонро ба гурӯҳ нависед"))
        await _safe(bot.send_message(
            GROUP_ID,
            f"✍️ <b>{_esc(_short_name(_display_name(call.from_user)))}</b>, "
            f"паёматонро ба <b>{_esc(_short_name(rec['name']))}</b> нависед.\n"
            "<i>Паёми навбатии шумо дар ин гурӯҳ ба ӯ меравад.</i>",
        ))

    # ── тасдиқи ҳамкор баъди ёдоварӣ ────────────────────────────────────

    @bot.callback_query_handler(
        func=lambda c: c.data.startswith("w:") or c.data.startswith("confirm_yes_") or c.data.startswith("confirm_no_")
    )
    async def cb_worker_confirm(call: CallbackQuery):
        if call.data.startswith("w:"):
            _, answer_key, raw = call.data.split(":", 2)
            answer = "yes" if answer_key == "y" else "no"
        else:
            parts = call.data.split("_")
            answer, raw = parts[1], parts[2]

        try:
            req_id = int(raw)
        except (ValueError, IndexError):
            await _safe(bot.answer_callback_query(call.id, "Дархост ёфт нашуд"))
            return

        rec = db.get_request(req_id)
        if not rec:
            await _safe(bot.answer_callback_query(call.id, "Дархост ёфт нашуд"))
            return

        if not db.update_worker_confirmation(req_id, answer):
            await _safe(bot.answer_callback_query(call.id, "Шумо аллакай ҷавоб додед"))
            return

        rec = db.get_request(req_id) or rec
        name = _esc(_short_name(rec["name"]))
        clock = cfg.now().strftime("%H:%M")

        if answer == "yes":
            await _safe(bot.answer_callback_query(call.id, "✅ Раҳмат!"))
            await _safe(bot.edit_message_text(
                "✨ <b>Ташаккур!</b>\n\nКори хуб! 🎉",
                chat_id=call.message.chat.id, message_id=call.message.message_id,
            ))
            await _safe(bot.send_message(
                GROUP_ID,
                f"✅ <b>{name}</b> тасдиқ кард, ки ҳамааш хуб аст.\n"
                f"<code>#{req_id}</code> · {clock}",
            ))
        else:
            await _safe(bot.answer_callback_query(call.id, "💬 Қабул шуд"))
            await _safe(bot.edit_message_text(
                "💬 <b>Фаҳмидем.</b>\n\nРоҳбарият огоҳ шуд ва бо шумо гап мезанад.",
                chat_id=call.message.chat.id, message_id=call.message.message_id,
            ))
            await _safe(bot.send_message(
                GROUP_ID,
                f"⚠️ <b>{name}</b> мегӯяд, ки ҳанӯз мушкил дорад.\n"
                f"<code>#{req_id}</code> · {clock}",
            ))

        if rec.get("group_msg_id"):
            await _safe(bot.edit_message_text(
                _group_text(rec), chat_id=GROUP_ID, message_id=rec["group_msg_id"],
                reply_markup=_kb_admin_after(req_id),
            ))

    # ── давомот: «Ба кор омадед?» ────────────────────────────────────────
    #   att:y:{id}    — омадам
    #   att:n:{id}    — наомадам → сабаб → кай меояд
    #   att:arr:{id}  — баъдтар омадам (пас аз «наомадам» ё дархост)
    #   att:back:{id} — бозгашт ба саволи аввал

    async def _att_record(call: CallbackQuery, attendance_id: int) -> dict | None:
        rec = db.get_attendance(attendance_id)
        if not rec or rec["user_id"] != call.from_user.id:
            await _safe(bot.answer_callback_query(call.id, "Ин савол барои шумо нест"))
            return None
        if rec["work_date"] != cfg.today_str():
            await _safe(bot.answer_callback_query(call.id, "Ин савол барои рӯзи дигар буд"))
            await _safe(bot.edit_message_reply_markup(
                chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=None))
            return None
        return rec

    @bot.callback_query_handler(func=lambda c: c.data.startswith("att:"))
    async def cb_attendance(call: CallbackQuery):
        if not cfg.ATTENDANCE:
            await _safe(bot.answer_callback_query(call.id, "Ин савол дигар фаъол нест"))
            await _safe(bot.edit_message_reply_markup(
                chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=None))
            return
        try:
            _, action, raw_id = call.data.split(":", 2)
            attendance_id = int(raw_id)
        except (TypeError, ValueError):
            await _safe(bot.answer_callback_query(call.id, "Хатогӣ. /start-ро пахш кунед"))
            return
        rec = await _att_record(call, attendance_id)
        if rec is None:
            return
        chat_id, mid = call.message.chat.id, call.message.message_id

        if action == "back":
            db.clear_state(call.from_user.id)
            if rec["status"] != "pending":
                await _safe(bot.answer_callback_query(call.id, "Ҷавоби шумо аллакай қайд шудааст"))
                await _safe(bot.edit_message_reply_markup(chat_id=chat_id, message_id=mid, reply_markup=None))
                return
            await _safe(bot.answer_callback_query(call.id))
            await _safe(bot.edit_message_text(
                _att_prompt_text(rec["name"], _clock(rec["scheduled_at"])),
                chat_id=chat_id, message_id=mid, reply_markup=_kb_att_prompt(attendance_id)))
            return

        if action in ("y", "arr"):
            was_absent = rec["status"] == "absent"
            if rec["status"] == "present":
                await _safe(bot.answer_callback_query(call.id, "Омадани шумо аллакай қайд шудааст"))
                await _safe(bot.edit_message_reply_markup(chat_id=chat_id, message_id=mid, reply_markup=None))
                return
            if rec["status"] == "leave" or not db.set_attendance_present(attendance_id):
                await _safe(bot.answer_callback_query(call.id, "Ҷавоби шумо аллакай қайд шудааст"))
                return
            db.clear_state(call.from_user.id)
            rec = db.get_attendance(attendance_id) or rec
            clock = _clock(rec["arrived_at"])
            late = _late_note(rec)
            await _safe(bot.answer_callback_query(call.id, "✅ Қайд шуд"))
            await _safe(bot.edit_message_text(
                f"✅ <b>Қайд шуд.</b> Соати <b>{clock}</b> омадед{late}.\n\nКори хуб! ☀️\n"
                f"<i>Вақте аз кор меравед, «{LEFT_BUTTON}»-ро пахш кунед.</i>",
                chat_id=chat_id, message_id=mid, reply_markup=_kb_att_left(attendance_id)))
            if was_absent:
                await _safe(bot.send_message(
                    GROUP_ID,
                    f"🟢 <b>{_esc(_short_name(rec['name']))}</b> ба кор омад — <b>{clock}</b>{late}"))
            return

        if action == "out":
            result, rec = db.attendance_mark_left(call.from_user.id)
            if result == "not_present" or not rec or rec["id"] != attendance_id:
                await _safe(bot.answer_callback_query(call.id, "Имрӯз омадани шумо қайд нашудааст"))
                return
            if result == "already":
                await _safe(bot.answer_callback_query(
                    call.id, f"Рафтани шумо соати {_clock(rec.get('left_at'))} қайд шуда буд"))
                await _safe(bot.edit_message_reply_markup(chat_id=chat_id, message_id=mid, reply_markup=None))
                return
            await _safe(bot.answer_callback_query(call.id, "🚪 Қайд шуд"))
            await _safe(bot.edit_message_text(_left_text(rec), chat_id=chat_id, message_id=mid))
            return

        if action == "n":
            if rec["status"] != "pending":
                await _safe(bot.answer_callback_query(call.id, "Ҷавоби шумо аллакай қайд шудааст"))
                return
            db.set_state(call.from_user.id, {"step": "att_reason", "attendance_id": attendance_id})
            await _safe(bot.answer_callback_query(call.id))
            await _safe(bot.edit_message_text(
                "📝 <b>Чаро наомадед?</b>\n\nИнтихоб кунед ё худатон нависед:",
                chat_id=chat_id, message_id=mid, reply_markup=_kb_att_reasons(attendance_id)))
            return

        await _safe(bot.answer_callback_query(call.id))

    @bot.callback_query_handler(func=lambda c: c.data.startswith("atr:"))
    async def cb_att_reason(call: CallbackQuery):
        state = db.get_state(call.from_user.id)
        if not state or state.get("step") not in ("att_reason", "att_reason_text"):
            await _safe(bot.answer_callback_query(call.id, "Ин савол дигар фаъол нест"))
            return
        choice = call.data.split(":", 1)[1]
        await _safe(bot.answer_callback_query(call.id))
        if choice == "x":
            state["step"] = "att_reason_text"
            db.set_state(call.from_user.id, state)
            await _safe(bot.edit_message_text(
                "✍️ <b>Сабабро кӯтоҳ нависед:</b>",
                chat_id=call.message.chat.id, message_id=call.message.message_id,
                reply_markup=_kb_att_back(state["attendance_id"])))
            return
        try:
            reason = ATT_REASONS[int(choice)].split(" ", 1)[1]
        except (ValueError, IndexError):
            return
        state.update(step="att_eta", reason=reason)
        db.set_state(call.from_user.id, state)
        await _ask_att_eta(call.message.chat.id, state, call.message.message_id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("ate:"))
    async def cb_att_eta(call: CallbackQuery):
        state = db.get_state(call.from_user.id)
        if not state or state.get("step") not in ("att_eta", "att_eta_text"):
            await _safe(bot.answer_callback_query(call.id, "Ин савол дигар фаъол нест"))
            return
        choice = call.data.split(":", 1)[1]
        await _safe(bot.answer_callback_query(call.id))
        if choice == "x":
            state["step"] = "att_eta_text"
            db.set_state(call.from_user.id, state)
            await _safe(bot.edit_message_text(
                "✍️ <b>Кай меоед?</b>\n<i>Масалан: соати 10:30, баъди дарс, пагоҳ</i>",
                chat_id=call.message.chat.id, message_id=call.message.message_id,
                reply_markup=_kb_att_back(state["attendance_id"])))
            return
        await _safe(bot.edit_message_reply_markup(
            chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=None))
        await _finish_att_absence(call.message.chat.id, call.from_user.id, state, _att_eta_text(choice))

    async def _ask_att_eta(chat_id: int, state: dict, message_id: int | None = None) -> None:
        text = (f"📝 Сабаб: <i>{_esc(state['reason'])}</i>\n\n"
                "🕐 <b>Кай ба кор меоед?</b>")
        kb = _kb_att_eta(state["attendance_id"])
        if message_id:
            edited = await _safe(bot.edit_message_text(
                text, chat_id=chat_id, message_id=message_id, reply_markup=kb))
            if edited is not None:
                return
        await _safe(bot.send_message(chat_id, text, reply_markup=kb))

    async def _finish_att_absence(chat_id: int, user_id: int, state: dict, eta: str) -> None:
        db.clear_state(user_id)
        attendance_id = int(state.get("attendance_id", 0))
        rec = db.get_attendance(attendance_id)
        if (not rec or rec["user_id"] != user_id or rec["work_date"] != cfg.today_str()
                or not db.set_attendance_absent(attendance_id, state.get("reason", "—"), eta)):
            await _safe(bot.send_message(chat_id, "ℹ️ Ин савол дигар фаъол нест."))
            return
        rec = db.get_attendance(attendance_id) or rec
        await _safe(bot.send_message(
            chat_id,
            "🙏 <b>Ташаккур, ки хабар додед.</b> Роҳбарият огоҳ шуд.\n\n"
            f"📝 Сабаб: <i>{_esc(rec['reason'])}</i>\n"
            f"🕐 Кай меоед: <b>{_esc(rec['eta'])}</b>\n\n"
            "Вақте ба кор омадед, тугмаи поёнро пахш кунед 👇",
            reply_markup=_kb_att_arrived(attendance_id)))
        await _safe(bot.send_message(GROUP_ID, _att_group_absent(rec)))

    # ── санҷиши омадан аз дархости «дер мекунам» ─────────────────────────

    @bot.callback_query_handler(
        func=lambda c: c.data.startswith("a:") or c.data.startswith("arrival_arrived_") or c.data.startswith("arrival_notyet_")
    )
    async def cb_arrival(call: CallbackQuery):
        if call.data.startswith("a:"):
            _, answer_key, raw = call.data.split(":", 2)
            arrived = answer_key == "y"
        elif call.data.startswith("arrival_arrived_"):
            arrived, raw = True, call.data[len("arrival_arrived_"):]
        else:
            arrived, raw = False, call.data[len("arrival_notyet_"):]

        try:
            check_id = int(raw)
        except ValueError:
            await _safe(bot.answer_callback_query(call.id, "Ёфт нашуд"))
            return

        check = db.get_arrival_check(check_id)
        if not check:
            await _safe(bot.answer_callback_query(call.id, "Ёфт нашуд"))
            return
        if check["status"] != "pending":
            await _safe(bot.answer_callback_query(call.id, "Шумо аллакай ҷавоб додед"))
            return

        name = _esc(_short_name(check["name"]))
        clock = cfg.now().strftime("%H:%M")

        if arrived:
            if not db.set_check_arrived(check_id):
                await _safe(bot.answer_callback_query(call.id, "Шумо аллакай ҷавоб додед"))
                return
            db.update_worker_confirmation(check["request_id"], "yes")
            att = None
            try:                                  # давомоти имрӯз: «омад» бо вақти воқеӣ
                att = db.attendance_mark_arrived(call.from_user.id) if cfg.ATTENDANCE else None
            except Exception as exc:
                log.error("Давомот (arrival #%d): %s", check_id, exc)
            await _safe(bot.answer_callback_query(call.id, "✅ Хуш омадед!"))
            await _safe(bot.edit_message_text(
                f"🎉 <b>Хуш омадед!</b>\n\n"
                f"Роҳбарият медонад, ки соати <b>{clock}</b> расидед.\n"
                "Кори хуб! ✨",
                chat_id=call.message.chat.id, message_id=call.message.message_id,
                reply_markup=_kb_att_left(att["id"]) if att else None,
            ))
            await _safe(bot.send_message(
                GROUP_ID,
                f"🎉 <b>{name}</b> ба кор расид.\n"
                f"🕰 Соати <b>{clock}</b> · дархост <code>#{check['request_id']}</code>",
            ))
            return

        db.set_state(call.from_user.id, {
            "step": "arrival_reason",
            "check_id": check_id,
            "request_id": check["request_id"],
        })
        await _safe(bot.answer_callback_query(call.id))
        await _safe(bot.edit_message_text(
            "✍️ <b>Фаҳмо.</b>\n\nЧаро боз дер мемонед? Сабабашро кӯтоҳ нависед:",
            chat_id=call.message.chat.id, message_id=call.message.message_id,
            reply_markup=_kb_cancel_only(),
        ))

    @bot.callback_query_handler(func=lambda c: c.data.startswith("am:"))
    async def cb_arrival_minutes(call: CallbackQuery):
        state = db.get_state(call.from_user.id)
        if not state or state.get("step") != "arrival_minutes":
            await _safe(bot.answer_callback_query(call.id, "Ин раванд тамом шудааст"))
            return

        choice = call.data.split(":", 1)[1]
        await _safe(bot.answer_callback_query(call.id))

        if choice == "x":
            state["step"] = "arrival_minutes_text"
            db.set_state(call.from_user.id, state)
            await _safe(bot.edit_message_text(
                "✍️ <b>Боз чанд дақиқа?</b>\n<i>Танҳо рақам нависед.</i>",
                chat_id=call.message.chat.id, message_id=call.message.message_id,
                reply_markup=_kb_cancel_only(),
            ))
            return

        await _safe(bot.edit_message_reply_markup(
            chat_id=call.message.chat.id, message_id=call.message.message_id, reply_markup=None))
        await _finish_arrival_delay(bot, call.message.chat.id, call.from_user, state, int(choice))

    # ── матни озод дар чати шахсӣ ───────────────────────────────────────

    @bot.message_handler(func=lambda m: m.chat.type == "private", content_types=["text"])
    async def private_text(message: Message):
        uid = message.from_user.id
        text = (message.text or "").strip()
        state = db.get_state(uid)
        step = (state or {}).get("step")

        # тугмаҳои клавиатураи доимӣ
        if text.startswith("📝"):
            db.clear_state(uid)
            await sync_user_menu(bot, uid)
            await _safe(bot.send_message(message.chat.id, "<b>Чӣ дархост доред?</b>\nЯкеро интихоб кунед:",
                                         reply_markup=_kb_types()))
            return
        if text.startswith("📋"):
            await sync_user_menu(bot, uid)
            await _safe(bot.send_message(message.chat.id,
                                         _my_requests_text(db.get_user_requests(uid, 5))))
            return
        if text.startswith("ℹ️"):
            admin = await sync_user_menu(bot, uid)
            await _safe(bot.send_message(message.chat.id, _help_text(admin)))
            return
        if text.startswith(("✅", "🚪", "🗓")) and not cfg.ATTENDANCE:
            await not_available(message.chat.id, message.from_user)
            return
        if text.startswith("✅"):
            await do_arrive(message.chat.id, message.from_user)
            return
        if text.startswith("🚪"):
            await do_leave(message.chat.id, message.from_user)
            return
        if text.startswith("🗓"):
            await do_plan(message.chat.id, message.from_user)
            return

        if step in ("date", "date_text"):
            iso, err = _parse_future_date(text)
            if not iso:
                await _safe(bot.send_message(
                    message.chat.id,
                    f"⚠️ {err}\n\n<i>Масалан: <code>15.12</code> ё <code>15.12.2026</code></i>",
                    reply_markup=_kb_cancel_only(),
                ))
                return
            state["target_date"] = iso
            state["step"] = "reason"
            db.set_state(uid, state)
            await ask_reason(message.chat.id, state["type"], target_date=iso)
            return

        if step == "reason_text":
            state["reason"] = text[:400]
            await advance_after_reason(message.chat.id, uid, state)
            return

        if step == "minutes_text":
            minutes = _parse_minutes(text)
            if minutes is None:
                await _safe(bot.send_message(
                    message.chat.id,
                    f"💡 Танҳо рақам нависед — аз 1 то {MINUTES_MAX} (масалан: 20).",
                    reply_markup=_kb_cancel_only(),
                ))
                return
            state["minutes"] = minutes
            state["step"] = "confirm"
            db.set_state(uid, state)
            await ask_confirm(message.chat.id, state)
            return

        if step == "arrival_reason":
            state["delay_reason"] = text[:400]
            state["step"] = "arrival_minutes"
            db.set_state(uid, state)
            await _safe(bot.send_message(
                message.chat.id,
                "⏳ <b>Боз чанд дақиқа пас мерасед?</b>",
                reply_markup=_kb_extra_minutes(),
            ))
            return

        if step == "arrival_minutes_text":
            minutes = _parse_minutes(text)
            if minutes is None:
                await _safe(bot.send_message(
                    message.chat.id,
                    f"💡 Танҳо рақам нависед — аз 1 то {MINUTES_MAX}.",
                    reply_markup=_kb_cancel_only(),
                ))
                return
            await _finish_arrival_delay(bot, message.chat.id, message.from_user, state, minutes)
            return

        # Давомот: сабабро метавон ҳам бо тугма, ҳам бо матн гуфт
        if step in ("att_reason", "att_reason_text", "att_eta", "att_eta_text") and not text:
            return

        if step in ("att_reason", "att_reason_text"):
            state.update(step="att_eta", reason=text[:1000])
            db.set_state(uid, state)
            await _ask_att_eta(message.chat.id, state)
            return

        if step in ("att_eta", "att_eta_text"):
            await _finish_att_absence(message.chat.id, uid, state, text[:300])
            return

        if step in ("reason", "minutes", "confirm", "arrival_minutes"):
            await _safe(bot.send_message(
                message.chat.id,
                "💡 Аз тугмаҳои боло интихоб кунед.\n"
                "Барои бекор кардан — /bekor.",
            ))
            return

        # ҳолати оддӣ — менюи мухтасар, на матни пурраи хушомадед
        await sync_user_menu(bot, uid)
        await _safe(bot.send_message(
            message.chat.id,
            "📋 Барои фиристодани дархост яке аз инҳоро интихоб кунед:",
            reply_markup=_kb_types(),
        ))

    # ── матн дар гурӯҳ: паёми роҳбарият ─────────────────────────────────

    @bot.message_handler(
        func=lambda m: m.chat.id == GROUP_ID and bool(m.from_user), content_types=["text"]
    )
    async def group_text(message: Message):
        state = db.get_state(message.from_user.id)
        if not state or state.get("step") != "admin_feedback":
            return

        db.clear_state(message.from_user.id)
        ok, note = await send_worker_message(
            bot, state["req_id"], message.text or "", _display_name(message.from_user)
        )
        worker = _esc(_short_name(state.get("worker_name", "ҳамкор")))
        await _safe(bot.send_message(
            GROUP_ID,
            f"✅ Паём ба <b>{worker}</b> расид ✉️" if ok else f"⚠️ {note}",
        ))

    log.info("✅ Handler-ҳо ба қайд гирифта шуданд")


# ══════════════════════════════════════════════════════════════════════════
#  Ёрдамчиҳои дохилӣ
# ══════════════════════════════════════════════════════════════════════════

def _parse_minutes(text: str) -> int | None:
    digits = "".join(ch for ch in (text or "") if ch.isdigit())
    if not digits or len(digits) > 5:
        return None
    try:
        value = int(digits)
    except ValueError:
        return None
    return value if 0 < value <= MINUTES_MAX else None


def _parse_future_date(text: str) -> tuple[str | None, str | None]:
    """Санаи ояндаро мехонад: YYYY-MM-DD, DD.MM.YYYY ё DD.MM."""
    raw = " ".join((text or "").strip().split())
    if not raw:
        return None, "Санаро нависед."

    today = cfg.now().date()
    parsed: date | None = None
    norm = raw.replace("/", ".").replace("-", ".")

    # ISO: YYYY.MM.DD
    parts = [p for p in norm.split(".") if p]
    if len(parts) == 3:
        try:
            a, b, c = (int(p) for p in parts)
            if len(parts[0]) == 4:
                parsed = date(a, b, c)
            else:
                year = c if c >= 100 else 2000 + c
                parsed = date(year, b, a)
        except ValueError:
            parsed = None
    elif len(parts) == 2:
        try:
            day, month = (int(p) for p in parts)
            parsed = date(today.year, month, day)
            if parsed < today:
                parsed = date(today.year + 1, month, day)
        except ValueError:
            parsed = None

    if parsed is None:
        return None, "Формати сана нодуруст аст. Масалан: 15.12 ё 15.12.2026"
    if parsed == today:
        return None, "Ин сана имрӯз аст. Барои имрӯз «🌿 Имрӯз намеоям»-ро пахш кунед ё санаи ояндаро нависед."
    if parsed < today:
        return None, "Ин сана аллакай гузашт. Лутфан санаи ояндаро нависед."
    if (parsed - today).days > 365:
        return None, "Сана набояд аз 1 сол дуртар бошад."
    return parsed.isoformat(), None


async def _finish_arrival_delay(bot: AsyncTeleBot, chat_id: int, user,
                                state: dict, extra_min: int) -> None:
    db.clear_state(user.id)

    check_id = state["check_id"]
    request_id = state["request_id"]
    reason = state.get("delay_reason", "Номаълум")

    if not db.set_check_delayed(check_id, reason, extra_min):
        await _safe(bot.send_message(chat_id, "ℹ️ Ин савол аллакай ҷавоб гирифтааст."))
        return

    new_at = cfg.plus_minutes(extra_min)
    db.create_arrival_check(request_id, user.id, new_at)
    new_clock = _clock(new_at)

    check = db.get_arrival_check(check_id)
    name = _esc(_short_name(check["name"] if check else _display_name(user)))

    await _safe(bot.send_message(
        GROUP_ID,
        f"⏳ <b>{name}</b> боз каме дер мекунад.\n\n"
        f"📝 <i>{_esc(reason)}</i>\n"
        f"🕰 Вақти нав: <b>{new_clock}</b> (+{_human_minutes(extra_min)})\n"
        f"<code>#{request_id}</code>",
    ))

    await _safe(bot.send_message(
        chat_id,
        f"✨ <b>Ташаккур!</b>\n\n"
        f"Ба роҳбарият хабар додам.\n"
        f"⏳ Соати <b>{new_clock}</b> бори дигар мепурсам.\nРоҳи сафед! 🚶",
    ))


# ══════════════════════════════════════════════════════════════════════════
#  Ҳалқаҳои фонӣ
# ══════════════════════════════════════════════════════════════════════════

async def send_reminders(bot: AsyncTeleBot) -> None:
    for rec in db.get_pending_reminders():
        req_id = rec["id"]
        deadline = cfg.parse_dt(rec.get("deadline_at"))
        remaining = max(0, int((deadline - cfg.now()).total_seconds() // 60)) if deadline else 0
        meta = TYPES.get(rec["type"], {"emoji": "🔔", "third": "дархост"})

        questions = {
            "late": "Ба кор расидед?",
            "at_work_waiting": "Коратонро тамом кардед?",
            "leaving_early": "Аз кор рафтед?",
        }

        if remaining > 0:
            timing = f"⏳ <b>{remaining} дақиқа</b> монд."
        else:
            timing = f"⏳ Вақт расид (<b>{_clock(rec.get('deadline_at'))}</b>)."

        text = (
            f"🔔 <b>Ёдоварӣ</b> · <code>#{req_id}</code>\n\n"
            f"{meta['emoji']} {meta.get('third', '')} — {_human_minutes(rec['minutes'])}\n"
            f"{timing}\n\n"
            f"<b>{questions.get(rec['type'], 'Ҳамааш хуб аст?')}</b>"
        )

        kb = InlineKeyboardMarkup(row_width=2)
        kb.row(InlineKeyboardButton("✅ Бале", callback_data=f"w:y:{req_id}"),
               InlineKeyboardButton("💬 Не, ҳанӯз не", callback_data=f"w:n:{req_id}"))

        sent = await _safe(bot.send_message(rec["user_id"], text, reply_markup=kb))
        # Ҳатто агар ҳамкор ботро баста бошад — бори дуюм намефиристем.
        db.mark_reminder_sent(req_id)
        if sent is not None:
            log.info("🔔 Ёдоварӣ → %s (#%d)", rec["name"], req_id)


async def notify_overdue(bot: AsyncTeleBot) -> None:
    for rec in db.get_overdue_unconfirmed():
        # «Дер мекунам» бо arrival check санҷида мешавад — ин ҷо намебояд.
        if rec["type"] == "late":
            db.update_worker_confirmation(rec["id"], "no")
            continue

        if not db.update_worker_confirmation(rec["id"], "no"):
            continue

        meta = TYPES.get(rec["type"], {"emoji": "📋", "third": "дархост"})
        await _safe(bot.send_message(
            GROUP_ID,
            f"⏰ <b>Ҷавоб надод</b>\n\n"
            f"👤 <b>{_esc(_short_name(rec['name']))}</b>\n"
            f"{meta['emoji']} {meta['third']} · <code>#{rec['id']}</code>\n"
            f"Вақташ ({_clock(rec.get('deadline_at'))}) гузашт.",
        ))
        await _safe(bot.send_message(
            rec["user_id"],
            "💬 <b>Вақт тамом шуд.</b>\n\n"
            "Лутфан ба паёми боло ҷавоб диҳед. Ташаккур!",
        ))


async def process_arrival_checks(bot: AsyncTeleBot) -> None:
    for check in db.get_pending_arrival_checks():
        check_id = check["id"]

        kb = InlineKeyboardMarkup(row_width=2)
        kb.row(InlineKeyboardButton("✅ Бале, расидам", callback_data=f"a:y:{check_id}"),
               InlineKeyboardButton("⏳ Ҳанӯз не", callback_data=f"a:n:{check_id}"))

        sent = await _safe(bot.send_message(
            check["user_id"],
            "🔔 <b>Вақт расид</b>\n\n"
            f"Мувофиқи дархости <code>#{check['request_id']}</code> шумо бояд ҳозир дар кор бошед.\n\n"
            "<b>Расидед?</b>",
            reply_markup=kb,
        ))

        if sent is None:
            # Корбар дастрас нест — такрор намекунем, вале дар гурӯҳ хабар медиҳем.
            db.mark_check_asked(check_id, 0)
            await _safe(bot.send_message(
                GROUP_ID,
                f"⚠️ Ба <b>{_esc(_short_name(check['name']))}</b> паём фиристода нашуд "
                f"(<code>#{check['request_id']}</code>) — шояд ботро бастааст.",
            ))
            continue

        db.mark_check_asked(check_id, sent.message_id)
        log.info("🔔 Arrival check #%d → %s", check_id, check["name"])


async def process_work_attendance(bot: AsyncTeleBot) -> None:
    """Мувофиқи вақти кори аз панел гузошташуда аз ҳар корманд мепурсад.

    Сабт пеш аз фиристодан сохта мешавад (UNIQUE дар база), бинобар ин restart-и
    бот ё коркарди такрорӣ саволи дуюм намефиристад. Якшанбе ва идҳо — не.
    """
    for record in db.create_due_attendance():
        # Аввал қайд мекунем, баъд мефиристем: агар бот ҳамин лаҳза афтад,
        # корманд ду бор савол намегирад (беҳтар як бор кам, то ду бор зиёд).
        if not db.mark_attendance_prompted(record["id"]):
            continue
        sent = await _safe(bot.send_message(
            record["user_id"],
            _att_prompt_text(record["name"], _clock(record["scheduled_at"])),
            reply_markup=_kb_att_prompt(record["id"]),
        ))
        if sent is None:
            log.warning("📋 Саволи давомот ба %s нарасид (шояд ботро бастааст)", record["name"])
            continue
        db.set_attendance_msg(record["id"], sent.message_id)
        log.info("📋 Саволи давомот #%d → %s", record["id"], record["name"])


async def remind_attendance(bot: AsyncTeleBot) -> None:
    """Як ёдоварӣ ба онҳое, ки ба саволи субҳ ҷавоб надоданд."""
    for record in db.get_attendance_to_remind():
        db.mark_attendance_reminded(record["id"])
        await _safe(bot.send_message(
            record["user_id"],
            _att_prompt_text(record["name"], _clock(record["scheduled_at"]), reminder=True),
            reply_markup=_kb_att_prompt(record["id"]),
        ))


async def send_daily_report(bot: AsyncTeleBot) -> None:
    """Ҳисоботи давомоти рӯз — як бор ба гурӯҳи роҳбарият."""
    day = db.daily_report_due()
    if not day:
        return
    db.set_settings({"daily_report_sent": day})
    data = db.get_attendance_day(day)
    if not data["items"]:
        return
    await _safe(bot.send_message(GROUP_ID, daily_report_text(data)))
    log.info("📋 Ҳисоботи давомоти %s ба гурӯҳ фиристода шуд", day)


async def daily_backup(bot: AsyncTeleBot) -> None:
    """Нусхаи ҳаррӯзаи база (дар оғоз ва пас аз нисфи шаб) + ихтиёрӣ ба Telegram."""
    today = cfg.today_str()
    if db.get_setting("daily_backup") == today:
        return
    db.set_settings({"daily_backup": today})
    path = db.make_backup("daily")
    if path and cfg.BACKUP_CHAT_ID:
        try:
            with open(path, "rb") as fh:
                await bot.send_document(
                    cfg.BACKUP_CHAT_ID, fh,
                    caption=f"💾 Нусхаи база · {today}", disable_notification=True)
        except Exception as exc:
            log.warning("💾 Нусха ба Telegram нарафт: %s", exc)


async def housekeeping() -> None:
    """Тоза кардани ҳолатҳои фаромӯшшуда."""
    try:
        removed = db.purge_stale_states()
        if removed:
            log.info("🧹 %d ҳолати кӯҳна тоза шуд", removed)
    except Exception as exc:
        log.warning("housekeeping: %s", exc)
