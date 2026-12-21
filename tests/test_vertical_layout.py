import math

import pytest

from app.services.vertical_layout import (
    NormalizedRect,
    VerticalSafeArea,
    clamp_center_to_safe_area,
)


def test_default_portrait_safe_area_reserves_platform_chrome():
    bounds = VerticalSafeArea().bounds

    assert bounds == NormalizedRect(0.06, 0.08, 0.94, 0.80)
    assert bounds.width == pytest.approx(0.88)
    assert bounds.height == pytest.approx(0.72)


@pytest.mark.parametrize(
    ("center", "half_size", "expected"),
    [
        ((0.5, 0.5), (0.1, 0.1), (0.5, 0.5)),
        ((0.0, 0.0), (0.1, 0.1), (0.16, 0.18)),
        ((1.0, 1.0), (0.1, 0.1), (0.84, 0.70)),
    ],
)
def test_clamp_center_keeps_full_subject_bounds_inside_safe_area(center, half_size, expected):
    result = clamp_center_to_safe_area(*center, *half_size)

    assert result == pytest.approx(expected)
    bounds = VerticalSafeArea().bounds
    assert result[0] - half_size[0] >= bounds.left
    assert result[0] + half_size[0] <= bounds.right
    assert result[1] - half_size[1] >= bounds.top
    assert result[1] + half_size[1] <= bounds.bottom


def test_custom_safe_area_is_respected():
    safe = VerticalSafeArea(top=0.1, bottom=0.25, left=0.1, right=0.1)

    assert clamp_center_to_safe_area(0.98, 0.98, 0.1, 0.1, safe) == pytest.approx((0.8, 0.65))


def test_rejects_subject_larger_than_safe_area():
    with pytest.raises(ValueError, match="larger than the safe area"):
        clamp_center_to_safe_area(0.5, 0.5, 0.5, 0.1)


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_rejects_non_finite_safe_area_insets(value):
    with pytest.raises(ValueError, match="finite"):
        VerticalSafeArea(top=value)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"left": 0.6, "right": 0.4},
        {"top": 0.8, "bottom": 0.2},
        {"left": -0.1},
    ],
)
def test_rejects_invalid_safe_area_insets(kwargs):
    with pytest.raises(ValueError):
        VerticalSafeArea(**kwargs)


def test_rejects_non_finite_subject_geometry():
    with pytest.raises(ValueError, match="finite"):
        clamp_center_to_safe_area(math.nan, 0.5, 0.1, 0.1)


@pytest.mark.parametrize(
    ("rect", "expected"),
    [
        (NormalizedRect(0.4, 0.3, 0.6, 0.5), NormalizedRect(0.4, 0.3, 0.6, 0.5)),
        (NormalizedRect(0.0, 0.0, 0.2, 0.2), NormalizedRect(0.06, 0.08, 0.26, 0.28)),
        (NormalizedRect(0.8, 0.8, 1.0, 1.0), NormalizedRect(0.74, 0.60, 0.94, 0.80)),
    ],
)
def test_clamp_rect_keeps_overlay_inside_safe_area_without_resizing(rect, expected):
    from app.services.vertical_layout import clamp_rect_to_safe_area

    result = clamp_rect_to_safe_area(rect)

    assert result.left == pytest.approx(expected.left)
    assert result.top == pytest.approx(expected.top)
    assert result.right == pytest.approx(expected.right)
    assert result.bottom == pytest.approx(expected.bottom)
    assert result.width == pytest.approx(rect.width)
    assert result.height == pytest.approx(rect.height)


def test_clamp_rect_respects_custom_safe_area():
    from app.services.vertical_layout import clamp_rect_to_safe_area

    safe = VerticalSafeArea(top=0.1, bottom=0.25, left=0.1, right=0.1)
    result = clamp_rect_to_safe_area(NormalizedRect(0.8, 0.8, 1.0, 1.0), safe)

    assert result == NormalizedRect(0.7, 0.65, 0.9, 0.85)


def test_clamp_rect_rejects_overlay_larger_than_safe_area():
    from app.services.vertical_layout import clamp_rect_to_safe_area

    with pytest.raises(ValueError, match="larger than the safe area"):
        clamp_rect_to_safe_area(NormalizedRect(0.0, 0.0, 0.9, 0.9))


def test_clamp_rect_requires_normalized_rect_instance():
    from app.services.vertical_layout import clamp_rect_to_safe_area

    with pytest.raises(TypeError, match="NormalizedRect"):
        clamp_rect_to_safe_area((0.1, 0.1, 0.9, 0.9))
