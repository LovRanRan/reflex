"""Drivers behind one interface (docs/DESIGN_PREDICTIVE.md P9): browser (Playwright) and desktop (UIA)."""

from .base import Driver, DriverError

__all__ = ["Driver", "DriverError"]
