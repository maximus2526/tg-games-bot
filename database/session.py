from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy import text

from config import DATABASE_URL
from database.models import Base

engine = create_async_engine(DATABASE_URL, echo=False, future=True)

SessionLocal = async_sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False
)


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # Check if game_mode column exists before adding it (SQLite)
        try:
            result = await conn.execute(text("PRAGMA table_info(rooms)"))
            columns = result.fetchall()
            if not any(col[1] == 'game_mode' for col in columns):
                await conn.execute(text("ALTER TABLE rooms ADD COLUMN game_mode VARCHAR(30) DEFAULT 'memologia'"))
        except OperationalError:
            # Table might not exist yet or other DB error - metadata.create_all handles it
            pass