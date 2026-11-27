"""Registration steps.

The registration state machine is persisted in the database
(``contest_participants.step``) instead of in-memory FSM storage, so a bot
restart or a redeploy never loses a user's progress and the same user can be
at different steps in different contests.
"""
from app.services.rules import StepName

STEP_ORDER = [StepName.SUBSCRIBE, StepName.FULL_NAME, StepName.PHONE, StepName.DONE]

__all__ = ["StepName", "STEP_ORDER"]
