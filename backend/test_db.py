import asyncio
from sqlalchemy import text
from app.database import engine


async def test_connection():
    async with engine.connect() as connection:
        result = await connection.execute(text("SELECT version()"))
        print(result.scalar())

    await engine.dispose()


asyncio.run(test_connection())