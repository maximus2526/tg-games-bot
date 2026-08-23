import asyncio
import logging
import random
import string
import time
from dataclasses import dataclass, field
from typing import Optional

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.storage.base import StorageKey
from sqlalchemy import func, select

from constants import (
    COLLECT_SECONDS,
    MAX_PLAYERS,
    MAX_ROOMS_PER_CHAT,
    MIN_PLAYERS,
    TOTAL_ROUNDS,
    VOTE_SECONDS,
)
from database.models import Player, Room, Situation
from database.session import SessionLocal
from keyboards.game import vote_kb
from keyboards.lobby import room_panel_kb, round_send_meme_kb
from states.game import GameStates

logger = logging.getLogger(__name__)

BOT_PLAYER_ID = 0
BOT_EMOJIS = [
    "😂", "🤣", "😭", "💀", "🤡", "🥶", "😎", "🤯", "😱", "🙃",
    "🫠", "😅", "🥴", "🤪", "😈", "👀", "🍆", "🐷", "🤖", "🔥",
    "💩", "😴", "🫡", "🗿", "🥲", "🤫", "🧐", "👻", "🐴", "🦄",
]


def random_bot_emoji() -> str:
    return "".join(random.choices(BOT_EMOJIS, k=3))


class GameError(Exception):
    pass


@dataclass
class PlayerInfo:
    user_id: int
    username: Optional[str] = None
    full_name: Optional[str] = None
    is_creator: bool = False
    is_bot: bool = False
    score: int = 0

    @property
    def name(self) -> str:
        if self.username:
            return f"@{self.username}"
        return self.full_name or f"Гравець {self.user_id}"


@dataclass
class Sticker:
    file_id: str
    media: str = "photo"


@dataclass
class Round:
    number: int
    situation: str
    stickers: dict[int, Sticker] = field(default_factory=dict)
    numbers: dict[int, int] = field(default_factory=dict)
    votes: dict[int, int] = field(default_factory=dict)
    names: dict[int, str] = field(default_factory=dict)
    collection_task: Optional[asyncio.Task] = None
    voting_task: Optional[asyncio.Task] = None
    collection_done: bool = False
    voting_done: bool = False
    round_msg_id: Optional[int] = None


@dataclass
class StorySegment:
    author_id: int
    author_name: str
    full_text: str
    tail_text: str


@dataclass
class StoryChain:
    chain_id: int
    initial_starter: str
    segments: list[StorySegment] = field(default_factory=list)


STORY_STARTERS = [
    "О 3-й ночі в гуртожитку пролунав дивний звук і всі вибігли на коридор...",
    "На засіданні вимкнули світло і хтось голосно вигукнув...",
    "Вчені випадково винайшли пристрій для читання думок котів...",
    "Під час іспиту викладач раптово дістав із портфеля...",
    "У звичайному супермаркеті на касі стався несподіваний інцидент...",
    "Коли кухар спробував секретний інгредієнт для борщу...",
    "Водій маршрутки випадково повернув не туди і потрапив у...",
    "На першому побаченні все йшло чудово, поки не виявилося, що...",
    "У ліфті застрягли троє незнайомців і один з них раптом...",
    "Команда рятувальників приїхала на виклик, але побачила лише...",
    "Сусід зверху о 4-й ранку почав ремонтувати щось дуже гучне...",
    "У кав'ярні бариста випадково переплутав замовлення і подав...",
    "Коли дитина знайшла старий ключ на горищі, вона відчинила...",
    "Таксист отримав замовлення на адресу, якої не існує...",
    "На ранок після корпоративу всі працівники прокинулись у...",
    "Ветеринар оглянув кота і з подивом виявив, що той...",
    "Продавець на ринку запропонував товар, якого ніхто ніколи...",
    "У поїзді Львів—Київ пасажир раптом виявив, що його валіза...",
    "Коли поліцейський зупинив порушника, з багажника почулося...",
    "На дні народження бабуся випадково розлила вино на...",
    "У басейні під час занять щось велике і мокре торкнулося ноги...",
    "Школяр приніс на урок хімії «свій експеримент» і...",
    "У музеї охоронець помітив, що одна картина почала...",
    "Кур'єр доставляв піцу, але адресат відчинив двері і сказав...",
    "На зупинці автобуса незнайомець запропонував безкоштовний квиток до...",
    "Коли група туристів заблукала в лісі, вони знайшли хатинку, де...",
    "У спортзалі хтось залишив рюкзак, з якого чулося...",
    "Бібліотекар знайшов у книзі 1957 року лист, який...",
    "На весіллі DJ випадково натиснув не ту кнопку і...",
    "У літаку після турбулентності пасажири побачили за вікном...",
    "Собака сусіда вночі гавкав так, що весь будинок прокинувся і...",
    "У продуктовому магазині касир оголосив знижку, яка викликала...",
    "Коли студент здав дипломну, рецензент сказав: «Це найкраще, що...»",
    "На даху багатоповерхівки компанія друзів розпала багаття і...",
    "У дитячому садку вихователька знайшла в кишені хлопчика...",
    "На пероні з'явився чоловік у костюмі динозавра і...",
    "Коли ліфт зупинився між поверхами, пасажири почули згори...",
    "У коворкінгі хтось приніс кота, який одразу сів на...",
    "На рибалці чоловік витягнув з озера щось, що виглядало як...",
    "У барбершопі клієнт попросив стрижку «як у космонавта» і...",
    "У громадній туалеті сталося щось настільки дивне, що охорона з'явилася протягом секунди...",
    "Коли мама відчинила двері в ванну, вона побачила...",
    "У ресторані офіціант вибачився й сказав: «Вибачте, це не те, що ви замовляли...»",
    "На роботі почало пахнути щось дивне, всі почали нюхати повітря й...",
    "У метро якийсь дяденька робив щось настільки дивне, що інші пасажири почали знімати на відео...",
    "На концерті репера раптом вимкнули мікрофон тому що…",
    "У торговельному центрі касирка раптово почервоніла й щось пробурмотіла…",
    "Коли хтось скинув лайк під постом про туалет, почалось щось…",
    "У ліфті зупинилось електрики, всі панікували, а потім раптом почулося щось…",
    "На прямому ефірі телешоу вихідник помилився й сказав…",
    "Коли гості прийшли на день народження, господар відчинив гараж і там…",
    "На пляжі було багато людей, але шум почався коли…",
    "На конференції спікер почав розповідати про… не те що треба…",
    "Коли пожежник прибув на виклик, він не очікував побачити…",
    "У парку старий діденька кидав хліб голубам, але раптом птахи…",
    "На вулиці велосипедист так голосно кричав, що всі оглянулися, а тоді…",
    "У ресторані крета впав у суп і…",
    "Під час презентації керівник спав на столі й раптом…",
    "На заточці в офісі почула секретарка щось таке, що…",
    "Когда учитель открыл класс утром, запахло…",
    "На вечірці у компанії друзів хтось вирішив розповідати анекдоти, але…",
    "У кіно кинохідник розмовляв так голосно, що…",
    "На вокзалі було багато людей, коли раптом…",
    "У школі мудрого вчителя запитали про…",
    "На день медика лікарі святкували й…",
    "На змаганні спортсменів тренер кричав…",
    "У гараж завезли нову машину й…",
    "На турбазі туристи готували ужин, коли…",
]


