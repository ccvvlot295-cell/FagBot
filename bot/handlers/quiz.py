from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from typing import Any

import structlog
from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery

from bot.data import ALL_TESTS
from bot.database import repository
from bot.keyboards.main import after_result_kb, confirm_start_test_kb
from bot.keyboards.quiz import question_kb
from bot.services import achievements as ach_service
from bot.services import i18n
from bot.services.quiz_engine import calculate_result, get_session_questions
from bot.states.quiz import QuizStates
from bot.utils.formatting import fmt_question, fmt_result, fmt_test_intro, get_test_display_name

logger = structlog.get_logger(__name__)
router = Router(name="quiz")

_SAFE_EDIT_LIMIT = 4096


@router.callback_query(F.data.startswith("test:"))
async def cb_test_intro(call: CallbackQuery, state: FSMContext, db_user_id: int, user_lang: str | None = None) -> None:
    lang = i18n.normalize_lang(user_lang)
    test_id = call.data.split(":")[1]
    if test_id not in ALL_TESTS:
        await call.answer(i18n.t(lang, "common.test_not_found"), show_alert=True)
        return

    await state.clear()
    await repository.abandon_in_progress_attempts(db_user_id)

    text = fmt_test_intro(test_id, lang)
    await call.message.edit_text(
        text,
        reply_markup=confirm_start_test_kb(test_id, lang),
        parse_mode="HTML",
    )
    await call.answer()


@router.callback_query(F.data.startswith("quiz:start:"))
async def cb_start_quiz(call: CallbackQuery, state: FSMContext, db_user_id: int, user_lang: str | None = None) -> None:
    lang = i18n.normalize_lang(user_lang)
    test_id = call.data.split(":")[2]
    if test_id not in ALL_TESTS:
        await call.answer(i18n.t(lang, "common.test_not_found"), show_alert=True)
        return

    questions = get_session_questions(test_id, lang=lang)
    attempt_id = await repository.create_attempt(db_user_id, test_id, questions)

    await state.set_state(QuizStates.in_quiz)
    await state.update_data(
        attempt_id=attempt_id,
        test_id=test_id,
        questions=questions,
        current_index=0,
        start_ts=int(time.time()),
    )

    await _send_question(call, state, questions, 0, attempt_id, test_id, lang)
    logger.info("quiz_started", user_id=call.from_user.id, test_id=test_id, attempt_id=attempt_id, lang=lang)


