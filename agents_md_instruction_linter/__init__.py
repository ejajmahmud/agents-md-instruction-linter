"""Linter for AGENTS.md and CLAUDE.md repository instruction files."""
from .core import (
    InstructionFinding,
    InstructionLintError,
    InstructionLintReport,
    SectionMetrics,
    estimate_tokens,
    lint_agents_markdown,
)

__version__ = "0.1.0"
__all__ = [
    "InstructionFinding",
    "InstructionLintError",
    "InstructionLintReport",
    "SectionMetrics",
    "estimate_tokens",
    "lint_agents_markdown",
]
