from aiogram import F, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.types import CallbackQuery, Message, User

from constants import TOTAL_ROUNDS
from keyboards.lobby import kick_menu_kb, main_pm_kb, room_panel_kb, rooms_list_kb, rounds_selection_kb
from services.game_manager import (
    MAX_PLAYERS,
    GameError,
    PlayerInfo,
    game_manager as gm,
)

router = Router(name="lobby")

GROUP_CHATS = ("group", "supergroup")

HELP_MEMOLOGIA = (
    "\U0001f9e0 «Мемологія UA» — анонімна гра в меми!\n\n"
    "\U0001f3ae Як грати:\n"
    "1\ufe0f\u20e3 Створіть кімнату у групі через /create і оберіть режим \U0001f0cf Мемологія.\n"
    "2\ufe0f\u20e3 Гравці приєднуються за кодом (/join КОД) або кнопкою.\n"
    "3\ufe0f\u20e3 Натисніть «Почати гру».\n"
    "4\ufe0f\u20e3 Кожен раунд бот дає ситуацію — надішліть боту в ПП свій мем (фото, GIF, стікер, емодзі).\n"
    "5\ufe0f\u20e3 Голосуйте за найкращий мем кнопками у групі.\n"
    "6\ufe0f\u20e3 Хто набере найбільше голосів — перемагає!\n\n"
    "\U0001f4ac Команди:\n"
    "/create — створити кімнату (у групі)\n"
    "/join КОД — приєднатися до кімнати\n"
    "/startgame — розпочати гру\n"
    "/rooms — список відкритих кімнат\n"
    "/leave — вийти з кімнати\n"
    "/status — статус вашої гри\n"
    "/leaderboard — таблиця лідерів\n"
    "/help — ця довідка"
)

HELP_STORY_CHAIN = (
    "\U0001f4d6 «Story Chain» — колективна абсурдна історія наосліп!\n\n"
    "\U0001f3ae Як грати:\n"
    "1\ufe0f\u20e3 Створіть кімнату у групі (/create), оберіть режим \U0001f4d6 Story Chain і запросіть друзів.\n"
    "2\ufe0f\u20e3 Бот надішле кожному в ПП початок історії (1 речення).\n"
    "3\ufe0f\u20e3 Ви бачите лише останні кілька слів від фрази іншого гравця — пишіть продовження (1\u20132 речення).\n"
    "4\ufe0f\u20e3 Ніхто не знає, що було на початку і хто автор попередньої частини!\n"
    "5\ufe0f\u20e3 Після всіх раундів бот збирає усі фрагменти в цілісні історії і публікує їх у групі.\n\n"
    "\U0001f4a1 Таємниця: кожен раунд ланцюжок перемішується між гравцями — отримуєте максимальний абсурд!\n\n"
    "\U0001f4ac Команди:\n"
    "/create — створити кімнату (у групі)\n"
    "/join КОД — приєднатися до кімнати\n"
    "/startgame — розпочати гру\n"
    "/rooms — список відкритих кімнат\n"
    "/leave — вийти з кімнати\n"
    "/status — статус вашої гри\n"
    "/help — ця довідка"
)


def _help_for_user(user_id: int) -> str:
    room = gm.find_room_by_user_id(user_id)
    if room and room.game_mode == "story_chain":
        return HELP_STORY_CHAIN
    return HELP_MEMOLOGIA



def _player_from_user(user: User) -> PlayerInfo:
    return PlayerInfo(
        user_id=user.id,
        username=user.username,
        full_name=user.full_name,
    )


def _get_pm_kb(user_id: int):
    room = gm.find_room_by_user_id(user_id)
    in_lobby = room is not None and room.status == "lobby"
    return main_pm_kb(in_lobby=in_lobby)


