# Contributing

## Setup

```bash
git clone https://github.com/sondero-ai/NekoDiscountDiscord.git
cd NekoDiscountDiscord
make install          # venv on Python 3.12 + runtime and dev dependencies
cp config.example.json config.json   # if you do not have one yet
printf 'DISCORD_TOKEN=<your test bot token>\n' > .env && chmod 600 .env
```

Use a dedicated test application, never the production token.

## Daily loop

```bash
make check     # ruff lint + format check + mypy + pytest, same as CI
make run       # run the bot in the foreground
make coverage  # coverage report, target >= 70% on src/
```

Before opening a PR: `make check` must be green and coverage must not drop.

## Layout rules

- Slash commands live in `src/cogs/` and stay thin: parse input, call a service,
  render an embed. No HTTP, no parsing inside a cog.
- Store integrations live in `src/api/`, one client per store, same interface
  (`fetch_deals(region, limit)` returning deal dicts).
- Cross-cutting helpers (config, logging, cache, rate limiting, i18n) live in
  `src/utils/`.
- Everything user-visible goes through `src/locales/` (`en.py`, `id.py`); do not
  hardcode user-facing strings, and use `logger` for diagnostics.
- Code, docstrings, comments and commit messages are English only.

## Commits

Conventional Commits, one logical change per commit:

```
feat(cogs): add region autocomplete to /diskon
fix(gog): parse localized price strings from the catalog API
chore(deps): bump discord.py to 2.7.1
docs(readme): document the upgrade procedure
```

## Tests

- `tests/` mirrors `src/`; pure logic (parsers, formatters, cache keys, rate
  limiter, scheduler time math) is unit tested without a Discord connection.
- Network clients are tested with recorded payloads, never live calls.
- A regression baseline for the command tree lives in
  `tools/baseline_commands.json`; refresh it intentionally with
  `tools/dump_commands.py` when commands change.

## Releases

1. Bump `version` in `pyproject.toml` (and `VERSION` in `config.json`).
2. Add a `CHANGELOG.md` entry under the new version.
3. Tag: `git tag -a vX.Y.Z -m "vX.Y.Z" && git push --tags`.
4. Deploy: see `docs/DEPLOYMENT.md` §6.
