import asyncio
import logging
import pathlib

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from config import BOT_TOKEN
from database.seed import seed_situations
from database.session import init_db
from handlers import game, lobby
from services.game_manager import game_manager

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


from aiogram.types import BotCommand, BotCommandScopeDefault

async def set_bot_commands(bot: Bot) -> None:
    commands = [
        BotCommand(command="create", description="Створити кімнату у групі"),
        BotCommand(command="startgame", description="Розпочати гру"),
        BotCommand(command="join", description="Приєднатися за кодом"),
        BotCommand(command="rooms", description="Відкриті кімнати"),
        BotCommand(command="status", description="Статус вашої гри"),
        BotCommand(command="leaderboard", description="Турнірна таблиця"),
        BotCommand(command="leave", description="Вийти з кімнати"),
        BotCommand(command="help", description="Довідка та правила"),
    ]
    try:
        await bot.set_my_commands(commands, scope=BotCommandScopeDefault())
    except Exception as exc:
        logger.warning("Не вдалося встановити меню команд: %s", exc)


async def main() -> None:
    pathlib.Path("data").mkdir(exist_ok=True)

    await init_db()
    await seed_situations()

    bot = Bot(token=BOT_TOKEN)
    bot_info = await bot.get_me()
    storage = MemoryStorage()
    dp = Dispatcher(storage=storage)

    game_manager.setup(bot, storage, bot_info.username)
    dp.workflow_data["game_manager"] = game_manager

    dp.include_router(lobby.router)
    dp.include_router(game.router)

    await game_manager.restore()
    await set_bot_commands(bot)

    logger.info("Бот «Мемологія UA» запущено")
    try:
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())