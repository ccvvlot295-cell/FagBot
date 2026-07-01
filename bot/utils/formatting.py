from __future__ import annotations

import math
from typing import Any

from bot.data import ALL_TESTS
from bot.services import i18n


def get_test_display_name(test_id: str, lang: str = "uk") -> str:
    """'{emoji} {name}', e.g. '📚 Стиль навчання' / '📚 Стиль обучения'."""
    meta = i18n.get_test_meta(test_id, lang)
    name = meta.get("name", test_id)
    emoji = meta.get("emoji", "")
    return f"{emoji} {name}".strip() if emoji else name


def fmt_duration(seconds: int, lang: str = "uk") -> str:
    minutes, secs = divmod(int(seconds), 60)
    if minutes:
        return i18n.t(lang, "common.time_with_minutes", m=minutes, s=secs)
    return i18n.t(lang, "common.time_seconds_only", s=secs)


def _resolve_label(entry: dict, test_id: str, lang: str) -> str:
    """Prefer re-localizing from the stored (language-independent)
    result_category so old attempts flip language along with the rest
    of the UI; fall back to whatever display text was actually stored
    (covers rows with no category, or a category from before the IQ
    category-storage fix)."""
    category = entry.get("result_category")
    resolved = i18n.get_result_label(test_id, category, lang) if category else None
    if resolved:
        return resolved
    return entry.get("result_label") or i18n.t(lang, "common.dash")


def fmt_test_intro(test_id: str, lang: str = "uk") -> str:
    test = ALL_TESTS[test_id]
    meta = i18n.get_test_meta(test_id, lang)
    n = test.get("questions_per_session", 15)
    name = meta.get("name", test["name"])
    emoji = meta.get("emoji", test["emoji"])
    description = meta.get("description", test["description"])

    return (
        f"{emoji} <b>{name}</b>\n\n"
        f"{description}\n\n"
        f"{i18n.t(lang, 'quiz.intro_conditions_title')}\n"
        f"{i18n.t(lang, 'quiz.intro_question_count', n=n)}\n"
        f"{i18n.t(lang, 'quiz.intro_honest')}\n"
        f"{i18n.t(lang, 'quiz.intro_no_wrong')}\n"
        f"{i18n.t(lang, 'quiz.intro_first_choice')}\n\n"
        f"{i18n.t(lang, 'quiz.intro_avg_time', range=_est_minutes(n))}\n\n"
        f"{i18n.t(lang, 'quiz.intro_ready')}"
    )


def _est_minutes(n: int) -> str:
    low = math.ceil(n * 0.25)
    high = math.ceil(n * 0.4)
    return f"{low}–{high}"


def fmt_question(
    test_name: str,
    question_text: str,
    options: list[str],
    current: int,
    total: int,
    lang: str = "uk",
) -> str:
    header = i18n.t(lang, "quiz.question_header", test_name=test_name, current=current, total=total)
    labels = ["А", "Б", "В", "Г", "Ґ"] if lang == "uk" else ["А", "Б", "В", "Г", "Д"]
    options_text = "\n".join(
        f"<b>{labels[i]})</b> {opt}" for i, opt in enumerate(options) if i < len(labels)
    )
    return f"{header}\n\n❓ <b>{question_text}</b>\n\n{options_text}"


def fmt_result(
    result: dict[str, Any],
    test_id: str,
    attempt_number: int,
    duration_seconds: int,
    newly_earned: list[dict],
    lang: str = "uk",
) -> str:
    test_name = i18n.get_test_meta(test_id, lang).get("name", ALL_TESTS[test_id]["name"])
    emoji = result.get("emoji", "🎯")
    label = result.get("label", "")
    description = result.get("description", "")
    strengths = result.get("strengths", [])
    growth = result.get("growth", [])
    score = result.get("score", 0)
    max_score = result.get("max_score", 0)
    percentage = result.get("percentage", 0)
    iq_range = result.get("iq_range", "")

    time_str = fmt_duration(duration_seconds, lang)

    lines = [
        i18n.t(lang, "result.title", test_name=test_name),
        "═" * 32,
        "",
        f"{emoji} <b>{label}</b>",
    ]

    if iq_range:
        lines.append(i18n.t(lang, "result.iq_estimate", range=iq_range))

    lines += [
        "",
        f"{description}",
        "",
        "─" * 32,
        i18n.t(lang, "result.stats_title"),
    ]

    if test_id == "iq":
        lines.append(i18n.t(lang, "result.correct_answers", score=int(score), max=int(max_score)))
    else:
        lines.append(i18n.t(lang, "result.profile_match", pct=f"{percentage:.0f}"))

    lines += [
        i18n.t(lang, "result.time_label", time=time_str),
        i18n.t(lang, "result.attempt_label", n=attempt_number),
        "",
    ]

    if strengths:
        lines.append(i18n.t(lang, "result.strengths_title"))
        for s in strengths[:3]:
            lines.append(f"  ✦ {s}")
        lines.append("")

    if growth:
        lines.append(i18n.t(lang, "result.growth_title"))
        for g in growth[:3]:
            lines.append(f"  → {g}")
        lines.append("")

    if newly_earned:
        lines.append(i18n.t(lang, "result.new_achievements_title"))
        for ach in newly_earned:
            lines.append(f"  {ach['emoji']} {ach['name']}")
        lines.append("")

    return "\n".join(lines)


