import pytest
from pydantic import ValidationError
from app.models.schemas import AnimationSpec, Scene

def test_spec_defaults():
    spec = AnimationSpec(scenes=[Scene(caption='Hello')])
    assert spec.width == 720
    assert spec.fps == 20

def test_invalid_dimensions_rejected():
    with pytest.raises(ValidationError):
        AnimationSpec(width=721, scenes=[Scene()])
