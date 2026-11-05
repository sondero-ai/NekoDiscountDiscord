# Contributing

## Setup

```bash
git clone git@github.com:sondero-ai/NekoDiscountDiscord.git
cd NekoDiscountDiscord
make install          # uv venv with Python 3.12 + runtime and dev dependencies
cp .env.example .env  # then put DISCORD_TOKEN in it
make check            # ruff + mypy + pytest, the same gate CI runs
```

Python 3.12 is required: the pinned build of the analysis extras does not build on 3.13+.
The runtime itself needs neither `pandas` nor `openpyxl` any more — they are in the `dev`
extra.

## Rules that keep this codebase workable

1. **One parser per store.** Steam, Epic and GOG payloads are parsed only in
   `src/api/{steam,epic,gog}_client.py`. Nothing else may read a store's JSON. A second
   implementation is how the pipeline ended up with two free-game rules that disagreed.
2. **Cogs wire, services decide.** A cog validates arguments and renders; validation and
   persistence for settings belong in `src/services/user_preferences.py`, store logic in
   `src/services/`, Discord presentation in `src/ui/`. Static copy goes in `src/content/`.
3. **No module over 350 lines.** When a file crosses it, split by responsibility, not by
   line number: state/loop, sending, formatting.
4. **Log events are snake_case, no emoji, one line per outcome.** Use
   `log_event(logger, "cache_miss", key=key)` — greppability is the only reason the
   format exists. User-facing emoji stay in the strings that go to Discord.
5. **Errors carry their class.** Store clients raise `StoreError` /
   `StoreRateLimited` / `StoreSchemaChanged`; the pipeline catches per store, logs
   `<store>_fetch_failed` and returns the partial result. No blanket `except Exception`
   in a client or a cog.
6. **Credentials never leave `.env`.** Do not add a config key that holds a secret, do not
   echo one in a command reply, and remember `/reload_config` masks values by key name.
7. **Never change a slash command name, description or parameter** without regenerating
   the baseline (below); the bot's users see those strings.

## Tests

```bash
make test        # pytest
make coverage    # pytest with coverage report
```

Two suites act as gates, do not weaken them:

- `tests/test_store_golden.py` replays recorded Steam/Epic/GOG payloads in
  `tests/fixtures/` through clients → pipeline → filters and compares byte-for-byte with
  `tests/fixtures/expected_deals.json`.

  ```bash
  python tools/update_store_golden.py          # regenerate after an intentional change
  python tools/update_store_golden.py --check  # exit 1 when the fixture is stale
  ```

  Review the diff before committing: a change here means user-visible output changed.

- `tools/dump_commands.py` prints the slash command tree without connecting to Discord;
  comparing it against `tools/baseline_commands.json` (39 commands, same order, including each
  parameter's choice list) catches accidental renames and dropped options.

`tests/conftest.py` points `NEKO_DATA_DIR` at a per-test `tmp_path`, so tests never touch
`data/`. Test names follow `test_cogs_<cog>.py` so a module rename shows up in the diff.

## Style

`ruff` and `mypy` are configured in `pyproject.toml`; `make check` must pass. Type
annotations are required on new public functions. Comments explain *why* a non-obvious
decision was made (see the region-change cache clear in `user_preferences.py`), not what
the next line does.

## Commits and releases

Conventional prefixes (`fix:`, `feat:`, `refactor:`, `test:`, `docs:`, `perf:`) with the
reasoning in the body, changelog entry under `## [Unreleased]`, and a version bump in
`pyproject.toml` + `VERSION` (config) for releases. Operational changes must state what was
restarted and what the journal showed.