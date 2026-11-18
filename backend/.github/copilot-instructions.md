# Project rules
- Python 3.12, FastAPI, fully async. SQLAlchemy 2.0 async + asyncpg + PostgreSQL.
- Feature-based structure under app/features/<feature>/ (models, schemas, repository, service, router, tests).
- Layering: router -> service -> repository. No DB access in routers, no HTTP concerns in services.
- Full type hints. Pydantic v2 schemas. Never return ORM models or password hashes in responses.
- Config via pydantic-settings from env vars. Never hardcode secrets.
- Raise domain exceptions in services; map them to HTTPException in routers or exception handlers.
- Use dependency injection (Depends) for DB sessions and the current user.
- Use Alembic for schema changes. Write pytest + pytest-asyncio + httpx tests for every feature.
- Add concise docstrings. Do not add features I did not ask for.