"""Human-in-the-loop approval for actions that change state."""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from support_agent.messages import ToolCall

Decision = Literal["approve", "deny", "unclear"]

APPROVE_WORDS = (
    "yes", "yep", "yeah", "ok", "okay", "sure", "confirm", "confirmed",
    "approve", "approved", "go ahead", "proceed",
)
DENY_WORDS = (
    "no", "nope", "nah", "cancel", "stop", "don't", "do not",
    "reject", "decline", "abort", "never mind", "nevermind",
)

_APPROVE_PATTERN = re.compile(
    r"\b(?:" + "|".join(re.escape(word) for word in APPROVE_WORDS) + r")\b",
    re.IGNORECASE,
)
_DENY_PATTERN = re.compile(
    r"\b(?:" + "|".join(re.escape(word) for word in DENY_WORDS) + r")\b",
    re.IGNORECASE,
)


def parse_decision(text: str) -> Decision:
    """Interpret the student's reply to an approval question.

    Matches whole words/phrases only, and any refusal signal overrides approval.
    """
    stripped = text.strip()
    if not stripped:
        return "unclear"
    if _DENY_PATTERN.search(stripped):
        return "deny"
    if _APPROVE_PATTERN.search(stripped):
        return "approve"
    return "unclear"


@dataclass
class PendingAction:
    call_id: str
    tool: str
    arguments: dict[str, Any]
    summary: str
    action_id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])
    created_at: str = field(default_factory=lambda: datetime.now(UTC).isoformat())

    @classmethod
    def from_call(cls, call: ToolCall, summary: str) -> PendingAction:
        return cls(
            call_id=call.id,
            tool=call.name,
            arguments=deepcopy(call.arguments),
            summary=summary,
        )

    @property
    def fingerprint(self) -> str:
        canonical = json.dumps({"tool": self.tool, "arguments": self.arguments}, sort_keys=True)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def to_call(self) -> ToolCall:
        return ToolCall(self.call_id, self.tool, deepcopy(self.arguments))

    def snapshot(self) -> PendingAction:
        """Return an isolated copy so callers cannot mutate the stored action."""
        return PendingAction(
            call_id=self.call_id,
            tool=self.tool,
            arguments=deepcopy(self.arguments),
            summary=self.summary,
            action_id=self.action_id,
            created_at=self.created_at,
        )


def describe_action(tool: str, arguments: dict[str, Any]) -> str:
    if tool == "create_ticket":
        category = arguments.get("category", "support")
        department = arguments.get("department", "the relevant office")
        article = "an" if str(category)[:1].lower() in "aeiou" else "a"
        summary = arguments.get("summary", "")
        return f'raise {article} {category} ticket for {department}: "{summary}"'
    if tool == "request_leave":
        return (
            f"submit a leave request from {arguments.get('from_date')} to "
            f"{arguments.get('to_date')} (reason: {arguments.get('reason', '')})"
        )
    if tool == "request_bonafide_certificate":
        return f"request a bonafide certificate for: {arguments.get('purpose', '')}"
    return f"run {tool} with {json.dumps(arguments)}"


def approval_question(action: PendingAction) -> str:
    return f"Before I continue: shall I {action.summary}? Please reply yes or no."


class ApprovalGate:
    """Requires explicit single-use approval for every state-changing action."""

    def __init__(self) -> None:
        self._consumed_action_ids: set[str] = set()

    def needs_approval(self, call: ToolCall, requires_approval: bool) -> bool:
        return bool(requires_approval)

    def record_approval(self, action: PendingAction) -> None:
        self._consumed_action_ids.add(action.action_id)
