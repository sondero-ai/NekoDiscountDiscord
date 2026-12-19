#!/usr/bin/env python3
"""Empty the deal cache (data/deals_cache.sqlite3).

Every key is dropped, so the next listing rescans the stores instead of serving a cached
result. Safe to run while the bot is up: the cache is SQLite and each call opens its own
connection.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.services.cache import deal_cache  # noqa: E402
from src.utils.logger import logger  # noqa: E402


def main() -> int:
    """Drop every cached listing and report how many entries went away."""
    removed = deal_cache.clear_all()
    logger.info(f"Cleared {removed} cache entries from {deal_cache.db_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
