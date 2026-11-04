"""Entry point for the NekoDiscount Discord bot."""

import os
import sys

from dotenv import load_dotenv

# Add the project root to the path so package imports work when run directly
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.config.paths import ENV_FILE, ensure_data_dir, migrate_legacy_files  # noqa: E402

# Explicit path: the bot must load its token whatever the working directory is.
load_dotenv(ENV_FILE)

from src.utils.logger import logger, setup_logger  # noqa: E402


def main() -> None:
    """Prepare the data directory, then hand control to the bot runner."""
    setup_logger()
    logger.info(f"📁 Data directory: {ensure_data_dir()}")

    for entry in migrate_legacy_files():
        if entry["action"] == "migrated":
            logger.info(f"📦 Migrated {entry['file']} into the data directory (backup: {entry['backup']})")
        elif entry["action"] == "kept_existing":
            logger.warning(
                f"⚠️ {entry['file']} exists in both the data directory and the working directory; kept the data copy"
            )
        else:
            logger.error(f"❌ Could not migrate {entry['file']}; the working copy is still in place")

    # Imported here on purpose: importing the bot reads the config files, which must
    # already live in the data directory.
    from src.bot import run_bot

    run_bot()


if __name__ == "__main__":
    main()
