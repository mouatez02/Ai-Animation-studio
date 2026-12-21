"""Geometry helpers for portrait-video UI safe areas and subject placement."""

from dataclasses import dataclass
import math


@dataclass(frozen=True)
class NormalizedRect:
    """A rectangle expressed as normalized left, top, right and bottom edges."""

    left: float
    top: float
    right: float
    bottom: float

    def __post_init__(self) -> None:
        values = (self.left, self.top, self.right, self.bottom)
        if not all(math.isfinite(value) for value in values):
            raise ValueError("Safe-area coordinates must be finite.")
        if not (0 <= self.left < self.right <= 1):
            raise ValueError("Horizontal bounds must satisfy 0 <= left < right <= 1.")
        if not (0 <= self.top < self.bottom <= 1):
            raise ValueError("Vertical bounds must satisfy 0 <= top < bottom <= 1.")

    @property
    def width(self) -> float:
        return self.right - self.left

    @property
    def height(self) -> float:
        return self.bottom - self.top


@dataclass(frozen=True)
class VerticalSafeArea:
    """Normalized insets reserved for platform chrome and readable captions.

    Defaults are conservative starting values, not exact platform guarantees.
    """

    top: float = 0.08
    bottom: float = 0.20
    left: float = 0.06
    right: float = 0.06

    def __post_init__(self) -> None:
        values = (self.top, self.bottom, self.left, self.right)
        if not all(math.isfinite(value) for value in values):
            raise ValueError("Safe-area insets must be finite.")
        if any(value < 0 or value >= 1 for value in values):
            raise ValueError("Safe-area insets must be in the range [0, 1).")
        if self.left + self.right >= 1:
            raise ValueError("Horizontal safe-area insets leave no usable width.")
        if self.top + self.bottom >= 1:
            raise ValueError("Vertical safe-area insets leave no usable height.")

    @property
    def bounds(self) -> NormalizedRect:
        return NormalizedRect(
            left=self.left,
            top=self.top,
            right=1 - self.right,
            bottom=1 - self.bottom,
        )


def clamp_center_to_safe_area(
    center_x: float,
    center_y: float,
    half_width: float,
    half_height: float,
    safe_area: VerticalSafeArea | None = None,
) -> tuple[float, float]:
    """Clamp a normalized subject center so its full bounding box stays safe.

    Center coordinates and half-extents are normalized to the full output frame.
    A ValueError is raised when the subject cannot fit inside the safe region.
    """
    values = (center_x, center_y, half_width, half_height)
    if not all(math.isfinite(value) for value in values):
        raise ValueError("Subject geometry must contain finite values.")
    if half_width < 0 or half_height < 0:
        raise ValueError("Subject half-extents cannot be negative.")

    bounds = (safe_area or VerticalSafeArea()).bounds
    min_x, max_x = bounds.left + half_width, bounds.right - half_width
    min_y, max_y = bounds.top + half_height, bounds.bottom - half_height
    if min_x > max_x or min_y > max_y:
        raise ValueError("Subject bounding box is larger than the safe area.")

    return (
        min(max(center_x, min_x), max_x),
        min(max(center_y, min_y), max_y),
    )


def clamp_rect_to_safe_area(
    rect: NormalizedRect,
    safe_area: VerticalSafeArea | None = None,
) -> NormalizedRect:
    """Move a normalized overlay rectangle into the safe area without resizing.

    This is suitable for caption, label and overlay layout once their measured
    bounds are known. It deliberately does not estimate text dimensions.
    """
    if not isinstance(rect, NormalizedRect):
        raise TypeError("rect must be a NormalizedRect instance.")

    center_x = (rect.left + rect.right) / 2
    center_y = (rect.top + rect.bottom) / 2
    half_width = rect.width / 2
    half_height = rect.height / 2
    safe_center_x, safe_center_y = clamp_center_to_safe_area(
        center_x,
        center_y,
        half_width,
        half_height,
        safe_area,
    )
    return NormalizedRect(
        left=safe_center_x - half_width,
        top=safe_center_y - half_height,
        right=safe_center_x + half_width,
        bottom=safe_center_y + half_height,
    )
