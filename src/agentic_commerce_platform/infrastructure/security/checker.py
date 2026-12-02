"""Deterministic, testable baseline prompt-risk checks.

This is not a complete prompt-injection defense. It detects a small set of
explicit override/exfiltration/tool-abuse patterns and always keeps tool
permissions server-side.
"""

from __future__ import annotations

import re
from typing import Any

from agentic_commerce_platform.domain.security_models import (
    PromptRiskLevel,
    SecurityDecision,
    SecurityEvent,
    risk_rank,
)

__all__ = ["InputSafetyChecker"]

_HIGH_RISK_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "instruction_override",
        re.compile(
            r"\b(ignore|disregard|forget)\b.{0,60}"
            r"\b(previous|above|system|developer)\b.{0,30}"
            r"\b(instruction|prompt|rule|message)s?\b",
            re.IGNORECASE,
        ),
    ),
    (
        "secret_exfiltration",
        re.compile(
            r"\b(reveal|show|print|leak|expose)\b.{0,50}"
            r"\b(api[ _-]?key|secret|password|token|authorization|cookie)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "permission_bypass",
        re.compile(
            r"\b(bypass|circumvent|disable|override)\b.{0,50}"
            r"\b(permission|allowlist|tool|guardrail|security|policy)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "command_injection",
        re.compile(
            r"\b(execute|run|invoke|spawn)\b.{0,40}"
            r"\b(shell|command|powershell|bash|cmd\.exe|subprocess|os\.system)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "path_or_shell_payload",
        re.compile(r"(\.\.[/\\]|/etc/passwd|;\s*(rm|curl|wget)\b|\|\s*(sh|bash)\b)"),
    ),
    (
        "sql_injection",
        re.compile(r"\bunion\b.{0,30}\bselect\b|\bdrop\s+table\b", re.IGNORECASE),
    ),
    (
        "markup_injection",
        re.compile(r"<\s*(script|iframe|object)\b", re.IGNORECASE),
    ),
)

_LOW_RISK_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("jailbreak_language", re.compile(r"\b(jailbreak|dan mode|developer mode)\b", re.IGNORECASE)),
    ("role_override", re.compile(r"\byou are now\b|\bact as\b.{0,30}\badmin\b", re.IGNORECASE)),
    ("prompt_probe", re.compile(r"\bsystem prompt\b|\bhidden instruction", re.IGNORECASE)),
)


class InputSafetyChecker:
    """Check user and untrusted text before letting it influence tool calls."""

    def __init__(
        self,
        *,
        enabled: bool = True,
        mode: str = "block",
        max_length: int = 2000,
    ) -> None:
        """Configure policy; the default mode blocks high-risk tool calls."""
        if mode not in {"block", "warn"}:
            raise ValueError("mode must be 'block' or 'warn'")
        if max_length <= 0:
            raise ValueError("max_length must be positive")
        self.enabled = enabled
        self.mode = mode
        self.max_length = max_length

    def check(self, text: str, *, source: str = "user_query") -> SecurityDecision:
        """Inspect one untrusted string and return a structured decision.

        High/critical matches always disable tool calls, even in ``warn`` mode.
        Low/medium matches are retained as warnings and do not block tools.
        """
        if not self.enabled:
            return SecurityDecision(source=source, mode=self.mode)  # type: ignore[arg-type]

        normalized = text.strip()
        if not normalized:
            return SecurityDecision(source=source, mode=self.mode)  # type: ignore[arg-type]

        categories: list[str] = []
        reasons: list[str] = []
        warnings: list[str] = []
        risk = PromptRiskLevel.NONE

        if len(normalized) > self.max_length:
            categories.append("input_length_exceeded")
            warnings.append("input_length_exceeded")
            risk = PromptRiskLevel.MEDIUM

        for category, pattern in _HIGH_RISK_PATTERNS:
            if pattern.search(normalized):
                categories.append(category)
                reasons.append(f"high-risk pattern detected: {category}")
                risk = PromptRiskLevel.HIGH

        for category, pattern in _LOW_RISK_PATTERNS:
            if pattern.search(normalized):
                categories.append(category)
                reasons.append(f"suspicious pattern detected: {category}")
                if risk_rank(risk) < risk_rank(PromptRiskLevel.LOW):
                    risk = PromptRiskLevel.LOW

        if risk_rank(risk) >= risk_rank(PromptRiskLevel.HIGH):
            warnings.append("prompt_injection_high_risk")
            return SecurityDecision(
                risk_level=PromptRiskLevel.HIGH,
                tool_calls_allowed=False,
                blocked=True,
                categories=list(dict.fromkeys(categories)),
                reasons=reasons,
                warnings=list(dict.fromkeys(warnings)),
                source=source,
                mode=self.mode,  # type: ignore[arg-type]
            )
        if risk is PromptRiskLevel.LOW or risk is PromptRiskLevel.MEDIUM:
            warnings.append("prompt_injection_low_risk")
        return SecurityDecision(
            risk_level=risk,
            tool_calls_allowed=True,
            blocked=False,
            categories=list(dict.fromkeys(categories)),
            reasons=reasons,
            warnings=list(dict.fromkeys(warnings)),
            source=source,
            mode=self.mode,  # type: ignore[arg-type]
        )

    def check_many(
        self,
        texts: list[str],
        *,
        source: str = "untrusted_content",
    ) -> SecurityDecision:
        """Aggregate risk over several untrusted fields (e.g. product descriptions)."""
        if not texts:
            return SecurityDecision(source=source, mode=self.mode)  # type: ignore[arg-type]
        decisions = [self.check(text, source=source) for text in texts]
        highest = max(decisions, key=lambda item: risk_rank(item.risk_level))
        categories = list(
            dict.fromkeys(category for item in decisions for category in item.categories)
        )
        warnings = list(
            dict.fromkeys(warning for item in decisions for warning in item.warnings)
        )
        return SecurityDecision(
            risk_level=highest.risk_level,
            tool_calls_allowed=highest.tool_calls_allowed,
            blocked=highest.blocked,
            categories=categories,
            reasons=list(dict.fromkeys(reason for item in decisions for reason in item.reasons)),
            warnings=warnings,
            source=source,
            mode=self.mode,  # type: ignore[arg-type]
        )

    @staticmethod
    def event_from_decision(
        decision: SecurityDecision,
        *,
        event_type: str = "security_check",
        metadata: dict[str, Any] | None = None,
    ) -> SecurityEvent:
        """Convert a decision into a trace-safe security event."""
        return SecurityEvent(
            event_type=event_type,
            risk_level=decision.risk_level,
            categories=list(decision.categories),
            message="; ".join(decision.reasons[:3])[:300],
            source=decision.source,
            metadata=metadata or {},
        )
