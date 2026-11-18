# Backend Structure

```text
backend/
├── alembic/
│   ├── versions/          # Database migration scripts
│   ├── env.py             # Alembic migration environment
│   ├── README             # Alembic notes
│   └── script.py.mako     # Migration file template
├── app/
│   ├── database.py        # Database settings, engine, and sessions
│   └── main.py            # FastAPI application
├── .env.example           # Example environment variables
├── alembic.ini            # Alembic configuration
├── main.py                # Application entry point
├── pyproject.toml         # Python project and dependency configuration
├── README.md              # Backend documentation
├── STRUCTURE.md           # This folder structure document
├── test_db.py             # Database connection check
└── uv.lock                # Locked dependency versions
```

`.env` and `.venv/` are local environment files and are not included in the shareable tree. Do not share `.env`; use `.env.example` as the template. Python cache folders such as `__pycache__/` are generated automatically and are omitted.
