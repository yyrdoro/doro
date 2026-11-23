from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import Wallet


async def get_by_user_id(db: AsyncSession, user_id: int) -> Wallet | None:
    return await db.scalar(select(Wallet).where(Wallet.user_id == user_id))
