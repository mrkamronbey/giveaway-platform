"""Public rating shown by the bot: every registered participant, page by page."""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Contest, ContestParticipant, User

PAGE_SIZE = 20
_NAME_LIMIT = 32


@dataclass
class Rating:
    rows: list[tuple[str, int]]  # name, valid referrals
    page: int
    pages: int
    total: int
    my_rank: int

    def rows_text(self) -> str:
        lines = []
        for rank, (name, count) in enumerate(self.rows, start=(self.page - 1) * PAGE_SIZE + 1):
            if len(name) > _NAME_LIMIT:
                name = name[: _NAME_LIMIT - 1] + "…"
            lines.append(f"{rank}. {name} - {count} 🪙")
        return "\n".join(lines)


async def get_rating(session: AsyncSession, contest: Contest, me: ContestParticipant, page: int = 1) -> Rating:
    """Order: more valid referrals, then earlier registration. ``page`` is clamped to the existing ones."""
    cp = ContestParticipant
    listed = and_(
        cp.contest_id == contest.id, cp.registered_at.is_not(None), cp.is_blocked.is_(False), User.is_blocked.is_(False)
    )
    ahead_of_me = or_(
        cp.valid_referrals_count > me.valid_referrals_count,
        and_(
            cp.valid_referrals_count == me.valid_referrals_count,
            or_(cp.registered_at < me.registered_at, and_(cp.registered_at == me.registered_at, cp.id < me.id)),
        ),
    )
    total, ahead = (
        await session.execute(
            select(func.count(), func.count().filter(ahead_of_me)).select_from(cp).join(User, User.id == cp.user_id).where(listed)
        )
    ).one()
    pages = max((total + PAGE_SIZE - 1) // PAGE_SIZE, 1)
    page = min(max(page, 1), pages)
    rows = (
        await session.execute(
            select(cp.full_name, User.first_name, cp.valid_referrals_count)
            .join(User, User.id == cp.user_id)
            .where(listed)
            .order_by(cp.valid_referrals_count.desc(), cp.registered_at, cp.id)
            .offset((page - 1) * PAGE_SIZE)
            .limit(PAGE_SIZE)
        )
    ).all()
    return Rating([(full or first or "—", n) for full, first, n in rows], page, pages, int(total), int(ahead) + 1)
