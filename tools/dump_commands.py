"""Dump every registered application command (name + params) as JSON.

Used as a regression baseline before/after refactors: run it, keep the output,
re-run after the change and diff.

Usage:
    DISCORD_TOKEN=dummy.invalid.token .venv/bin/python tools/dump_commands.py
"""

import asyncio
import json
import logging
import os
import sys
from pathlib import Path

os.environ.setdefault("DISCORD_TOKEN", "dummy.invalid.token")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import discord  # noqa: E402
from discord.ext import commands  # noqa: E402


def build_bot() -> commands.Bot:
    """Create a bare bot with the same intents the app uses."""
    intents = discord.Intents.default()
    intents.message_content = True
    return commands.Bot(command_prefix="!", intents=intents)


def redirect_logs_to_stderr() -> None:
    """Bind the app's console log handler to stderr so stdout stays valid JSON.

    ``src.utils.logger`` attaches its console handler to the ``sys.stdout`` it
    sees at import time, so the import is performed while ``sys.stdout`` points
    at stderr.
    """
    import importlib

    real_stdout = sys.stdout
    sys.stdout = sys.stderr
    try:
        logger_module = importlib.import_module("src.utils.logger")
    finally:
        sys.stdout = real_stdout

    for handler in logger_module.logger.handlers:
        if isinstance(handler, logging.StreamHandler) and not isinstance(handler, logging.FileHandler):
            handler.setStream(sys.stderr)


def cancel_pending_tasks(loop: asyncio.AbstractEventLoop) -> None:
    """Cancel background loops started by cogs so the loop can close cleanly."""
    pending = [task for task in asyncio.all_tasks(loop) if not task.done()]
    for task in pending:
        task.cancel()
    if pending:
        loop.run_until_complete(asyncio.gather(*pending, return_exceptions=True))


def dump() -> dict:
    """Load every cog and record the command tree."""
    redirect_logs_to_stderr()
    from src.bot import NekoBot  # imported for side-effect-free construction

    bot = NekoBot(command_prefix="!", intents=discord.Intents.default())
    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(bot.load_cogs())
        commands_list = []
        for cmd in bot.tree.get_commands():
            params = []
            for p in getattr(cmd, "parameters", []):
                param = {
                    "name": p.name,
                    "required": p.required,
                    "type": str(getattr(p.type, "name", p.type)),
                }
                # Choices are part of the user-visible surface: record them so a renamed or
                # dropped option shows up in the diff.
                choices = getattr(p, "choices", None)
                if choices:
                    param["choices"] = [{"name": c.name, "value": str(c.value)} for c in choices]
                params.append(param)
            commands_list.append({"name": cmd.name, "description": cmd.description, "parameters": params})
    finally:
        cancel_pending_tasks(loop)
        loop.close()

    commands_list.sort(key=lambda c: c["name"])
    return {"count": len(commands_list), "commands": commands_list}


if __name__ == "__main__":
    print(json.dumps(dump(), indent=1, ensure_ascii=False))
