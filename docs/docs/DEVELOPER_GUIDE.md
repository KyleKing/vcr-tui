# Developer Notes

## Local Development

```sh
git clone https://github.com/kyleking/vcr-tui.git
cd vcr-tui
uv sync --all-extras

# See the available tasks
uv run calcipy
# Or use the local `run` file, which can extend calcipy
./run

# Run the default task list (lint, auto-format, test coverage, etc.)
./run main

# Make code changes and run specific tasks as needed:
./run lint.fix test
```

Write `docs/docs/CODE_TAG_SUMMARY.md` (gitignored, built by the docs workflow) with `./run tags`.

### Maintenance

Upgrade dependencies with:

```sh
uv lock --upgrade
uv sync --all-extras
```

## Publishing

A pushed tag triggers a GitHub Actions publish to PyPI through Trusted Publishing.

```sh
./run release              # bump the version, tag, and push (the tag triggers the publish)
./run release --suffix=rc  # For pre-releases
```

### Initial Setup

One-time setup to enable PyPI Trusted Publishing:

**Configure GitHub Environments**

Repository Settings → Environments:
- Create `testpypi` environment (no protection rules)
- Create `pypi` environment with "Required reviewers" enabled

**Register Trusted Publishers**

PyPI: https://pypi.org/manage/project/vcr_tui/settings/publishing/
- Owner: `kyleking`
- Repository: `vcr-tui`
- Workflow: `publish.yml`
- Environment: `pypi`
    - Or environment `testpypi` (for [TestPyPI](https://test.pypi.org/manage/account/publishing))

### Manual Publishing

To publish by hand:

```sh
export UV_PUBLISH_TOKEN=pypi-...
uv build
uv publish
```

## Current Status

<!-- {cts} COVERAGE -->

<!-- {cte} -->
