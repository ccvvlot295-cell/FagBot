from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Required env vars for Settings() to load without a real .env file in CI
os.environ.setdefault("BOT_TOKEN", "test-token-not-real")
