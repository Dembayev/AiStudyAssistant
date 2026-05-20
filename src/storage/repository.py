"""High-level data-access helpers used by the bot/pipeline."""
from __future__ import annotations

from typing import Optional

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.storage.models import Interaction, User


async def get_or_create_user(
    session: AsyncSession,
    *,
    telegram_id: int,
    username: Optional[str] = None,
    first_name: Optional[str] = None,
    language: str = "ru",
) -> User:
    """Idempotent upsert by telegram_id."""
    stmt = select(User).where(User.telegram_id == telegram_id)
    result = await session.execute(stmt)
    user = result.scalar_one_or_none()
    if user is None:
        user = User(
            telegram_id=telegram_id,
            username=username,
            first_name=first_name,
            language=language,
        )
        session.add(user)
        await session.flush()
    else:
        # keep profile fields fresh
        changed = False
        if username and user.username != username:
            user.username = username
            changed = True
        if first_name and user.first_name != first_name:
            user.first_name = first_name
            changed = True
        if changed:
            await session.flush()
    return user


async def add_interaction(
    session: AsyncSession,
    *,
    user_id: int,
    role: str,
    content: str,
    intent: Optional[str] = None,
    subject: Optional[str] = None,
    mode: Optional[str] = None,
) -> Interaction:
    interaction = Interaction(
        user_id=user_id,
        role=role,
        content=content,
        intent=intent,
        subject=subject,
        mode=mode,
    )
    session.add(interaction)
    await session.flush()
    return interaction


async def recent_history(
    session: AsyncSession, *, user_id: int, limit: int = 20
) -> list[Interaction]:
    """Last N interactions in chronological order (oldest first).

    Orders by (created_at DESC, id DESC) and reverses — `id` as tiebreaker
    is critical: SQLite `CURRENT_TIMESTAMP` has only second precision, so
    several rows inserted in the same second would otherwise be returned
    in arbitrary order.
    """
    stmt = (
        select(Interaction)
        .where(Interaction.user_id == user_id)
        .order_by(desc(Interaction.created_at), desc(Interaction.id))
        .limit(limit)
    )
    result = await session.execute(stmt)
    rows = list(result.scalars().all())
    rows.reverse()
    return rows


async def clear_history(session: AsyncSession, *, user_id: int) -> int:
    """Delete all interactions for the user. Returns rows deleted."""
    from sqlalchemy import delete

    stmt = delete(Interaction).where(Interaction.user_id == user_id)
    result = await session.execute(stmt)
    return result.rowcount or 0