def fmt_user_stats(
    stats: dict[str, Any], first_name: str, achievements_count: int, lang: str = "uk"
) -> str:
    total = stats.get("total_completed", 0)
    avg = stats.get("avg_percentage", 0.0)
    best = stats.get("best_percentage", 0.0)
    last = stats.get("last_attempt")
    fav = stats.get("favorite_test")

    lines = [
        i18n.t(lang, "stats.title", name=escape_html(first_name)),
        "═" * 32,
        "",
        i18n.t(lang, "stats.tests_completed", n=total),
        i18n.t(lang, "stats.achievements_count", n=achievements_count),
    ]

    if total > 0:
        lines += [
            i18n.t(lang, "stats.avg_result", pct=f"{avg:.1f}"),
            i18n.t(lang, "stats.best_result", pct=f"{best:.1f}"),
        ]

    if fav:
        fav_name = get_test_display_name(fav["test_type"], lang)
        lines += [
            "",
            i18n.t(lang, "stats.favorite_test", name=fav_name),
            i18n.t(lang, "stats.favorite_test_count", n=fav["cnt"]),
        ]

    if last:
        last_name = get_test_display_name(last["test_type"], lang)
        last_pct = last.get("percentage", 0)
        last_label = _resolve_label(last, last["test_type"], lang)
        lines += [
            "",
            i18n.t(lang, "stats.last_test_title"),
            f"   {last_name}",
            i18n.t(lang, "stats.last_test_result", label=last_label, pct=f"{last_pct:.0f}"),
        ]

    if total == 0:
        lines += [
            "",
            i18n.t(lang, "stats.empty_state"),
            i18n.t(lang, "stats.empty_cta"),
        ]

    return "\n".join(lines)


def fmt_global_stats(stats: dict[str, Any], lang: str = "uk") -> str:
    total_users = stats.get("total_users", 0)
    total_attempts = stats.get("total_attempts", 0)
    avg_dur = stats.get("avg_duration_seconds", 0)
    popular = stats.get("popular_test")
    common_learning = stats.get("common_learning_style")
    common_personality = stats.get("common_personality")

    dur_str = fmt_duration(int(avg_dur), lang)

    lines = [
        i18n.t(lang, "global_stats.title"),
        "═" * 32,
        "",
        i18n.t(lang, "global_stats.users", n=f"{total_users:,}"),
        i18n.t(lang, "global_stats.tests_completed", n=f"{total_attempts:,}"),
    ]

    if avg_dur > 0:
        lines.append(i18n.t(lang, "global_stats.avg_time", time=dur_str))

    if popular:
        pop_name = get_test_display_name(popular["test_type"], lang)
        lines += [
            "",
            i18n.t(lang, "global_stats.popular_test_title"),
            i18n.t(lang, "global_stats.popular_test_count", name=pop_name, n=f"{popular['cnt']:,}"),
        ]

    if common_learning:
        label = _resolve_label(common_learning, "learning_style", lang)
        lines += [
            "",
            i18n.t(lang, "global_stats.common_learning_title"),
            i18n.t(lang, "global_stats.times_count", label=label, n=f"{common_learning['cnt']:,}"),
        ]

    if common_personality:
        label = _resolve_label(common_personality, "character_type", lang)
        lines += [
            "",
            i18n.t(lang, "global_stats.common_personality_title"),
            i18n.t(lang, "global_stats.times_count", label=label, n=f"{common_personality['cnt']:,}"),
        ]

    return "\n".join(lines)


def fmt_history(attempts: list[Any], lang: str = "uk") -> str:
    if not attempts:
        return i18n.t(lang, "history.empty")

    lines = [i18n.t(lang, "history.title"), "═" * 32, ""]

    for i, raw in enumerate(attempts[:10], 1):
        a = dict(raw)
        test_name = get_test_display_name(a["test_type"], lang)
        label = _resolve_label(a, a["test_type"], lang)
        pct = a.get("percentage", 0)
        dur = a.get("duration_seconds", 0)
        attempt_num = a.get("attempt_number", 1)
        mins, secs = divmod(int(dur), 60)
        dur_str = f"{mins}:{secs:02d}"
        lines.append(
            f"{i}. {test_name}\n"
            f"   🎯 {label} · {pct:.0f}% · ⏱ {dur_str} · #{attempt_num}"
        )

    return "\n".join(lines)


def fmt_about(lang: str = "uk") -> str:
    return i18n.t(lang, "about.text")


def escape_html(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
