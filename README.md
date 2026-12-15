# env-lint

Zero-dependency Python CLI and library to parse `.env` files cleanly and catch:

- Syntax errors (`MISSING_EQUALS`, `INVALID_KEY`, `UNCLOSED_QUOTE`, `TRAILING_CHARACTERS`)
- Duplicate keys (`DUPLICATE_KEY`) and empty assignments (`EMPTY_VALUE`)
- Schema drift against `.env.example` (`MISSING_FROM_ENV`, `UNDOCUMENTED_KEY`)
- Accidental leaked credentials (`POTENTIAL_SECRET_LEAK`)

## Usage

```bash
pip install -e .
env-lint .env --example .env.example --strict
env-lint .env --json
```

## Development

```bash
ruff check src tests
pytest -q
```