@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject) -> None:
    args = (command.args or "").strip()
    if args:
        code = args.replace("join_", "").strip().upper()
        if code:
            try:
                room = await gm.join_room(code, _player_from_user(message.from_user))
                await gm.update_panel(room)
                reply_markup = _get_pm_kb(message.from_user.id) if message.chat.type == "private" else None
                await message.answer(
                    f"🎉 Ви приєдналися до кімнати {room.code}!\n\n"
                    f"Натисніть «Почати гру» або виконайте /startgame, коли всі будуть готові.",
                    reply_markup=reply_markup,
                )
                return
            except GameError as exc:
                await message.answer(f"⚠️ {exc}")
                return

    if message.chat.type == "private":
        await message.answer(_help_for_user(message.from_user.id), reply_markup=_get_pm_kb(message.from_user.id))
    else:
        room = gm.playing_room(message.chat.id) or gm.find_room_of_player(message.chat.id, message.from_user.id)
        kb = room_panel_kb(room, gm.bot_username) if room else None
        await message.answer(
            "🛋 Гра «Мемологія UA»!\n\n"
            "/create — створити кімнату у групі\n"
            "/join КОД — приєднатися за кодом\n"
            "/startgame — розпочати гру\n"
            "/rooms — відкриті кімнати\n"
            "/help — довідка",
            reply_markup=kb,
        )


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    reply_markup = _get_pm_kb(message.from_user.id) if message.chat.type == "private" else None
    await message.answer(_help_for_user(message.from_user.id), reply_markup=reply_markup)


@router.message(Command("startgame", "play"))
@router.message(F.text == "▶️ Почати гру")
async def cmd_start_game(message: Message) -> None:
    room = gm.find_room_of_player(message.chat.id, message.from_user.id)
    if not room:
        reply_markup = _get_pm_kb(message.from_user.id) if message.chat.type == "private" else None
        await message.answer("Ви не в жодній кімнаті.", reply_markup=reply_markup)
        return
    try:
        await gm.start_game(room.code, message.from_user.id)
        if message.chat.type == "private":
            await message.answer("🚀 Гру розпочато!", reply_markup=_get_pm_kb(message.from_user.id))
    except GameError as exc:
        reply_markup = _get_pm_kb(message.from_user.id) if message.chat.type == "private" else None
        await message.answer(f"⚠️ {exc}", reply_markup=reply_markup)


@router.message(F.text == "📋 Відкриті кімнати")
async def btn_rooms(message: Message) -> None:
    await cmd_rooms(message)


@router.message(F.text == "📊 Мій статус")
async def btn_status(message: Message) -> None:
    await cmd_status(message)


@router.message(F.text == "🚪 Вийти з кімнати")
async def btn_leave(message: Message) -> None:
    await cmd_leave(message)


@router.message(F.text == "ℹ️ Довідка")
async def btn_help(message: Message) -> None:
    await cmd_help(message)


@router.message(Command("create"))
async def cmd_create(message: Message) -> None:
    if message.chat.type not in GROUP_CHATS:
        await message.answer(
            "ℹ️ Кімнати створюються у групі, де буде проходити гра.\n"
            "Додайте бота у вашу групу та виконайте /create там!\n"
            "Після цього приєднуватися можна як у групі, так і прямо тут у ПП за кодом (/join КОД).",
            reply_markup=_get_pm_kb(message.from_user.id),
        )
        return
    try:
        room = await gm.create_room(message.chat.id, _player_from_user(message.from_user))
    except GameError as exc:
        await message.answer(f"⚠️ {exc}")
        return
    await gm.update_panel(room)
    kb = room_panel_kb(room, gm.bot_username)
    await message.answer(
        f"🎉 Кімнату створено! Код: {room.code}\n"
        f"Приєднуйтеся кнопкою нижче або командою /join {room.code}!\n"
        f"Коли всі зберуться — тисніть «▶️ Почати гру» або /startgame.",
        reply_markup=kb,
    )


@router.message(Command("join"))
async def cmd_join(
    message: Message, command: CommandObject
) -> None:
    code = (command.args or "").strip().upper()
    if not code:
        await message.answer("Використання: /join КОД (наприклад, /join ABCD)")
        return
    try:
        room = await gm.join_room(code, _player_from_user(message.from_user))
    except GameError as exc:
        reply_markup = _get_pm_kb(message.from_user.id) if message.chat.type == "private" else None
        await message.answer(f"⚠️ {exc}", reply_markup=reply_markup)
        return
    await gm.update_panel(room)
    reply_markup = _get_pm_kb(message.from_user.id) if message.chat.type == "private" else None
    await message.answer(
        f"🎉 Ви приєдналися до кімнати {room.code}!\n"
        f"Тисніть «▶️ Почати гру» або /startgame, коли всі будуть у зборі.",
        reply_markup=reply_markup,
    )