def _extract_tail_words(text: str, max_words: int = 5) -> str:
    text = text.strip()
    words = text.split()
    if len(words) <= max_words:
        return text
    return " ".join(words[-max_words:])


@dataclass
class RoomState:
    chat_id: int
    code: str
    creator_id: int
    players: dict[int, PlayerInfo] = field(default_factory=dict)
    status: str = "lobby"
    game_mode: str = "memologia"  # "memologia" or "story_chain"
    round_number: int = 0
    current: Optional[Round] = None
    story_chains: list[StoryChain] = field(default_factory=list)
    panel_msg_id: Optional[int] = None
    last_activity: float = field(default_factory=time.time)
    total_rounds: int = TOTAL_ROUNDS


def room_panel_text(room: RoomState) -> str:
    mode_name = "🃏 Мемологія UA" if room.game_mode == "memologia" else "📖 Story Chain"
    if room.status == "playing":
        status = f"🎮 Гра йде ({mode_name}) — раунд {room.round_number}/{room.total_rounds}"
    else:
        status = f"🟢 Лобі — очікуємо гравців ({mode_name})"
    lines = [
        "🛋 Кімната «Мемологія UA»",
        f"🔑 Код: {room.code}",
        f"🎮 Режим: {mode_name}",
        f"🎯 Раундів: {room.total_rounds}",
        "",
        f"👥 Гравці ({len(room.players)}/{MAX_PLAYERS}):",
    ]
    for i, player in enumerate(room.players.values(), start=1):
        crown = " 👑" if player.is_creator else ""
        lines.append(f"{i}. {player.name}{crown} — {player.score} бал.")
    lines.append("")
    lines.append(f"📌 {status}")
    return "\n".join(lines)


def _story_connector(index: int) -> str:
    connectors = ["", "… ", "І тоді: ", "А потім: ", "Та й: ", "Раптом: ", "В результаті: ", "Наступного ранку: ", "Через тиждень: ", "І щасливо: "]
    return connectors[index % len(connectors)]


