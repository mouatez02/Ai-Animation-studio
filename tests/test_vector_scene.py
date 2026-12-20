"""Tests for declarative vector scene validation and motion."""
import pytest
from app.models.vector_scene import VectorObject, VectorSceneRequest
from app.services.vector_scene import _motion


def test_polygon_requires_three_points():
    with pytest.raises(ValueError, match="at least three"):
        VectorObject(id="bad", kind="polygon", x=0, y=0)


def test_line_requires_two_points():
    with pytest.raises(ValueError, match="exactly two"):
        VectorObject(id="bad", kind="line", x=0, y=0, points=[(0, 0)])


def test_scene_rejects_duplicate_ids():
    obj = VectorObject(id="same", kind="ellipse", x=10, y=10)
    with pytest.raises(ValueError, match="unique"):
        VectorSceneRequest(objects=[obj, obj])


def test_walk_bob_changes_vertical_position():
    obj = VectorObject(id="walker", kind="ellipse", x=100, y=100, motion="walk_bob")
    _, y0, _, _ = _motion(obj, 0.125)
    assert y0 > obj.y


def test_pulse_changes_scale():
    obj = VectorObject(id="pulse", kind="ellipse", x=100, y=100, motion="pulse")
    assert _motion(obj, 0.2)[3] != 1.0
