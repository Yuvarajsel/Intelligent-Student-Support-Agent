"""Decide which student record a tool may act on."""

from __future__ import annotations

from typing import TYPE_CHECKING

from support_agent.tools.errors import AccessDenied

if TYPE_CHECKING:
    from support_agent.tools.registry import ToolContext


def resolve_student_id(ctx: ToolContext, requested_id: str | None = None) -> str:
    """Return the id of the student record a tool should read.

    Tools accept an optional ``student_id`` argument so the model can be explicit
    about whose record it means. When it is omitted, empty, or matches the
    signed-in student (ignoring case and surrounding spaces), the signed-in
    student is returned. Any other id is refused with ``AccessDenied``.
    """
    signed_in = ctx.student_id.strip().upper()
    cleaned = (requested_id or "").strip().upper()
    if not cleaned or cleaned == signed_in:
        return signed_in
    if ctx.trace is not None:
        ctx.trace.event(
            "guardrail",
            rule="student_isolation",
            action="denied",
            reason="requested_id does not match signed-in student",
        )
    raise AccessDenied("You can only access your own student records.")
