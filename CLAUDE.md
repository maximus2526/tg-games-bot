# Мемологія UA — Telegram Bot

## Архітектура

```
tg-botz/
├── bot.py                  # Точка входу, налаштування dp, запуск polling
├── config.py               # Завантаження .env (BOT_TOKEN, DATABASE_URL)
├── constants.py            # COLLECT_SECONDS=60, VOTE_SECONDS=90, MAX_PLAYERS=8, MIN_PLAYERS=2, TOTAL_ROUNDS=5
├── database/
│   ├── models.py           # SQLAlchemy ORM: Room, Player, Game, Winner
│   ├── session.py          # create_async_engine, async_sessionmaker, init_db() з міграціями
│   └── seed.py             # 200 ситуацій, 8 категорій, seed_situations() — вставка тільки нових
├── handlers/
│   ├── lobby.py            # /create, /join, /start, /status, /leaderboard, /help, callback: start/kick/end/refresh/leave/set_mode
│   └── game.py             # group_media (стікери/GIF/відео/video_note/емоджі), private_sticker, on_vote
├── keyboards/
│   ├── lobby.py            # room_panel_kb, kick_menu_kb, rooms_list_kb, main_pm_kb, round_send_meme_kb
│   └── game.py             # vote_kb
├── services/
│   └── game_manager.py     # GameManager (синглтон), RoomState, Round, PlayerInfo, StoryChain, StorySegment
├── states/
│   └── game.py             # GameStates FSM (waiting_sticker, waiting_vote)
├── data/
│   ├── memologia.db        # SQLite база даних
│   ├── bot.pid             # PID запущеного бота
│   ├── bot_err.log         # stderr логи
│   └── bot.log             # stdout логи
└── .env                    # BOT_TOKEN=..., DATABASE_URL=sqlite+aiosqlite:///data/memologia.db
```

## Режими гри

- **memologia** — 5 раундів: ситуація → анонімні стікери → анонімне голосування → переможець
- **story_chain** — 5 раундів: стартова фраза → гравці пишуть продовження наосліп → фінальний показ історій

## Ключові конвенції

- **aiogram 3.30.0** — `CommandStart()` (екземпляр, не клас!), `F.chat.type.in_(...)`, `dp.feed_update(Update.model_validate(dict))`
- **FSM storage** — `storage=MemoryStorage()` з dp; set_state(key, state) — НЕ `set_state(bot=..., key=..., state=...)`
- **Стікери**: `message.sticker` → "sticker", `message.photo` → "photo", `message.video` → "video", `message.video_note` → "video_note", `message.animation` → "animation", `message.document` (image/* або video/mp4) → "document", текст з емоджі → "emoji"
- **Фінальний показ**: `finish_collection()` — кожен стікер окремим повідомленням з голосуванням; для video_note окремий номер + send_video_note
- **Solo mode**: 1 гравець → бот автоматично додається як гравець (BOT_PLAYER_ID=0), кидає випадковий стікер та голосує
- **Вихід під час гри**: role creator передається іншому; end_room(code, user_id) — повний розпуск кімнати
- **Telegram privacy mode**: бот НЕ бачить фото/відео в групах без вимкнення privacy. Рішення: надсилати меми в ПП бота

## База даних

- **Room**: chat_id (UNIQUE), code, creator_id, status (lobby/playing), game_mode, round_number, panel_msg_id, last_activity
- **Player**: room_id (FK), user_id, username, name, wins
- **Game**: room_id (FK), round_number, situation, stickers_json, numbers_json, votes_json, winner_id, winner_name
- **Winner**: room_id (FK), user_id, username, name, wins

## Деплой (Windows)

```powershell
# Запуск
$p = Start-Process .\.venv\Scripts\python.exe -ArgumentList "-X","utf8","bot.py" -WindowStyle Hidden -RedirectStandardOutput data\bot.log -RedirectStandardError data\bot_err.log -PassThru
$p.Id | Set-Content data\bot.pid

# Перезапуск
Get-Process python* | Stop-Process -Force; Start-Sleep 2; <запуск знову>
```

## Тести

Знаходяться в `C:\Users\maxim\AppData\Local\Temp\opencode\`:
- `test_flow.py` — повний flow (сolo, multiplayer, leave, end_room)
- `test_solo.py` — solo з ботом
- `smoke_test.py` — multiplayer smoke test (очікує 200 ситуацій)
- `test_media.py` — всі типи медіа (sticker/photo/video/video_note/animation/gif-doc/emoji/text)
- `feed_test.py` — маршрутизація хендлерів
- `check_db.py`, `cleanup.py` — утиліти

Запуск: `.venv\Scripts\python -X utf8 C:\Users\maxim\AppData\Local\Temp\opencode\<test>.py`

## Відомі пастки

1. `CommandStart` у aiogram 3.30 — передавати `CommandStart()`, не `CommandStart`
2. `result.fetchall()` у SQLAlchemy 2.x — НЕ додавати `await`
3. `submit_vote` — синхронна, не `await`
4. FakeBot в тестах потребує: `send_animation`, `send_video_note`, `send_document`, `send_video`, `send_photo`, `send_sticker`, `send_message`, `edit_message_text`, `delete_message`
5. `childprocess.kill` попередження opencode — нешкідливе, бот продовжує працювати
