"""Errors a tool can raise. The executor turns them into structured tool results."""

from __future__ import annotations


class ToolError(Exception):
    code = "TOOL_ERROR"
    retryable = False


class InvalidArguments(ToolError):
    code = "INVALID_ARGUMENTS"


class AccessDenied(ToolError):
    code = "ACCESS_DENIED"


class NotFound(ToolError):
    code = "NOT_FOUND"


class TransientToolError(ToolError):
    """A failure that may succeed if tried again, such as a busy upstream system."""

    code = "TOOL_UNAVAILABLE"
    retryable = True


class ToolTimeout(TransientToolError):
    code = "TOOL_TIMEOUT"
