# vcr-tui project guidance (loaded by template-owned AGENTS.md)

## What this is

`vcr-tui` — a Textual TUI plus a Click CLI for previewing VCR cassettes
(YAML) and other machine-generated files.
Python 3.11+, src layout
(`src/vcr_tui/`), packaged with the uv build backend.

## Layout

- `src/vcr_tui/cli.py` — Click CLI (`vcr-tui [dir]`, subcommands `files`,
    `keys`, `preview`, `channels`); `app.py` — the Textual `App`.
- `src/vcr_tui/config/` — TOML config: defaults, dataclass models,
    layered loader (defaults → global in platformdirs config dir → `vcr-tui.toml`
    found walking up from the start directory, `root = true` stops the walk).
- `src/vcr_tui/preview/` — the core, UI-free logic: YAML parsing/key
    extraction (`yaml_parser.py`), formatters (`json`/`yaml`/`text`/`html`/`toml`),
    and `PreviewEngine` (file discovery + extraction rules per "channel").
- `src/vcr_tui/ui/` — Textual screen and widgets; styles in
    `ui/styles/app.tcss`.
- `tests/` — mirrors the package layout; `fixtures/cassettes/` holds a sample
    cassette.
- `NEXT_STEPS.md` — current roadmap.

## Working here

Use [uv](https://docs.astral.sh/uv/):

```bash
uv sync --dev   # set up env with dev deps
uv run vcr-tui  # run the app
uv run vcr-tui files  # CLI subcommands
```

Always reach a tool through `uv run`, never through `.venv/bin/…`.

Checks (run via `uv run`):

- **ruff** — lint and format, line length 100, py311 target:
    `uv run ruff check .` and `uv run ruff format --check .`
- **ty** — type checking: `uv run ty check src tests`
- **mypy** — type checking: `uv run mypy`
- **pyright** — type checking: `uv run pyright` (not a dev dependency, so it
    must already be on `PATH`)
- **pytest** — tests, asyncio auto mode: `uv run pytest`
- **mdformat** — through the pre-commit hook, which carries the plugins:
    `prek run --all-files mdformat`

All of these must pass locally.
CI runs only `calcipy-lint lint.check`, pytest, and `ty check src`, so nothing
in CI catches a mypy, pyright, format, or mdformat failure.

`./run main` stops at its ty step: calcipy 6.0.1 runs `ty check vcr_tui tests`,
which assumes a flat layout.
Until a calcipy release resolves `src/`, run the other steps with
`./run lint.fix types.mypy types.pyright test.coverage cl.write doc.build`
plus the ty command above.
`cl.write` and `test.coverage` rewrite generated docs, so leave those changes
out of unrelated commits.

The environment is fixed while you work: there is no network, so `uv sync`,
`uv add`, and `uv run --with` cannot fetch anything, and trying leaves the
venv worse than it was.
Use what is installed and say what you would need
rather than installing it.

Keep `src/vcr_tui/preview/` free of UI imports — it is the testable core.
The TUI (`ui/`) should only consume it.
