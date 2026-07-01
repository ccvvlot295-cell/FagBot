from __future__ import annotations

from aiogram.fsm.state import State, StatesGroup


class QuizStates(StatesGroup):
    # The only state we actually need: while a quiz session is active,
    # this gates answer-callback recovery logic (see handlers/quiz.py).
    # Test selection and result screens are plain stateless callback
    # routing, so they don't need their own FSM states.
    in_quiz = State()


class AdminStates(StatesGroup):
    broadcast_input = State()