@router.message(Command("rooms"))
async def cmd_rooms(message: Message) -> None:
    chat_id = message.chat.id if message.chat.type in GROUP_CHATS else None
    rooms = gm.open_rooms(chat_id)
    if not rooms:
        reply_markup = _get_pm_kb(message.from_user.id) if message.chat.type == "private" else None
        await message.answer(
            "Відкритих кімнат немає. Створіть кімнату у групі через /create.",
            reply_markup=reply_markup,
        )
        return
    lines = []
    for room in rooms:
        creator = room.players.get(room.creator_id)
        creator_name = creator.name if creator else "?"
        lines.append(
            f"🔑 {room.code} — {len(room.players)}/{MAX_PLAYERS} (👑 {creator_name})"
        )
    await message.answer(
        "📋 Відкриті кімнати:\n" + "\n".join(lines),
        reply_markup=rooms_list_kb(rooms, gm.bot_username),
    )


@router.message(Command("leave"))
async def cmd_leave(message: Message) -> None:
    room = gm.find_room_of_player(message.chat.id, message.from_user.id)
    if not room:
        reply_markup = _get_pm_kb(message.from_user.id) if message.chat.type == "private" else None
        await message.answer("Ви не в жодній кімнаті.", reply_markup=reply_markup)
        return
    try:
        disbanded = await gm.leave_room(room.code, message.from_user.id)
    except GameError as exc:
        reply_markup = _get_pm_kb(message.from_user.id) if message.chat.type == "private" else None
        await message.answer(f"⚠️ {exc}", reply_markup=reply_markup)
        return
    reply_markup = _get_pm_kb(message.from_user.id) if message.chat.type == "private" else None
    if disbanded:
        await message.answer("🏚 Усі вийшли — кімнату розпущено.", reply_markup=reply_markup)
    else:
        await gm.update_panel(room)
        await message.answer("🚪 Ви вийшли з кімнати.", reply_markup=reply_markup)


@router.message(Command("status"))
async def cmd_status(message: Message) -> None:
    room = gm.find_room_of_player(message.chat.id, message.from_user.id)
    if not room:
        reply_markup = _get_pm_kb(message.from_user.id) if message.chat.type == "private" else None
        await message.answer("Ви не в жодній кімнаті.", reply_markup=reply_markup)
        return
    kb = room_panel_kb(room, gm.bot_username)
    await message.answer(gm.status_text(room), reply_markup=kb)


@router.message(Command("leaderboard"))
async def cmd_leaderboard(message: Message) -> None:
    room = gm.find_room_of_player(message.chat.id, message.from_user.id)
    if not room:
        await message.answer("Ви не в жодній кімнаті.")
        return
    await message.answer(gm.leaderboard_text(room))


# ============================== Callback'и ==============================


@router.callback_query(F.data.startswith("set_mode:"))
async def cb_set_mode(callback: CallbackQuery) -> None:
    parts = callback.data.split(":")
    if len(parts) != 3:
        await callback.answer("Невірні дані")
        return
    _, code, mode = parts
    try:
        room = await gm.set_game_mode(code, mode)
        mode_name = "🃏 Мемологія UA" if mode == "memologia" else "📖 Story Chain"
        await callback.answer(f"✅ Режим змінено на: {mode_name} 🎮")
    except GameError as exc:
        await callback.answer(str(exc), show_alert=True)


@router.callback_query(F.data.startswith("select_rounds:"))
async def cb_select_rounds(callback: CallbackQuery) -> None:
    code = callback.data.split(":", 1)[1]
    room = gm.get_room_by_code(code)
    if not room:
        await callback.answer("Кімнату не знайдено", show_alert=True)
        return
    if callback.message:
        await callback.message.answer(
            "🎯 Оберіть кількість раундів:",
            reply_markup=rounds_selection_kb(code),
        )
        await callback.answer()


