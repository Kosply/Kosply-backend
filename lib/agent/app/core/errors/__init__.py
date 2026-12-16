"""
@title Error hierarchy package
@notice One place for agent failures and their HTTP mapping.
"""

from .errors import (
    AgentError,
    ApprovalRequired,
    MemoryError,
    ModelError,
    ModelTimeout,
    ServerBusy,
    ToolError,
    register_exception_handlers,
)

__all__ = [
    "AgentError",
    "ApprovalRequired",
    "MemoryError",
    "ModelError",
    "ModelTimeout",
    "ServerBusy",
    "ToolError",
    "register_exception_handlers",
]
