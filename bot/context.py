"""Per-update helpers: rendered texts for the current contest/participant."""
from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Contest, ContestParticipant, User
from app.services import message_service
from app.services.referral_service import build_variables
from app.services.templating import render_template


@dataclass
class Ctx:
    contest: Contest | None
    texts: dict[str, str]
    variables: dict[str, object] = field(default_factory=dict)

    def t(self, key: str, **extra: object) -> str:
        return render_template(self.texts.get(key, key), {**self.variables, **extra})

    def raw(self, key: str) -> str:
        """Rendered without HTML escaping — for button labels (not parsed as HTML)."""
        return render_template(self.texts.get(key, key), self.variables, escape=False)


async def make_ctx(
    session: AsyncSession,
    contest: Contest | None,
    participant: ContestParticipant | None = None,
    user: User | None = None,
) -> Ctx:
    language = contest.language if contest else "uz"
    texts = await message_service.load_messages(session, contest.id if contest else None, language)
    variables: dict[str, object] = {}
    if contest is not None:
        variables = await build_variables(
            session, contest, participant, user, (texts.get("eligible_yes", "✅"), texts.get("eligible_no", "⏳"))
        )
    elif user is not None:
        variables = {"first_name": user.first_name or ""}
    # Values used in plain-text button labels must not be HTML-escaped later.
    return Ctx(contest=contest, texts=texts, variables=variables)