@router.callback_query(F.data.startswith("set_rounds:"))
async def cb_set_rounds(callback: CallbackQuery) -> None:
    parts = callback.data.split(":")
    if len(parts) != 3:
        await callback.answer("Невірні дані")
        return
    _, code, rounds_str = parts
    try:
        rounds = int(rounds_str)
        room = await gm.set_total_rounds(code, rounds)
        await callback.answer(f"Раунди змінено на: {rounds} раундів 🎯")
    except (ValueError, GameError) as exc:
        await callback.answer(str(exc), show_alert=True)


@router.callback_query(F.data.startswith("refresh:"))
async def cb_refresh(callback: CallbackQuery) -> None:
    code = callback.data.split(":", 1)[1]
    room = gm.get_room_by_code(code)
    if room:
        await gm.update_panel(room)
        await callback.answer("Оновлено ✅")
    else:
        await callback.answer("Кімнату не знайдено", show_alert=True)


@router.callback_query(F.data.startswith("join:"))
async def cb_join(callback: CallbackQuery) -> None:
    code = callback.data.split(":", 1)[1]
    try:
        room = await gm.join_room(code, _player_from_user(callback.from_user))
    except GameError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await gm.update_panel(room)
    await callback.answer(f"Ви в кімнаті {room.code}! ✅")
    if callback.message and callback.message.chat.type == "private":
        await callback.message.answer(
            f"🎉 Ви успішно приєдналися до кімнати {room.code}!\n"
            f"Під час раунду надсилайте сюди ваші меми."
        )


@router.callback_query(F.data.startswith("start:"))
async def cb_start(callback: CallbackQuery) -> None:
    code = callback.data.split(":", 1)[1]
    try:
        room = await gm.start_game(code, callback.from_user.id)
    except GameError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer(f"Гра почалась! Раунд 1/{TOTAL_ROUNDS}")


@router.callback_query(F.data.startswith("kick_menu:"))
async def cb_kick_menu(callback: CallbackQuery) -> None:
    code = callback.data.split(":", 1)[1]
    room = gm.get_room_by_code(code)
    if not room:
        await callback.answer("Кімнату не знайдено", show_alert=True)
        return
    if room.creator_id != callback.from_user.id:
        await callback.answer("Вигнати гравця може лише творець кімнати", show_alert=True)
        return
    if room.status != "lobby":
        await callback.answer("Виганяти гравців можна лише в лобі", show_alert=True)
        return
    await callback.message.answer(
        "Оберіть гравця, якого потрібно вигнати:", reply_markup=kick_menu_kb(room)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("kick:"))
async def cb_kick(callback: CallbackQuery) -> None:
    parts = callback.data.split(":")
    if len(parts) != 3:
        await callback.answer("Невірні дані")
        return
    _, code, target_id = parts
    try:
        await gm.kick_player(code, callback.from_user.id, int(target_id))
    except GameError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    room = gm.get_room_by_code(code)
    if room:
        await gm.update_panel(room)
    await callback.answer("Гравця вигнано 👢")
    try:
        await callback.message.delete()
    except Exception:
        pass


@router.callback_query(F.data.startswith("kick_cancel:"))
async def cb_kick_cancel(callback: CallbackQuery) -> None:
    await callback.answer("Скасовано")
    try:
        await callback.message.delete()
    except Exception:
        pass


@router.callback_query(F.data.startswith("end:"))
async def cb_end(callback: CallbackQuery) -> None:
    code = callback.data.split(":", 1)[1]
    try:
        await gm.end_room(code, callback.from_user.id)
    except GameError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer("Кімнату завершено ✅")


@router.callback_query(F.data.startswith("leave:"))
async def cb_leave(callback: CallbackQuery) -> None:
    code = callback.data.split(":", 1)[1]
    try:
        disbanded = await gm.leave_room(code, callback.from_user.id)
    except GameError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    if disbanded:
        await callback.answer("Кімната розпущена 🏚")
    else:
        room = gm.get_room_by_code(code)
        if room:
            await gm.update_panel(room)
        await callback.answer("Ви вийшли з кімнати 🚪")