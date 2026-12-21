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


def stage_character_centers(
    character_count: int,
    half_width: float,
    half_height: float,
    safe_area: VerticalSafeArea | None = None,
    gap: float = 0.04,
) -> tuple[tuple[float, float], ...]:
    """Return deterministic, non-overlapping portrait centers for equal-size subjects.

    Subjects are arranged left-to-right in as few rows as the safe rectangle
    permits. Each row is horizontally centered; the complete grid is vertically
    centered. Dimensions and gap are normalized to the output frame.
    """
    if isinstance(character_count, bool) or not isinstance(character_count, int) or character_count < 1:
        raise ValueError("character_count must be a positive integer.")
    values = (half_width, half_height, gap)
    if not all(math.isfinite(value) for value in values):
        raise ValueError("Character staging dimensions must be finite.")
    if half_width <= 0 or half_height <= 0:
        raise ValueError("Character half-extents must be positive.")
    if gap < 0:
        raise ValueError("Character gap cannot be negative.")

    bounds = (safe_area or VerticalSafeArea()).bounds
    usable_width, usable_height = bounds.width, bounds.height
    if 2 * half_width > usable_width or 2 * half_height > usable_height:
        raise ValueError("Character bounding box is larger than the safe area.")

    columns = min(character_count, max(1, int((usable_width + gap) // (2 * half_width + gap))))
    rows = (character_count + columns - 1) // columns
    row_pitch = 2 * half_height + gap
    grid_height = rows * 2 * half_height + (rows - 1) * gap
    if grid_height > usable_height + 1e-12:
        raise ValueError("Character group is larger than the safe area.")

    top = (bounds.top + bounds.bottom - grid_height) / 2
    centers = []
    remaining = character_count
    for row in range(rows):
        in_row = min(columns, remaining)
        row_width = in_row * 2 * half_width + (in_row - 1) * gap
        left = (bounds.left + bounds.right - row_width) / 2
        center_y = top + half_height + row * row_pitch
        for column in range(in_row):
            centers.append((left + half_width + column * (2 * half_width + gap), center_y))
        remaining -= in_row
    return tuple(centers)


def validate_portrait_composition(
    subjects: dict[str, NormalizedRect],
    safe_area: VerticalSafeArea | None = None,
) -> tuple[str, ...]:
    """Return deterministic diagnostics for unsafe or overlapping subject bounds.

    Subject rectangles must be measured in normalized output-frame coordinates.
    An empty tuple means all supplied bounds are inside the safe area and do
    not overlap. This validator reports issues; it never moves authored poses.
    """
    if not isinstance(subjects, dict):
        raise TypeError("subjects must be a mapping of names to NormalizedRect values.")
    for name, rect in subjects.items():
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Subject names must be non-empty strings.")
        if not isinstance(rect, NormalizedRect):
            raise TypeError("Every subject bound must be a NormalizedRect instance.")

    bounds = (safe_area or VerticalSafeArea()).bounds
    issues = []
    for name, rect in subjects.items():
        if (
            rect.left < bounds.left or rect.top < bounds.top
            or rect.right > bounds.right or rect.bottom > bounds.bottom
        ):
            issues.append(f"{name}: outside portrait safe area")

    names = list(subjects)
    for index, first_name in enumerate(names):
        first = subjects[first_name]
        for second_name in names[index + 1:]:
            second = subjects[second_name]
            overlap_x = min(first.right, second.right) - max(first.left, second.left)
            overlap_y = min(first.bottom, second.bottom) - max(first.top, second.top)
            if overlap_x > 0 and overlap_y > 0:
                issues.append(f"{first_name}/{second_name}: overlapping subject bounds")
    return tuple(issues)