@router.callback_query(F.data.startswith("answer:"))
async def cb_answer(call: CallbackQuery, state: FSMContext, db_user_id: int, user_lang: str | None = None) -> None:
    lang = i18n.normalize_lang(user_lang)
    parts = call.data.split(":")
    if len(parts) != 4:
        await call.answer()
        return

    _, attempt_id_str, question_id, answer_idx_str = parts
    attempt_id = int(attempt_id_str)
    answer_idx = int(answer_idx_str)

    data = await state.get_data()
    current_state = await state.get_state()

    if current_state != QuizStates.in_quiz.state or data.get("attempt_id") != attempt_id:
        recovered = await _recover_session(attempt_id, db_user_id, state)
        if recovered is None:
            await call.answer(i18n.t(lang, "common.session_expired"), show_alert=True)
            return
        data = recovered

    questions: list[dict] = data["questions"]
    current_index: int = data["current_index"]
    test_id: str = data["test_id"]
    start_ts: int = data.get("start_ts", int(time.time()))

    # Verify question_id matches expected position; stale taps are ignored quietly
    if current_index >= len(questions):
        await call.answer()
        return
    expected_q = questions[current_index]
    if expected_q["id"] != question_id:
        await call.answer()
        return

    await repository.save_answer(attempt_id, question_id, answer_idx)
    next_index = current_index + 1

    if next_index >= len(questions):
        # Finish quiz
        attempt_row = await repository.get_attempt(attempt_id)
        if not attempt_row:
            await call.answer(i18n.t(lang, "common.session_error"), show_alert=True)
            await state.clear()
            return

        all_answers: dict[str, int] = json.loads(attempt_row["answers_json"] or "{}")
        result = calculate_result(test_id, questions, all_answers, lang=lang)
        duration = int(time.time()) - start_ts

        await repository.complete_attempt(
            attempt_id=attempt_id,
            score=result["score"],
            max_score=result["max_score"],
            percentage=result["percentage"],
            result_category=result["category"],
            result_label=result["label"],
            duration_seconds=duration,
        )

        # Check achievements
        all_attempts = await repository.get_user_attempts(db_user_id, limit=100)
        stats = await repository.get_user_stats(db_user_id)
        newly_earned = await ach_service.check_and_award(
            user_id=db_user_id,
            test_type=test_id,
            percentage=result["percentage"],
            duration_seconds=duration,
            total_completed=stats["total_completed"],
            attempts=all_attempts,
            lang=lang,
        )

        attempt_number = attempt_row["attempt_number"] or 1
        text = fmt_result(result, test_id, attempt_number, duration, newly_earned, lang)

        await state.clear()
        try:
            await call.message.edit_text(
                text[:_SAFE_EDIT_LIMIT],
                reply_markup=after_result_kb(test_id, lang),
                parse_mode="HTML",
            )
        except Exception:
            await call.message.answer(
                text[:_SAFE_EDIT_LIMIT],
                reply_markup=after_result_kb(test_id, lang),
                parse_mode="HTML",
            )

        logger.info(
            "quiz_completed",
            user_id=call.from_user.id,
            test_id=test_id,
            result=result["category"],
            duration=duration,
        )
    else:
        await state.update_data(current_index=next_index)
        await _send_question(call, state, questions, next_index, attempt_id, test_id, lang)

    await call.answer()


async def _recover_session(
    attempt_id: int, db_user_id: int, state: FSMContext
) -> dict[str, Any] | None:
    """
    Rebuild quiz session data from the database when in-memory FSM state
    is missing (e.g. after a Render process restart). Returns the
    reconstructed data dict, or None if the attempt cannot be resumed.
    """
    attempt_row = await repository.get_attempt(attempt_id)
    if (
        not attempt_row
        or attempt_row["user_id"] != db_user_id
        or attempt_row["status"] != "in_progress"
    ):
        return None

    questions: list[dict] = json.loads(attempt_row["questions_json"] or "[]")
    answers: dict[str, int] = json.loads(attempt_row["answers_json"] or "{}")
    current_index = len(answers)

    if not questions or current_index >= len(questions):
        return None

    data = {
        "attempt_id": attempt_id,
        "test_id": attempt_row["test_type"],
        "questions": questions,
        "current_index": current_index,
        "start_ts": _parse_sqlite_utc_ts(attempt_row["started_at"]),
    }
    await state.set_state(QuizStates.in_quiz)
    await state.update_data(**data)
    logger.info("quiz_session_recovered", attempt_id=attempt_id, user_id=db_user_id)
    return data


def _parse_sqlite_utc_ts(ts: str | None) -> int:
    if not ts:
        return int(time.time())
    try:
        dt = datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")
        return int(dt.replace(tzinfo=timezone.utc).timestamp())
    except ValueError:
        return int(time.time())


async def _send_question(
    call: CallbackQuery,
    state: FSMContext,
    questions: list[dict],
    index: int,
    attempt_id: int,
    test_id: str,
    lang: str = "uk",
) -> None:
    q = questions[index]
    total = len(questions)
    test_name = i18n.get_test_meta(test_id, lang).get("name") or get_test_display_name(test_id, lang)

    text = fmt_question(
        test_name=test_name,
        question_text=q["text"],
        options=q["options"],
        current=index + 1,
        total=total,
        lang=lang,
    )
    kb = question_kb(
        attempt_id=attempt_id,
        question_id=q["id"],
        options=q["options"],
        current=index + 1,
        total=total,
        lang=lang,
    )

    try:
        await call.message.edit_text(text, reply_markup=kb, parse_mode="HTML")
    except Exception:
        await call.message.answer(text, reply_markup=kb, parse_mode="HTML")
