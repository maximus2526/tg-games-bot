from __future__ import annotations

from typing import TYPE_CHECKING

from aiogram.types import InlineKeyboardMarkup, ReplyKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder, ReplyKeyboardBuilder

from constants import MAX_PLAYERS, ROUND_OPTIONS

if TYPE_CHECKING:
    from services.game_manager import RoomState


def main_pm_kb(in_lobby: bool = False) -> ReplyKeyboardMarkup:
    builder = ReplyKeyboardBuilder()
    if in_lobby:
        builder.button(text="▶️ Почати гру")
    builder.button(text="📋 Відкриті кімнати")
    builder.button(text="📊 Мій статус")
    builder.button(text="🚪 Вийти з кімнати")
    builder.button(text="ℹ️ Довідка")
    builder.adjust(1 if in_lobby else 2)
    return builder.as_markup(resize_keyboard=True)


def round_send_meme_kb(
    bot_username: str | None = None,
    mode: str = "memologia",
) -> InlineKeyboardMarkup | None:
    if not bot_username:
        return None
    builder = InlineKeyboardBuilder()
    if mode == "story_chain":
        label = "✍️ Написати продовження в ПП"
    else:
        label = "📩 Надіслати мем в ПП"
    builder.button(text=label, url=f"https://t.me/{bot_username}")
    return builder.as_markup()


def room_panel_kb(room: RoomState, bot_username: str | None = None) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    if room.status == "lobby":
        builder.button(text="➕ Приєднатися", callback_data=f"join:{room.code}")
        builder.button(text="▶️ Почати гру", callback_data=f"start:{room.code}")

        mode_title = "🃏 Мемологія UA" if room.game_mode == "memologia" else "📖 Story Chain"
        next_mode = "story_chain" if room.game_mode == "memologia" else "memologia"
        builder.button(text=f"🎮 Режим: {mode_title}", callback_data=f"set_mode:{room.code}:{next_mode}")

        builder.button(text=f"🎯 Раундів: {room.total_rounds}", callback_data=f"select_rounds:{room.code}")

        if bot_username:
            builder.button(
                text="📩 Відкрити бота в ПП",
                url=f"https://t.me/{bot_username}?start=join_{room.code}",
            )
        builder.button(text="👢 Вигнати", callback_data=f"kick_menu:{room.code}")
    builder.button(text="🔁 Оновити", callback_data=f"refresh:{room.code}")
    builder.button(text="🚪 Вийти", callback_data=f"leave:{room.code}")
    builder.button(text="⏹ Завершити гру", callback_data=f"end:{room.code}")
    builder.adjust(2)
    return builder.as_markup()


def kick_menu_kb(room: RoomState) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for player_id, player in room.players.items():
        if player_id != room.creator_id:
            builder.button(
                text=f"👢 {player.name}",
                callback_data=f"kick:{room.code}:{player_id}",
            )
    builder.button(text="❌ Скасувати", callback_data=f"kick_cancel:{room.code}")
    builder.adjust(1)
    return builder.as_markup()


def rooms_list_kb(rooms: list[RoomState], bot_username: str | None = None) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for room in rooms:
        builder.button(
            text=f"🔑 {room.code} ({len(room.players)}/{MAX_PLAYERS})",
            callback_data=f"join:{room.code}",
        )
        if bot_username:
            builder.button(
                text=f"📩 У ПП ({room.code})",
                url=f"https://t.me/{bot_username}?start=join_{room.code}",
            )
    builder.adjust(2)
    return builder.as_markup()


def rounds_selection_kb(code: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for rounds in ROUND_OPTIONS:
        builder.button(
            text=f"🎯 {rounds} раундів",
            callback_data=f"set_rounds:{code}:{rounds}",
        )
    builder.adjust(2)
    return builder.as_markup()