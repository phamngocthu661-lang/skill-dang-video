"""Legacy imports. Browser input is implemented only in human_actions."""

from human_actions import (
    ACTIVE_EDITOR,
    Editor,
    KeyboardError,
    KeyboardSession,
    canonical,
    character_events,
    normalize_lines,
)

__all__ = [
    "ACTIVE_EDITOR",
    "Editor",
    "KeyboardError",
    "KeyboardSession",
    "canonical",
    "character_events",
    "normalize_lines",
]
