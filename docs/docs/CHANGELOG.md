## Unreleased

### Feat

- **ui**: step channels in both directions with [ and ]
- **ui**: add ? key help and escape back-out to the file list
- **ui**: copy the preview or file path with y
- **ui**: add vim j/k/g/G navigation to every list
- **ui**: show load errors and empty states and give the key list more height
- **ui**: show cassette changes since HEAD with `d`
- **diff**: compare cassettes with a git ref interaction by interaction
- **ui**: open the suite audit with `a`
- **audit**: summarize every cassette and flag what needs review
- **ui**: open cassettes as an interaction list with request/response detail
- **preview**: parse cassettes into HTTP interactions with decoded bodies
- **config**: add a json channel so a generated file previews like a cassette
- **ui**: name the reload binding Rescan
- **ui**: aim the / filter at the focused pane
- **ui**: cycle the active channel with c
- **ui**: filter the file list with /
- **ui**: discover files off the UI thread and reload with r
- initialize Python implementation

### Fix

- **deps**: raise locked packages past open Dependabot advisories and bump doneram to v3.2.2
- point the API reference and import check at the real package
- satisfy mypy, pyright, and ty on source and tests
- **ui**: mask likely secrets in copied previews
- **cli**: run subcommands without a directory argument
- **preview**: report unreadable cassettes and configs instead of crashing
- **preview**: expand embedded JSON in every YAML render, not just file previews
- **preview**: expand embedded JSON so a file preview is readable
- **config**: let a local channel override the global definition
- **ui**: show the files, the metadata, and the layout at a narrow width
- **preview**: stop the yaml and toml formatters mangling non-table content
- **deps**: bump click to 8.3.3 for PYSEC-2026-2132
- **deps**: bump pygments to 2.20.0 for ReDoS advisory
- **deps**: bump pytest to 9.0.3 for tmpdir handling advisory
- resolve ruff and mypy strict failures

### Refactor

- adopt the full ruff rule set across the package
- **engine**: drop the no-op path normalization

### Perf

- **engine**: walk the tree once instead of once per glob pattern
