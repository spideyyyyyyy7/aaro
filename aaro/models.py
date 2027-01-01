"""Shared typed data models for Aaro."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class RunState(str, Enum):
    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    ACTING = "acting"
    PAUSED = "paused"
    YIELDED = "yielded"
    WAITING_APPROVAL = "waiting_approval"
    WAITING_USER = "waiting_user"
    DONE = "done"
    ERROR = "error"


@dataclass(frozen=True)
class ScreenRegion:
    left: int
    top: int
    width: int
    height: int

    def to_real_xy(self, x_norm: float, y_norm: float) -> tuple[int, int]:
        xn = max(0.0, min(1000.0, float(x_norm)))
        yn = max(0.0, min(1000.0, float(y_norm)))
        rx = self.left + int(round((xn / 1000.0) * max(1, self.width - 1)))
        ry = self.top + int(round((yn / 1000.0) * max(1, self.height - 1)))
        return rx, ry

    def to_rect_px(
        self, x1: float, y1: float, x2: float, y2: float
    ) -> tuple[int, int, int, int]:
        rx1, ry1 = self.to_real_xy(x1, y1)
        rx2, ry2 = self.to_real_xy(x2, y2)
        return min(rx1, rx2), min(ry1, ry2), max(1, abs(rx2 - rx1)), max(1, abs(ry2 - ry1))


@dataclass
class OverlayHint:
    """Visual instruction rendered on Aaro's click-through fullscreen overlay."""

    kind: str  # "cursor" | "click" | "drag" | "highlight" | "badges" | "clear"
    x: int = 0
    y: int = 0
    x2: int = 0
    y2: int = 0
    w: int = 0
    h: int = 0
    label: str = ""
    color: str = "#9ca3af"
    duration_ms: int = 2000
    badges: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class PlanBatch:
    mode: str = "action"  # "action" | "answer"
    status: str = ""
    actions: list[dict[str, Any]] = field(default_factory=list)
    done: bool = False
    answer: str = ""
    error: str = ""
    latency_ms: int = 0
    model_used: str = ""
