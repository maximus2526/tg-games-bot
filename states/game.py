from aiogram.fsm.state import State, StatesGroup


class GameStates(StatesGroup):
    waiting_sticker = State()
    waiting_vote = State()