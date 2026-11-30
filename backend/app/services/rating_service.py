"""Public rating shown by the bot."""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import and_, false, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Contest, ContestParticipant, User

TOP_SIZE = 20
_NAME_LIMIT = 32
_MEDALS = {1: "🥇", 2: "🥈", 3: "🥉"}


@dataclass
class Rating:
    top: list[tuple[int, str, int]]  # participant id, name, valid referrals
    my_rank: int
    total: int

    def rows_text(self, me: int) -> str:
        if not self.top:
            return "Hozircha shartni hech kim bajarmadi. Birinchi bo'ling!"
        lines = []
        for rank, (pid, name, count) in enumerate(self.top, start=1):
            if len(name) > _NAME_LIMIT:
                name = name[: _NAME_LIMIT - 1] + "…"
            lines.append(f"{_MEDALS.get(rank, f'{rank}.')} {name} — {count} ta" + (" 👈 Siz" if pid == me else ""))
        return "\n".join(lines)


async def get_rating(session: AsyncSession, contest: Contest, me: ContestParticipant) -> Rating:
    """Order: condition met first, then more referrals, then earlier registration."""
    cp = ContestParticipant
    listed = and_(
        cp.contest_id == contest.id, cp.registered_at.is_not(None), cp.is_blocked.is_(False), User.is_blocked.is_(False)
    )
    top = (
        await session.execute(
            select(cp.id, cp.full_name, User.first_name, cp.valid_referrals_count)
            .join(User, User.id == cp.user_id)
            .where(listed, cp.is_eligible.is_(True))
            .order_by(cp.valid_referrals_count.desc(), cp.registered_at, cp.id)
            .limit(TOP_SIZE)
        )
    ).all()
    better = or_(
        cp.is_eligible.is_(True) if not me.is_eligible else false(),
        and_(
            cp.is_eligible.is_(me.is_eligible),
            or_(
                cp.valid_referrals_count > me.valid_referrals_count,
                and_(
                    cp.valid_referrals_count == me.valid_referrals_count,
                    or_(cp.registered_at < me.registered_at, and_(cp.registered_at == me.registered_at, cp.id < me.id)),
                ),
            ),
        ),
    )
    total, ahead = (
        await session.execute(
            select(func.count(), func.count().filter(better)).select_from(cp).join(User, User.id == cp.user_id).where(listed)
        )
    ).one()
    return Rating([(pid, full or first or "—", n) for pid, full, first, n in top], int(ahead) + 1, int(total))
