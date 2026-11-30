"""Coded safety rule (W4a): block a pass order into an occupied section."""

from .safety import SafetyRule, find_dangerous_orders, next_section, section_label

__all__ = ["SafetyRule", "find_dangerous_orders", "next_section", "section_label"]
