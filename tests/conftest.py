"""Allow offline unit tests to import settings without production secrets."""

import os

os.environ.setdefault("BOT_TOKEN", "123456789:AAaaBBbbCCccDDddEEeeFFffGGggHHhhIIi")
