# Driftly

Fixture-based regression checks for agent-fabric gateway behavior.

This repository contains the TypeScript and Python implementations for the Driftly primitive. The shared repository keeps the public contract, fixtures, and release history aligned across both languages.

## Packages

- npm: `driftly`
- PyPI: `driftly`

## Install

```sh
npm install driftly
pip install driftly
```

## Layout

- `ts/` - TypeScript implementation and npm package.
- `py/` - Python implementation and PyPI package.
- `fixtures/` - Shared conformance and parity fixtures when the primitive needs them.

## Development

Run TypeScript checks from `ts/`:

```sh
pnpm verify
```

Run Python checks from `py/`:

```sh
uv sync --dev
uv run --with ruff ruff check .
uv run --with ruff ruff format --check .
uv run --with ty ty check
uv run --with pytest --with pytest-asyncio python -m pytest
```

## License

MIT
