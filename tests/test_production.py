from app.models.production import EpisodePlan, EpisodeRequest, ShotPlan
from app.services.production_agent import EpisodeProductionAgent
from app.services.provider_registry import get_capability_report


def test_fallback_plan_is_valid_and_uses_requested_duration():
    request = EpisodeRequest(
        brief="Two friends find a mysterious box in their apartment.",
        target_duration_seconds=45,
        language="en",
        visual_style="stylized cartoon",
    )
    plan = EpisodeProductionAgent.fallback(request)
    assert isinstance(plan, EpisodePlan)
    assert plan.target_duration_seconds == 45
    assert plan.characters[0].id in plan.shots[0].character_ids


def test_shot_plan_has_safe_defaults():
    shot = ShotPlan(id="shot-01", visual_prompt="A bright apartment interior.")
    assert shot.dialogue == []
    assert shot.audio_cues == []
    assert shot.duration_hint_seconds == 5


def test_capability_report_is_explicit_about_unconfigured_services():
    report = get_capability_report()
    assert report.image_generation.available is False
    assert report.audio_generation.available is False
    assert report.animation_rendering.available is False
    assert report.image_generation.state == "not_configured"
