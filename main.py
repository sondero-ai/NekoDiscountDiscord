"""Entry point for the NekoDiscount Discord bot."""

import os
import sys

from dotenv import load_dotenv

# Load environment variables before importing modules that read them
load_dotenv()

# Add the project root to the path so package imports work when run directly
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.bot import run_bot  # noqa: E402
from src.utils.logger import setup_logger  # noqa: E402


def main() -> None:
    """Configure logging and hand control to the bot runner."""
    setup_logger()
    run_bot()


if __name__ == "__main__":
    main()
