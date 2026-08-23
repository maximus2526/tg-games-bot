from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def vote_kb(code: str, number: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(
        text=f"🗳 Голосувати за №{number}",
        callback_data=f"vote:{code}:{number}",
    )
    return builder.as_markup()