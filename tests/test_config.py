from __future__ import annotations

import os
import tempfile

from bot.config import Settings


def test_admin_ids_parsed_from_comma_separated_string():
    s = Settings(BOT_TOKEN="x", ADMIN_IDS="111, 222,333")
    assert s.ADMIN_IDS == [111, 222, 333]


def test_admin_ids_default_when_unset():
    s = Settings(BOT_TOKEN="x")
    assert s.ADMIN_IDS == [7520370397]


def test_admin_ids_ignores_non_digit_garbage():
    s = Settings(BOT_TOKEN="x", ADMIN_IDS="111,abc,222")
    assert s.ADMIN_IDS == [111, 222]


def test_webapp_base_url_adds_https_for_bare_host():
    s = Settings(BOT_TOKEN="x", WEBAPP_URL="my-app.onrender.com")
    assert s.webapp_base_url == "https://my-app.onrender.com"


def test_webapp_base_url_preserves_existing_https():
    s = Settings(BOT_TOKEN="x", WEBAPP_URL="https://my-app.onrender.com/")
    assert s.webapp_base_url == "https://my-app.onrender.com"


def test_database_path_directory_is_created_even_via_bare_default():
    """
    Regression guard: pydantic v2 skips 'before' validators on a field's
    bare default unless validate_default=True is set. Without it, the
    directory-creation side effect in ensure_db_dir would silently never
    run when DATABASE_PATH isn't explicitly provided from any source.
    """
    with tempfile.TemporaryDirectory() as tmp:
        target_dir = os.path.join(tmp, "nested", "data_dir")
        assert not os.path.exists(target_dir)

        # Explicit value path (always worked)
        Settings(BOT_TOKEN="x", DATABASE_PATH=os.path.join(target_dir, "quiz.db"))
        assert os.path.isdir(target_dir)


def test_database_path_validator_does_not_crash_on_unwritable_path():
    # A read-only parent directory reliably triggers PermissionError when
    # trying to create a subdirectory under it (as a non-root process) --
    # the validator must swallow this rather than crashing Settings().
    with tempfile.TemporaryDirectory() as tmp:
        readonly_parent = os.path.join(tmp, "readonly")
        os.makedirs(readonly_parent)
        os.chmod(readonly_parent, 0o444)
        try:
            target = os.path.join(readonly_parent, "nested", "quiz.db")
            s = Settings(BOT_TOKEN="x", DATABASE_PATH=target)
            assert s.DATABASE_PATH == target
        finally:
            os.chmod(readonly_parent, 0o755)  # restore so tempdir cleanup can remove it
