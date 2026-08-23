from aiogram import F, Router
from aiogram.types import CallbackQuery, Message

from services.game_manager import (
    GameError,
    Sticker,
    game_manager as gm,
)

router = Router(name="game")

GROUP_CHATS = ("group", "supergroup")

EMOJI_RANGES = [
    (0x1F000, 0x1FAFF),  # emoticons, pictographs, symbols
    (0x2600, 0x27BF),    # misc symbols, dingbats
    (0x2190, 0x21FF),    # arrows
    (0x2B00, 0x2BFF),    # misc arrows and math
    (0xFE00, 0xFE0F),    # variation selectors
    (0x1F1E6, 0x1F1FF),  # regional indicators (flags)
    (0x1F3FB, 0x1F3FF),  # emoji modifiers (skin tones)
    (0x200D, 0x200D),    # zero width joiner
]


def _is_only_emoji(text: str) -> bool:
    if not text or len(text) > 40:
        return False
    stripped = text.strip()
    if not stripped:
        return False
    for ch in stripped:
        cp = ord(ch)
        if not any(lo <= cp <= hi for lo, hi in EMOJI_RANGES):
            return False
    return True


def _extract_sticker(message: Message) -> Sticker | None:
    if message.sticker:
        return Sticker(file_id=message.sticker.file_id, media="sticker")
    if message.animation:
        return Sticker(file_id=message.animation.file_id, media="animation")
    if message.photo:
        return Sticker(file_id=message.photo[-1].file_id, media="photo")
    if message.video:
        return Sticker(file_id=message.video.file_id, media="video")
    if message.video_note:
        return Sticker(file_id=message.video_note.file_id, media="video_note")
    if message.document and message.document.mime_type:
        mime = message.document.mime_type
        if mime.startswith("image/") or mime in ("video/mp4", "video/quicktime"):
            return Sticker(file_id=message.document.file_id, media="document")
    if message.text:
        text = message.text.strip()
        if _is_only_emoji(text):
            return Sticker(file_id=text, media="emoji")
        return Sticker(file_id=text, media="text")
    return None


def _is_media_or_emoji(message: Message) -> bool:
    if (
        message.sticker
        or message.photo
        or message.video
        or message.video_note
        or message.document
        or message.animation
    ):
        return True
    return bool(message.text and _is_only_emoji(message.text))


async def _accept_sticker(message: Message, room, sticker: Sticker) -> None:
    try:
        rnd = gm.submit_sticker(room, message.from_user.id, sticker)
    except GameError as exc:
        await message.answer(str(exc))
        return
    await message.reply(
        f"✅ Мем прийнято ({len(rnd.stickers)}/{len(room.players)})!"
    )
    try:
        await message.delete()
    except Exception:
        pass


@router.message(F.chat.type.in_(GROUP_CHATS))
async def group_media(message: Message) -> None:
    if not _is_media_or_emoji(message):
        return
    sticker = _extract_sticker(message)
    if sticker is None:
        return
    room = gm.playing_room(message.chat.id)
    if not room:
        return
    if message.from_user.id not in room.players:
        return
    await _accept_sticker(message, room, sticker)


@router.message(F.chat.type == "private")
async def private_sticker(message: Message) -> None:
    if message.text:
        text = message.text.strip()
        if text.startswith("/") or text in (
            "📋 Відкриті кімнати",
            "📊 Мій статус",
            "🚪 Вийти з кімнати",
            "ℹ️ Довідка",
            "▶️ Почати гру",
        ):
            return

    room = gm.find_active_room_for_user(message.from_user.id)
    if not room:
        await message.answer("📭 Зараз ви не берете участі в активному раунді гри.")
        return

    if room.game_mode == "story_chain":
        if not message.text or not message.text.strip():
            await message.answer("✍️ У режимі Story Chain надішліть текст вашого продовження у ПП!")
            return
        try:
            rnd = gm.submit_story_segment(room, message.from_user.id, message.text.strip())
            await message.reply(f"✍️ Фрагмент історії прийнято ({len(rnd.stickers)}/{len(room.players)})!")
        except GameError as exc:
            await message.answer(str(exc))
        return

    sticker = _extract_sticker(message)
    if sticker is None:
        await message.answer(
            "🤖 Будь ласка, надішліть мем (фото, GIF, стікер, відео чи текст)!"
        )
        return

    await _accept_sticker(message, room, sticker)


@router.callback_query(F.data.startswith("vote:"))
async def on_vote(callback: CallbackQuery) -> None:
    parts = callback.data.split(":")
    if len(parts) != 3:
        await callback.answer("Невірні дані")
        return
    _, code, number_str = parts
    try:
        number = int(number_str)
    except ValueError:
        await callback.answer("Невірний номер стікера")
        return
    try:
        text = gm.submit_vote(code, callback.from_user.id, number)
    except GameError as exc:
        await callback.answer(str(exc), show_alert=True)
        return
    await callback.answer(text)