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
    assert result[1] - half_size[1] == pytest.approx(bounds.top, abs=1e-12) or result[1] - half_size[1] > bounds.top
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

    assert result.left == pytest.approx(0.7)
    assert result.top == pytest.approx(0.55)
    assert result.right == pytest.approx(0.9)
    assert result.bottom == pytest.approx(0.75)


def test_clamp_rect_rejects_overlay_larger_than_safe_area():
    from app.services.vertical_layout import clamp_rect_to_safe_area

    with pytest.raises(ValueError, match="larger than the safe area"):
        clamp_rect_to_safe_area(NormalizedRect(0.0, 0.0, 0.9, 0.9))


def test_clamp_rect_requires_normalized_rect_instance():
    from app.services.vertical_layout import clamp_rect_to_safe_area

    with pytest.raises(TypeError, match="NormalizedRect"):
        clamp_rect_to_safe_area((0.1, 0.1, 0.9, 0.9))


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_character_staging_is_deterministic_and_keeps_subjects_in_safe_area(count):
    from app.services.vertical_layout import stage_character_centers

    result = stage_character_centers(count, 0.08, 0.10)
    assert result == stage_character_centers(count, 0.08, 0.10)
    bounds = VerticalSafeArea().bounds
    assert len(result) == count
    for center_x, center_y in result:
        assert center_x - 0.08 >= bounds.left - 1e-12
        assert center_x + 0.08 <= bounds.right + 1e-12
        assert center_y - 0.10 >= bounds.top - 1e-12
        assert center_y + 0.10 <= bounds.bottom + 1e-12
    for first, second in zip(result, result[1:]):
        assert first[1] != second[1] or second[0] - first[0] >= 0.16


def test_character_staging_centers_single_and_partial_rows():
    from app.services.vertical_layout import stage_character_centers

    single = stage_character_centers(1, 0.1, 0.1)
    assert single[0] == pytest.approx((0.5, 0.44))
    three = stage_character_centers(3, 0.1, 0.1)
    assert len(three) == 3
    assert three[0][1] == three[1][1]


@pytest.mark.parametrize(
    ("count", "half_width", "half_height", "gap"),
    [(0, 0.1, 0.1, 0.04), (1, 0, 0.1, 0.04), (1, 0.1, 0.1, -0.1),
     (1, math.nan, 0.1, 0.04), (100, 0.1, 0.1, 0.04)],
)
def test_character_staging_rejects_invalid_or_impossible_layout(count, half_width, half_height, gap):
    from app.services.vertical_layout import stage_character_centers

    with pytest.raises(ValueError):
        stage_character_centers(count, half_width, half_height, gap=gap)


def test_portrait_composition_validator_accepts_safe_separated_subjects():
    from app.services.vertical_layout import validate_portrait_composition

    subjects = {
        "left": NormalizedRect(0.1, 0.2, 0.3, 0.6),
        "right": NormalizedRect(0.7, 0.2, 0.9, 0.6),
    }
    assert validate_portrait_composition(subjects) == ()


def test_portrait_composition_validator_reports_safe_area_and_overlap():
    from app.services.vertical_layout import validate_portrait_composition

    subjects = {
        "first": NormalizedRect(0.1, 0.05, 0.5, 0.5),
        "second": NormalizedRect(0.4, 0.4, 0.98, 0.9),
    }
    issues = validate_portrait_composition(subjects)
    assert "first: outside portrait safe area" in issues
    assert "second: outside portrait safe area" in issues
    assert "first/second: overlapping subject bounds" in issues


def test_portrait_composition_validator_respects_custom_safe_area():
    from app.services.vertical_layout import validate_portrait_composition

    safe = VerticalSafeArea(top=0.1, bottom=0.1, left=0.1, right=0.1)
    assert validate_portrait_composition(
        {"subject": NormalizedRect(0.1, 0.1, 0.9, 0.9)}, safe
    ) == ()


def test_portrait_composition_validator_rejects_invalid_mapping_values():
    from app.services.vertical_layout import validate_portrait_composition

    with pytest.raises(TypeError, match="NormalizedRect"):
        validate_portrait_composition({"subject": (0.1, 0.1, 0.9, 0.9)})


def test_portrait_composition_validator_treats_touching_edges_as_non_overlap():
    from app.services.vertical_layout import validate_portrait_composition

    subjects = {
        "left": NormalizedRect(0.1, 0.2, 0.4, 0.6),
        "right": NormalizedRect(0.4, 0.2, 0.7, 0.6),
    }

    assert validate_portrait_composition(subjects) == ()


def test_portrait_composition_validator_accepts_subject_on_all_safe_area_boundaries():
    from app.services.vertical_layout import validate_portrait_composition

    safe = VerticalSafeArea(top=0.1, bottom=0.2, left=0.05, right=0.05)
    bounds = safe.bounds

    assert validate_portrait_composition({"edge": bounds}, safe) == ()


def test_portrait_composition_validator_returns_no_diagnostics_for_empty_mapping():
    from app.services.vertical_layout import validate_portrait_composition

    assert validate_portrait_composition({}) == ()


def test_portrait_composition_diagnostic_order_follows_subject_insertion_order():
    from app.services.vertical_layout import validate_portrait_composition

    first_order = {
        "zulu": NormalizedRect(0.1, 0.05, 0.6, 0.5),
        "alpha": NormalizedRect(0.4, 0.4, 0.9, 0.9),
    }
    reversed_order = dict(reversed(list(first_order.items())))

    assert validate_portrait_composition(first_order) == (
        "zulu: outside portrait safe area",
        "alpha: outside portrait safe area",
        "zulu/alpha: overlapping subject bounds",
    )
    assert validate_portrait_composition(reversed_order) == (
        "alpha: outside portrait safe area",
        "zulu: outside portrait safe area",
        "alpha/zulu: overlapping subject bounds",
    )