class GameManager:
    def __init__(self) -> None:
        self.bot: Optional[Bot] = None
        self.storage = None
        self.bot_username: Optional[str] = None
        self.rooms_by_chat: dict[int, list[RoomState]] = {}
        self.by_code: dict[str, RoomState] = {}

    def setup(self, bot: Bot, storage, bot_username: Optional[str] = None) -> None:
        self.bot = bot
        self.storage = storage
        self.bot_username = bot_username

    # ============================== Лобі ==============================

    async def create_room(self, chat_id: int, user: PlayerInfo) -> RoomState:
        chat_rooms = self.rooms_by_chat.get(chat_id, [])
        if any(room.status == "playing" for room in chat_rooms):
            raise GameError("У цьому чаті вже йде гра.")
        if len(chat_rooms) >= MAX_ROOMS_PER_CHAT:
            raise GameError(f"Забагато кімнат у чаті (макс. {MAX_ROOMS_PER_CHAT}).")
        existing_room = self.find_room_by_user_id(user.user_id)
        if existing_room:
            raise GameError(f"Ви вже перебуваєте у кімнаті {existing_room.code}. Спочатку вийдіть з неї через /leave.")
        user.is_creator = True
        room = RoomState(chat_id=chat_id, code=self._new_code(), creator_id=user.user_id)
        room.players[user.user_id] = user
        self.rooms_by_chat.setdefault(chat_id, []).append(room)
        self.by_code[room.code] = room
        await self._persist_room(room)
        return room

    async def join_room(self, code: str, user: PlayerInfo) -> RoomState:
        room = self.by_code.get(code.upper())
        if not room:
            raise GameError("Кімнату з таким кодом не знайдено.")
        if room.status != "lobby":
            raise GameError("Гра в цій кімнаті вже розпочалася.")
        if len(room.players) >= MAX_PLAYERS:
            raise GameError(f"Кімната заповнена (макс. {MAX_PLAYERS} гравців).")
        if user.user_id in room.players:
            raise GameError("Ви вже у цій кімнаті.")
        existing_room = self.find_room_by_user_id(user.user_id)
        if existing_room:
            raise GameError(f"Ви вже перебуваєте в іншій кімнаті ({existing_room.code}). Вийдіть з неї через /leave.")
        room.players[user.user_id] = user
        await self._persist_room(room)
        return room

    async def kick_player(self, code: str, creator_id: int, target_id: int) -> None:
        room = self.by_code.get(code)
        if not room:
            raise GameError("Кімнату не знайдено.")
        if room.creator_id != creator_id:
            raise GameError("Вигнати гравця може лише творець кімнати.")
        if room.status != "lobby":
            raise GameError("Виганяти гравців можна лише в лобі.")
        if target_id == creator_id:
            raise GameError("Не можна вигнати себе.")
        if target_id not in room.players:
            raise GameError("Цього гравця немає в кімнаті.")
        del room.players[target_id]
        await self._persist_room(room)

    async def leave_room(self, code: str, user_id: int) -> bool:
        room = self.by_code.get(code)
        if not room:
            raise GameError("Кімнату не знайдено.")
        if user_id not in room.players:
            raise GameError("Ви не в цій кімнаті.")
        was_creator = room.creator_id == user_id
        del room.players[user_id]

        if room.status == "playing":
            humans = [p for p in room.players.values() if not p.is_bot]
            if not humans:
                await self._disband(room)
                return True
            if was_creator:
                room.creator_id = humans[0].user_id
                humans[0].is_creator = True
                await self.bot.send_message(
                    room.chat_id, f"👑 Новий творець кімнати: {humans[0].name}"
                )
            await self._persist_room(room)
            rnd = room.current
            if rnd and not rnd.voting_done:
                if rnd.numbers:
                    self._try_end_voting(room)
                else:
                    self._try_end_collection(room)
            return False

        if not room.players:
            await self._disband(room)
            return True
        if was_creator:
            next_player = next(iter(room.players.values()))
            next_player.is_creator = True
            room.creator_id = next_player.user_id
            await self.bot.send_message(
                room.chat_id, f"👑 Новий творець кімнати: {next_player.name}"
            )
        await self._persist_room(room)
        return False

    async def end_room(self, code: str, user_id: int) -> None:
        room = self.by_code.get(code)
        if not room:
            raise GameError("Кімнату не знайдено.")
        if user_id not in room.players:
            raise GameError("Завершити кімнату може лише гравець цієї кімнати.")
        await self._disband(room)

    def open_rooms(self, chat_id: Optional[int] = None) -> list[RoomState]:
        if chat_id is not None and chat_id in self.rooms_by_chat:
            rooms = [
                room
                for room in self.rooms_by_chat.get(chat_id, [])
                if room.status == "lobby" and len(room.players) < MAX_PLAYERS
            ]
            if rooms:
                return rooms
        return [
            room
            for room in self.by_code.values()
            if room.status == "lobby" and len(room.players) < MAX_PLAYERS
        ]

    def get_room_by_code(self, code: str) -> Optional[RoomState]:
        return self.by_code.get(code)

    def playing_room(self, chat_id: int) -> Optional[RoomState]:
        for room in self.rooms_by_chat.get(chat_id, []):
            if room.status == "playing":
                return room
        return None

    def find_room_by_user_id(self, user_id: int) -> Optional[RoomState]:
        for room in self.by_code.values():
            if user_id in room.players:
                return room
        return None

    def find_room_of_player(self, chat_id: int, user_id: int) -> Optional[RoomState]:
        for room in self.rooms_by_chat.get(chat_id, []):
            if user_id in room.players:
                return room
        return self.find_room_by_user_id(user_id)

    def find_active_room_for_user(self, user_id: int) -> Optional[RoomState]:
        candidates = [
            room
            for room in self.by_code.values()
            if room.status == "playing"
            and user_id in room.players
            and room.current is not None
            and not room.current.collection_done
        ]
        return max(candidates, key=lambda r: r.last_activity) if candidates else None

    async def set_game_mode(self, code: str, mode: str) -> RoomState:
        room = self.by_code.get(code)
        if not room:
            raise GameError("Кімнату не знайдено.")
        if room.status != "lobby":
            raise GameError("Змінювати режим можна лише в лобі.")
        room.game_mode = mode
        await self._persist_room(room)
        await self.update_panel(room)
        return room

    async def set_total_rounds(self, code: str, total_rounds: int) -> RoomState:
        room = self.by_code.get(code)
        if not room:
            raise GameError("Кімнату не знайдено.")
        if room.status != "lobby":
            raise GameError("Змінювати кількість раундів можна лише в лобі.")
        room.total_rounds = total_rounds
        await self._persist_room(room)
        await self.update_panel(room)
        return room

    # ============================== Гра ==============================

    async def start_game(self, code: str, user_id: int) -> RoomState:
        room = self.by_code.get(code)
        if not room:
            raise GameError("Кімнату не знайдено.")
        if user_id not in room.players:
            raise GameError("Розпочати гру може лише гравець цієї кімнати.")
        if room.status == "playing":
            raise GameError("Гра вже йде.")
        if not room.players:
            raise GameError("Кімната порожня.")
        if len(room.players) < MIN_PLAYERS and len(room.players) > 1:
            raise GameError(f"Потрібно мінімум {MIN_PLAYERS} гравців для гри (зараз {len(room.players)}).")
        chat_rooms = self.rooms_by_chat.get(room.chat_id, [])
        if any(r.status == "playing" and r is not room for r in chat_rooms):
            raise GameError("У цьому чаті вже йде інша гра.")
        solo = len(room.players) == 1
        if solo:
            room.players[BOT_PLAYER_ID] = PlayerInfo(
                user_id=BOT_PLAYER_ID,
                username=None,
                full_name="🤖 Бот Мемолог",
                is_bot=True,
            )
        room.status = "playing"
        room.round_number = 0
        for player in room.players.values():
            player.score = 0
        await self._persist_room(room)
        await self.update_panel(room)
        logger.info(
            "[room %s] старт гри (%s), гравців: %d, соло: %s",
            room.code, room.game_mode, len(room.players), solo,
        )

        if room.game_mode == "story_chain":
            room.story_chains = []
            starters = random.sample(STORY_STARTERS, k=min(len(room.players), len(STORY_STARTERS)))
            for idx, p in enumerate(room.players.values()):
                starter_text = starters[idx % len(starters)]
                room.story_chains.append(StoryChain(chain_id=idx + 1, initial_starter=starter_text))

            if solo:
                await self.bot.send_message(
                    room.chat_id,
                    "🤖 Тестовий режим (Story Chain): ви граєте самі проти Бота Мемолога.\n"
                    "📩 Надішліть ваші продовження історії у ПП боту.",
                )
            await self._start_story_chain_round(room)
        else:
            if solo:
                await self.bot.send_message(
                    room.chat_id,
                    "🤖 Тестовий режим: ви граєте самі проти Бота Мемолога "
                    "(надсилає рандомні емоджі-меми та голосує).\n"
                    "📩 Свій мем надсилайте боту в особисті повідомлення.",
                )
            await self._start_round(room)
        return room

    def _spawn(self, coro) -> asyncio.Task:
        task = asyncio.create_task(coro)
        task.add_done_callback(self._log_task_error)
        return task

    def _log_task_error(self, task: asyncio.Task) -> None:
        try:
            task.result()
        except asyncio.CancelledError:
            pass
        except Exception as exc:
            logger.error("Фонова задача впала: %s", exc, exc_info=True)

    def submit_sticker(self, room: RoomState, user_id: int, sticker: Sticker) -> Round:
        if user_id not in room.players:
            raise GameError("Ви не гравець цієї кімнати.")
        rnd = room.current
        if not rnd or rnd.collection_done or rnd.voting_done:
            raise GameError("⏰ Час збору стікерів минув.")
        if user_id in rnd.stickers:
            raise GameError("Ви вже надіслали стікер у цьому раунді.")
        rnd.stickers[user_id] = sticker
        rnd.names[user_id] = room.players[user_id].name
        logger.info(
            "[room %s r%d] стікер від %s (%d), зібрано %d/%d",
            room.code, rnd.number, room.players[user_id].name, user_id,
            len(rnd.stickers), len(room.players),
        )
        self._spawn(self._update_round_progress(room))
        self._try_end_collection(room)
        return rnd

    def submit_vote(self, code: str, user_id: int, number: int) -> str:
        room = self.by_code.get(code)
        if not room or room.status != "playing":
            raise GameError("Голосування недоступне.")
        rnd = room.current
        if not rnd or not rnd.numbers:
            raise GameError("Голосування ще не почалося.")
        if rnd.voting_done:
            raise GameError("⏰ Голосування завершено.")
        if user_id not in room.players:
            raise GameError("Ви не гравець цієї кімнати.")
        author = next(
            (pid for pid, num in rnd.numbers.items() if num == number), None
        )
        if author is None:
            raise GameError("Стікера з таким номером немає.")
        if author == user_id:
            raise GameError("Не можна голосувати за власний стікер!")
        if user_id in rnd.votes:
            raise GameError("Ви вже проголосували.")
        rnd.votes[user_id] = number
        logger.info(
            "[room %s r%d] голос від %d за №%d, проголосувало %d/%d",
            room.code, rnd.number, user_id, number, len(rnd.votes), len(room.players),
        )
        self._try_end_voting(room)
        return f"✅ Голос за стікер №{number} враховано!"

    # ============================== Цикл раундів ==============================

    def _format_round_progress_text(self, room: RoomState, rnd: Round) -> str:
        submitted = list(rnd.stickers.keys())
        total = len(room.players)

        if room.game_mode == "story_chain":
            # In Story Chain we keep the group message minimal — no spoilers!
            submitted_count = len(submitted)
            waiting_lines = []
            for pid, player in list(room.players.items()):
                if pid not in submitted:
                    waiting_lines.append(f"⏳ {player.name}")

            lines = [
                f"📖 STORY CHAIN — РАУНД {rnd.number}/{room.total_rounds}",
                "",
                f"✍️ Гравці пишуть своє продовження...",
                "",
                f"📝 Написали: {submitted_count}/{total}",
            ]
            if waiting_lines:
                lines.append("")
                lines.append("Очікуємо:\n" + "\n".join(waiting_lines))
            lines.append("")
            lines.append("✍️ Напишіть ваше продовження боту в особисті повідомлення!")
            return "\n".join(lines)

        # ── Мемологія UA ──
        submitted_lines = []
        waiting_lines = []
        for pid, player in list(room.players.items()):
            if pid in submitted:
                submitted_lines.append(f"✅ {player.name}")
            else:
                waiting_lines.append(f"⏳ {player.name}")

        lines = [
            f"🃏 РАУНД {rnd.number}/{room.total_rounds}",
            "",
            f"📌 Ситуація:\n{rnd.situation}",
            "",
            f"⏱ У вас {COLLECT_SECONDS} секунд!",
            f"📥 Меми надіслано: {len(submitted)}/{total}",
        ]
        if submitted_lines:
            lines.append("")
            lines.append("Надіслали:\n" + "\n".join(submitted_lines))
        if waiting_lines:
            lines.append("")
            lines.append("Очікуємо:\n" + "\n".join(waiting_lines))

        lines.append("")
        lines.append("📩 Надішліть мем боту в особисті повідомлення!")
        return "\n".join(lines)

    async def _update_round_progress(self, room: RoomState) -> None:
        rnd = room.current
        if not rnd or not rnd.round_msg_id or rnd.collection_done:
            return
        text = self._format_round_progress_text(room, rnd)
        keyboard = round_send_meme_kb(self.bot_username, mode=room.game_mode)
        try:
            await self.bot.edit_message_text(
                text=text,
                chat_id=room.chat_id,
                message_id=rnd.round_msg_id,
                reply_markup=keyboard,
            )
        except TelegramBadRequest:
            pass

    async def _start_round(self, room: RoomState) -> None:
        room.round_number += 1
        room.last_activity = time.time()
        situation = await self._random_situation()
        rnd = Round(number=room.round_number, situation=situation)
        room.current = rnd

        round_text = self._format_round_progress_text(room, rnd)
        keyboard = round_send_meme_kb(self.bot_username, mode=room.game_mode)
        msg = await self.bot.send_message(
            room.chat_id,
            round_text,
            reply_markup=keyboard,
        )
        rnd.round_msg_id = msg.message_id

        for pid, player in list(room.players.items()):
            if not player.is_bot:
                try:
                    await self.bot.send_message(
                        pid,
                        f"🃏 РАУНД {rnd.number}/{room.total_rounds}\n\n"
                        f"📌 Ситуація:\n{rnd.situation}\n\n"
                        f"⏱ У вас {COLLECT_SECONDS} секунд!\n"
                        f"📩 Надішліть свій мем (фото, GIF, стікер чи емоджі) прямо сюди у відповідь!",
                    )
                except Exception as exc:
                    logger.warning("Не вдалося надіслати сповіщення у ПП гравцю %s: %s", pid, exc)

        await self._set_states(room, GameStates.waiting_sticker)
        rnd.collection_task = self._spawn(self._collection_timeout(room))
        has_bot = any(p.is_bot for p in room.players.values())
        logger.info(
            "[room %s] раунд %d старт, гравців: %d, бот: %s",
            room.code, rnd.number, len(room.players), has_bot,
        )
        if has_bot:
            self._spawn(self._bot_submit(room, rnd))

    async def _collection_timeout(self, room: RoomState) -> None:
        await asyncio.sleep(COLLECT_SECONDS)
        logger.info("[room %s] таймер збору спрацював", room.code)
        await self.finish_collection(room)

    async def _bot_submit(self, room: RoomState, rnd: Round) -> None:
        await asyncio.sleep(random.uniform(1.0, 1.8))
        if self.by_code.get(room.code) is not room:
            logger.warning("[room %s] бот-стікер: кімнату не знайдено, вихід", room.code)
            return
        if room.current is not rnd or rnd.collection_done or rnd.voting_done:
            logger.warning("[room %s] бот-стікер: фаза змінилась, вихід", room.code)
            return
        rnd.stickers[BOT_PLAYER_ID] = Sticker(file_id=random_bot_emoji(), media="emoji")
        rnd.names[BOT_PLAYER_ID] = room.players[BOT_PLAYER_ID].name
        logger.info(
            "[room %s r%d] бот кинув емоджі, зібрано %d/%d",
            room.code, rnd.number, len(rnd.stickers), len(room.players),
        )
        self._try_end_collection(room)

    async def _bot_vote(self, room: RoomState, rnd: Round) -> None:
        await asyncio.sleep(random.uniform(1.0, 2.0))
        if self.by_code.get(room.code) is not room:
            logger.warning("[room %s] бот-голос: кімнату не знайдено, вихід", room.code)
            return
        if room.current is not rnd or rnd.voting_done:
            logger.warning("[room %s] бот-голос: фаза змінилась, вихід", room.code)
            return
        own_number = rnd.numbers.get(BOT_PLAYER_ID)
        candidates = [num for num in rnd.numbers.values() if num != own_number]
        if candidates:
            rnd.votes[BOT_PLAYER_ID] = random.choice(candidates)
        logger.info(
            "[room %s r%d] бот проголосував за №%s, проголосувало %d/%d",
            room.code, rnd.number, candidates[0] if candidates else None,
            len(rnd.votes), len(room.players),
        )
        self._try_end_voting(room)

    def _try_end_collection(self, room: RoomState) -> None:
        rnd = room.current
        if not rnd or rnd.collection_done:
            return
        # У story chain режимі – рахуємо тільки людей (без бота)
        if room.game_mode == "story_chain":
            humans = sum(1 for p in room.players.values() if not p.is_bot)
            if len(rnd.stickers) >= humans:
                logger.info(
                    "[room %s r%d] усі люди написали -> завершую збір",
                    room.code, rnd.number,
                )
                self._spawn(self.finish_collection(room))
        else:
            if len(rnd.stickers) >= len(room.players):
                logger.info(
                    "[room %s r%d] усі скинули стікери -> завершую збір",
                    room.code, rnd.number,
                )
                self._spawn(self.finish_collection(room))

    def _try_end_voting(self, room: RoomState) -> None:
        rnd = room.current
        if not rnd or rnd.voting_done:
            return
        if rnd.numbers and len(rnd.votes) >= len(room.players):
            logger.info(
                "[room %s r%d] усі проголосували -> завершую голосування",
                room.code, rnd.number,
            )
            self._spawn(self.finish_voting(room))

    def submit_story_segment(self, room: RoomState, user_id: int, text: str) -> Round:
        if user_id not in room.players:
            raise GameError("Ви не гравець цієї кімнати.")
        rnd = room.current
        if not rnd or rnd.collection_done or rnd.voting_done:
            raise GameError("⏰ Час збору продовження історій минув.")
        if user_id in rnd.stickers:
            raise GameError("Ви вже надіслали своє продовження у цьому раунді.")

        players_list = list(room.players.values())
        player_idx = next((i for i, p in enumerate(players_list) if p.user_id == user_id), 0)
        num_chains = len(room.story_chains) if room.story_chains else 1
        chain_idx = (player_idx + room.round_number - 1) % num_chains
        chain = room.story_chains[chain_idx]

        full_text = text.strip()
        tail = _extract_tail_words(full_text, max_words=5)

        player_info = room.players[user_id]
        segment = StorySegment(
            author_id=user_id,
            author_name=player_info.name,
            full_text=full_text,
            tail_text=tail,
        )
        chain.segments.append(segment)

        rnd.stickers[user_id] = Sticker(file_id=full_text, media="text")
        rnd.names[user_id] = player_info.name

        self._spawn(self._update_round_progress(room))
        self._try_end_collection(room)
        return rnd

    async def _start_story_chain_round(self, room: RoomState) -> None:
        room.round_number += 1
        room.last_activity = time.time()
        rnd = Round(number=room.round_number, situation="Story Chain")
        room.current = rnd

        round_text = self._format_round_progress_text(room, rnd)
        keyboard = round_send_meme_kb(self.bot_username, mode="story_chain")
        msg = await self.bot.send_message(
            room.chat_id,
            round_text,
            reply_markup=keyboard,
        )
        rnd.round_msg_id = msg.message_id

        players_list = list(room.players.values())
        num_chains = len(room.story_chains) if room.story_chains else 1

        for idx, player in enumerate(players_list):
            if player.is_bot:
                continue

            chain_idx = (idx + room.round_number - 1) % num_chains
            chain = room.story_chains[chain_idx]

            if not chain.segments:
                prompt_tail = _extract_tail_words(chain.initial_starter, max_words=6)
            else:
                prompt_tail = chain.segments[-1].tail_text

            try:
                await self.bot.send_message(
                    player.user_id,
                    f"📖 РАУНД {rnd.number}/{room.total_rounds} (Story Chain)\n\n"
                    f"💬 «...{prompt_tail}»\n\n"
                    f"✍️ Напишіть продовження цієї фрази (1-2 речення) у відповідь на це повідомлення!",
                )
            except Exception as exc:
                logger.warning("Не вдалося надіслати сповіщення у ПП гравцю %s: %s", player.user_id, exc)

        await self._set_states(room, GameStates.waiting_sticker)
        rnd.collection_task = self._spawn(self._collection_timeout(room))
        has_bot = any(p.is_bot for p in room.players.values())
        if has_bot:
            self._spawn(self._bot_submit_story(room, rnd))

    async def _bot_submit_story(self, room: RoomState, rnd: Round) -> None:
        await asyncio.sleep(random.uniform(1.0, 2.0))
        if self.by_code.get(room.code) is not room or room.current is not rnd or rnd.collection_done:
            return
        bot_continuations = [
            "і тут звідкись вистрибнув рожевий фламінго у сонцезахисних окулярах і почав танцювати чечітку.",
            "раптово пролунав сигнал тривоги і всі згадали про невимкнену праску на кухні.",
            "після цього комендант мовчки кивнув і дав усім безкоштовний купон на піцу.",
            "але тут втрутився кіт і перекинув склянку з гарячим чаєм прямо на ноутбук.",
            "і саме в цей момент над дахом пролетіла літаюча тарілка з марсіанами.",
            "тоді хтось почав сміятися так голосно, що розбивалися всі вікна на кілометр навколо.",
            "раптом усім стало сумно від піни з туалету, що виливалась на підлогу.",
            "у цей момент дверь відчинилась й заходить ведмідь у чепці від піжами.",
            "але виявилось, що це був сон і всі прокинулись в дикому страху.",
            "тоді хтось випадково натиснув червону кнопку з написом «НЕ ТИСНУТИ».",
            "і тут вибухнула касса супермаркету, розлетавшись конфетами по всій площі.",
            "раптово почувся запах, що змусив усіх утікати як полоскавці від кота.",
            "при цьому охоронець сказав щось таке, що всі замовкли в шоку.",
            "а потім виявилось, що це був не той гараж, й машини почали розповідати дотепи.",
            "через п'ять секунд активувалась сирена тому що хтось знайшов під диваном давнину.",
            "при цьому навіть тенісна ракетка почала сміятися над ситуацією.",
            "і раптом кажан влетів крізь вікно й почав робити фігури вищого пілотажу.",
            "щось дивне станулось з гравітацією й всі почали плавати до стелі.",
            "при цьому кот тихо спостерігав, як чай піднявся у чашку в зворотному напрямку.",
            "тоді жужелиця сказала щось про альтернативну реальність й це його загубило.",
        ]
        chosen = random.choice(bot_continuations)
        try:
            self.submit_story_segment(room, BOT_PLAYER_ID, chosen)
        except Exception as exc:
            logger.warning("Бот не зміг подати сюжетне продовження: %s", exc)

    async def _save_stories_to_file(self, room: RoomState) -> str:
        """Зберігає всі історії в текстовий файл"""
        import pathlib
        import datetime

        stories_dir = pathlib.Path("data/stories")
        stories_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = stories_dir / f"story_chain_{room.code}_{timestamp}.txt"

        content = []
        content.append("=" * 70)
        content.append(f"STORY CHAIN GAME — КІД: {room.code}")
        content.append(f"Дата: {datetime.datetime.now().strftime('%d.%m.%Y %H:%M:%S')}")
        content.append(f"Гравців: {len([p for p in room.players.values() if not p.is_bot])}")
        content.append(f"Раундів: {room.total_rounds}")
        content.append("=" * 70)
        content.append("")

        for i, chain in enumerate(room.story_chains, start=1):
            content.append(f"\n📖 ІСТОРІЯ №{i}")
            content.append("─" * 70)
            content.append(f"\n🌅 Початок:\n{chain.initial_starter}\n")

            for j, seg in enumerate(chain.segments, start=1):
                content.append(f"({j}) {seg.full_text}")
                content.append(f"    — {seg.author_name}\n")

            content.append("— Кінець —\n")

        content.append("\n" + "=" * 70)
        content.append("Збережено автоматично. Гра пройшла УТ успішно! 🎉")

        with open(filename, "w", encoding="utf-8") as f:
            f.write("\n".join(content))

        return str(filename)

    async def _finish_story_chain_game(self, room: RoomState) -> None:
        num_stories = len(room.story_chains)

        # === Збереження історій ===
        saved_file = await self._save_stories_to_file(room)
        logger.info(f"[room {room.code}] Історії збережено: {saved_file}")

        # === Вступна заставка ===
        await self.bot.send_message(
            room.chat_id,
            "⏳ Збираємо всі фрагменти докупи...",
        )
        await asyncio.sleep(1.5)
        await self.bot.send_message(
            room.chat_id,
            "📖✨ Вітаємо! Усі раунди завершено.\n\n"
            f"Зараз ми покажемо {'абсурдну історію' if num_stories == 1 else f'{num_stories} абсурдні історії'}, "
            "яку разом написала ваша команда — насліпу, фрагмент за фрагментом.\n\n"
            "Жоден гравець не знав, що писали інші. 🤫",
        )
        await asyncio.sleep(2.0)

        story_titles = [
            "«Абсурдна пригода»",
            "«Дуже важлива подія»",
            "«Загадкова ніч»",
            "«Нічого не зрозуміло, але цікаво»",
            "«Шедевр колективного розуму»",
            "«Справа, яка не мала рішення»",
        ]
        random.shuffle(story_titles)

        for i, chain in enumerate(room.story_chains, start=1):
            title = story_titles[(i - 1) % len(story_titles)]

            # Заголовок історії
            await self.bot.send_message(
                room.chat_id,
                f"━━━━━━━━━━━━━━━━━━━━━━\n"
                f"📖  І С Т О Р І Я  №{i}  {title}\n"
                f"━━━━━━━━━━━━━━━━━━━━━━",
            )

            # Збираємо всю історію в одне повідомлення для швидкості
            story_parts = [f"🌅 *Початок...*\n\n_{chain.initial_starter}_\n"]

            for j, seg in enumerate(chain.segments):
                connector = _story_connector(j)
                story_parts.append(f"\n{connector}{seg.full_text}\n\n✒️ _{seg.author_name}_")

            story_parts.append("\n\n— *Кінець* —")
            full_story = "".join(story_parts)

            # Відправляємо всю історію одним повідомленням
            await self.bot.send_message(
                room.chat_id,
                full_story,
                parse_mode="Markdown",
            )
            await asyncio.sleep(0.2)  # Мінімальна затримка між історіями

        # === Фінальні аплодисменти ===
        await self.bot.send_message(
            room.chat_id,
            "🎭 Ось такі у вас таланти!\n\n"
            "Кожен писав наосліп — і разом вийшло щось геніальне 🏆\n\n"
            "📁 Усі історії збережено в файл (див. data/stories/)\n"
            "🔄 Грайте знову — /create",
        )

        room.players.pop(BOT_PLAYER_ID, None)
        room.status = "lobby"
        room.current = None
        room.story_chains = []
        await self._persist_room(room)
        await self.update_panel(room)

    async def finish_collection(self, room: RoomState) -> None:
        rnd = room.current
        if not rnd or rnd.collection_done:
            return
        rnd.collection_done = True
        if rnd.collection_task:
            rnd.collection_task.cancel()
            rnd.collection_task = None
        await self._clear_states(room, GameStates.waiting_sticker)
        logger.info(
            "[room %s r%d] збір завершено, стікерів/фрагментів: %d",
            room.code, rnd.number, len(rnd.stickers),
        )

        if room.game_mode == "story_chain":
            if rnd.number >= room.total_rounds:
                await self._finish_story_chain_game(room)
            else:
                await self._start_story_chain_round(room)
            return

        if not rnd.stickers:
            await self.bot.send_message(
                room.chat_id,
                "😴 Жодного мема не надіслано — раунд пропущено.\n"
                "📩 Меми надсилайте боту в особисті повідомлення.",
            )
            await self._proceed(room)
            return

        player_ids = list(rnd.stickers)
        random.shuffle(player_ids)
        rnd.numbers = {pid: index for index, pid in enumerate(player_ids, start=1)}

        for pid, number in rnd.numbers.items():
            sticker = rnd.stickers[pid]
            caption = f"🎭 Стікер №{number}"
            keyboard = vote_kb(room.code, number)
            try:
                if sticker.media == "sticker":
                    await self.bot.send_message(room.chat_id, f"{caption} 👇")
                    await self.bot.send_sticker(
                        room.chat_id, sticker.file_id, reply_markup=keyboard
                    )
                elif sticker.media == "emoji":
                    await self.bot.send_message(
                        room.chat_id,
                        f"{caption}\n{sticker.file_id}",
                        reply_markup=keyboard,
                    )
                elif sticker.media == "video":
                    await self.bot.send_video(
                        room.chat_id, sticker.file_id, caption=caption, reply_markup=keyboard
                    )
                elif sticker.media == "video_note":
                    await self.bot.send_message(room.chat_id, f"{caption} 👇")
                    await self.bot.send_video_note(
                        room.chat_id, sticker.file_id, reply_markup=keyboard
                    )
                elif sticker.media == "animation":
                    await self.bot.send_animation(
                        room.chat_id, sticker.file_id, caption=caption, reply_markup=keyboard
                    )
                elif sticker.media == "document":
                    await self.bot.send_document(
                        room.chat_id, sticker.file_id, caption=caption, reply_markup=keyboard
                    )
                else:
                    await self.bot.send_photo(
                        room.chat_id, sticker.file_id, caption=caption, reply_markup=keyboard
                    )
            except TelegramBadRequest as exc:
                await self.bot.send_message(
                    room.chat_id, f"{caption} — не вдалося переслати медіа ({exc})"
                )

        await self.bot.send_message(
            room.chat_id,
            f"🗳 Анонімне голосування!\n"
            f"Оберіть найкращий стікер кнопкою під ним (голосувати за власний не можна).\n"
            f"⏱ Час: {VOTE_SECONDS} секунд.",
        )
        await self._set_states(room, GameStates.waiting_vote)
        rnd.voting_task = self._spawn(self._voting_timeout(room))
        if any(p.is_bot for p in room.players.values()):
            self._spawn(self._bot_vote(room, rnd))

    async def _voting_timeout(self, room: RoomState) -> None:
        await asyncio.sleep(VOTE_SECONDS)
        logger.info("[room %s] таймер голосування спрацював", room.code)
        await self.finish_voting(room)

    async def finish_voting(self, room: RoomState) -> None:
        rnd = room.current
        if not rnd or rnd.voting_done:
            return
        rnd.voting_done = True
        if rnd.voting_task:
            rnd.voting_task.cancel()
            rnd.voting_task = None
        await self._clear_states(room, GameStates.waiting_vote)
        logger.info(
            "[room %s r%d] голосування завершено, голосів: %d",
            room.code, rnd.number, len(rnd.votes),
        )

        by_number = {num: pid for pid, num in rnd.numbers.items()}
        received: dict[int, int] = {}
        for voter_id, number in rnd.votes.items():
            author = by_number.get(number)
            if author is not None:
                received[author] = received.get(author, 0) + 1

        lines = []
        for pid, number in sorted(rnd.numbers.items(), key=lambda kv: kv[1]):
            player = room.players.get(pid)
            got = received.get(pid, 0)
            if player:
                player.score += got
            name = rnd.names.get(pid) or (player.name if player else f"id{pid}")
            lines.append(f"🎭 №{number} — {name} — {got} гол.")

        rating = "\n".join(
            f"{i}. {p.name} — {p.score} бал."
            for i, p in enumerate(
                sorted(room.players.values(), key=lambda p: p.score, reverse=True),
                start=1,
            )
        )
        await self.bot.send_message(
            room.chat_id,
            f"🏁 Раунд {rnd.number}/{room.total_rounds} завершено!\n\n"
            + "\n".join(lines)
            + "\n\n🏆 Поточний рейтинг:\n"
            + rating,
        )
        await self._persist_scores(room)

        if rnd.number >= room.total_rounds:
            await self._finish_game(room)
        else:
            await self._start_round(room)

    async def _proceed(self, room: RoomState) -> None:
        if room.round_number >= room.total_rounds:
            await self._finish_game(room)
        else:
            await self._start_round(room)

    async def _finish_game(self, room: RoomState) -> None:
        sorted_players = sorted(
            room.players.values(), key=lambda p: p.score, reverse=True
        )
        medals = ["🥇", "🥈", "🥉"]
        lines = [
            f"{medals[i] if i < 3 else '🏅'} {p.name} — {p.score} бал."
            for i, p in enumerate(sorted_players)
        ]
        if sorted_players:
            header = f"🎉 Перемагає {sorted_players[0].name}! Вітаємо!"
        else:
            header = "Гра завершена."
        await self.bot.send_message(
            room.chat_id,
            f"🏆 ФІНАЛЬНА ТАБЛИЦЯ ({room.total_rounds} раундів)\n\n"
            + "\n".join(lines)
            + "\n\n"
            + header,
        )
        room.players.pop(BOT_PLAYER_ID, None)
        room.status = "lobby"
        room.current = None
        await self._persist_finish(room, sorted_players)
        await self.update_panel(room)

    # ============================== Службове ==============================

    def status_text(self, room: RoomState) -> str:
        if room.status == "lobby":
            return room_panel_text(room)
        rnd = room.current
        lines = [f"🎮 Гра йде — раунд {room.round_number}/{room.total_rounds}", ""]
        if rnd:
            lines.append(f"📌 {rnd.situation}")
            lines.append("")
            lines.append(f"📸 Стікерів зібрано: {len(rnd.stickers)}/{len(room.players)}")
            if rnd.numbers:
                lines.append(f"🗳 Проголосували: {len(rnd.votes)}/{len(rnd.numbers)}")
        return "\n".join(lines)

    def leaderboard_text(self, room: RoomState) -> str:
        sorted_players = sorted(
            room.players.values(), key=lambda p: p.score, reverse=True
        )
        if not sorted_players:
            return "У кімнаті ще немає гравців."
        lines = [
            f"{i}. {p.name} — {p.score} бал."
            for i, p in enumerate(sorted_players, start=1)
        ]
        return "🏆 Турнірна таблиця:\n" + "\n".join(lines)

    async def update_panel(self, room: RoomState) -> None:
        text = room_panel_text(room)
        keyboard = room_panel_kb(room, self.bot_username)
        if room.panel_msg_id:
            try:
                await self.bot.edit_message_text(
                    text=text,
                    chat_id=room.chat_id,
                    message_id=room.panel_msg_id,
                    reply_markup=keyboard,
                )
                return
            except TelegramBadRequest:
                pass
        message = await self.bot.send_message(
            room.chat_id, text, reply_markup=keyboard
        )
        room.panel_msg_id = message.message_id

    async def delete_panel(self, room: RoomState) -> None:
        if room.panel_msg_id:
            try:
                await self.bot.delete_message(room.chat_id, room.panel_msg_id)
            except TelegramBadRequest:
                pass
            room.panel_msg_id = None

    def _new_code(self) -> str:
        alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ"
        while True:
            code = "".join(random.choices(alphabet, k=4))
            if code not in self.by_code:
                return code

    async def _random_situation(self) -> str:
        async with SessionLocal() as session:
            result = await session.execute(
                select(Situation).order_by(func.random()).limit(1)
            )
            situation = result.scalar_one_or_none()
            if situation is None:
                raise GameError(
                    "База ситуацій порожня. Перезапустіть бота для заповнення."
                )
            situation.uses_count += 1
            await session.commit()
            return situation.text

    # ============================== FSM-стани ==============================

    async def _set_states(self, room: RoomState, state) -> None:
        for player_id in room.players:
            if player_id == BOT_PLAYER_ID:
                continue
            await self._set_state_for(room.chat_id, player_id, state)

    async def _set_state_for(self, chat_id: int, user_id: int, state) -> None:
        try:
            key = StorageKey(bot_id=self.bot.id, chat_id=chat_id, user_id=user_id)
            await self.storage.set_state(key=key, state=state)
        except Exception as exc:
            logger.warning("Не вдалося встановити FSM-стан: %s", exc)

    async def _clear_states(self, room: RoomState, state=None) -> None:
        for player_id in room.players:
            if player_id == BOT_PLAYER_ID:
                continue
            try:
                key = StorageKey(
                    bot_id=self.bot.id, chat_id=room.chat_id, user_id=player_id
                )
                await self.storage.set_state(key=key, state=None)
            except Exception as exc:
                logger.warning("Не вдалося очистити FSM-стан: %s", exc)

    # ============================== База даних ==============================

    async def _persist_room(self, room: RoomState) -> None:
        async with SessionLocal() as session:
            db_room = await session.scalar(
                select(Room).where(Room.chat_id == room.chat_id)
            )
            if db_room is None:
                db_room = Room(
                    chat_id=room.chat_id,
                    code=room.code,
                    creator_id=room.creator_id,
                    status=room.status,
                    round_number=room.round_number,
                )
                session.add(db_room)
                await session.flush()
            else:
                db_room.code = room.code
                db_room.creator_id = room.creator_id
                db_room.status = room.status
                db_room.round_number = room.round_number

            rows = (
                await session.execute(
                    select(Player).where(Player.room_id == db_room.id)
                )
            ).scalars()
            existing = {row.user_id: row for row in rows}

            for player in room.players.values():
                if player.user_id <= 0:
                    continue
                row = existing.get(player.user_id)
                if row is None:
                    session.add(
                        Player(
                            room_id=db_room.id,
                            user_id=player.user_id,
                            username=player.username,
                            full_name=player.full_name,
                            is_creator=player.is_creator,
                            score=player.score,
                        )
                    )
                else:
                    row.username = player.username
                    row.full_name = player.full_name
                    row.is_creator = player.is_creator
                    row.score = player.score

            for user_id, row in existing.items():
                if user_id not in room.players:
                    await session.delete(row)

            await session.commit()

    async def _persist_scores(self, room: RoomState) -> None:
        async with SessionLocal() as session:
            db_room = await session.scalar(
                select(Room).where(Room.chat_id == room.chat_id)
            )
            if db_room is None:
                return
            rows = (
                await session.execute(
                    select(Player).where(Player.room_id == db_room.id)
                )
            ).scalars()
            for row in rows:
                player = room.players.get(row.user_id)
                if player:
                    row.score = player.score
            await session.commit()

    async def _persist_finish(
        self, room: RoomState, sorted_players: list[PlayerInfo]
    ) -> None:
        sorted_players = [p for p in sorted_players if p.user_id > 0]
        max_score = sorted_players[0].score if sorted_players else 0
        winners = {p.user_id for p in sorted_players if p.score == max_score and p.score > 0}
        async with SessionLocal() as session:
            db_room = await session.scalar(
                select(Room).where(Room.chat_id == room.chat_id)
            )
            if db_room is None:
                return
            rows = (
                await session.execute(
                    select(Player).where(Player.room_id == db_room.id)
                )
            ).scalars()
            for row in rows:
                if row.user_id in room.players:
                    row.games_played += 1
                    if row.user_id in winners:
                        row.wins += 1
            await session.commit()
        await self._persist_room(room)

    async def _disband(self, room: RoomState) -> None:
        rnd = room.current
        if rnd:
            for task in (rnd.collection_task, rnd.voting_task):
                if task:
                    task.cancel()
            room.current = None
        chat_rooms = self.rooms_by_chat.get(room.chat_id, [])
        if room in chat_rooms:
            chat_rooms.remove(room)
        self.by_code.pop(room.code, None)
        await self.delete_panel(room)
        async with SessionLocal() as session:
            db_room = await session.scalar(
                select(Room).where(Room.chat_id == room.chat_id)
            )
            if db_room is not None:
                await session.delete(db_room)
                await session.commit()

    async def restore(self) -> None:
        async with SessionLocal() as session:
            db_rooms = (await session.execute(select(Room))).scalars().all()
            for db_room in db_rooms:
                rows = (
                    await session.execute(
                        select(Player).where(Player.room_id == db_room.id)
                    )
                ).scalars()
                players = [row for row in rows if row.user_id > 0]
                if not players:
                    continue
                room = RoomState(
                    chat_id=db_room.chat_id,
                    code=db_room.code,
                    creator_id=db_room.creator_id,
                    status="lobby",
                    round_number=0,
                )
                for row in players:
                    room.players[row.user_id] = PlayerInfo(
                        user_id=row.user_id,
                        username=row.username,
                        full_name=row.full_name,
                        is_creator=row.is_creator,
                    )
                self.rooms_by_chat.setdefault(room.chat_id, []).append(room)
                self.by_code[room.code] = room
        if self.rooms_by_chat:
            print(f"[restore] Відновлено {len(self.by_code)} кімнат з бази даних.")


game_manager = GameManager()