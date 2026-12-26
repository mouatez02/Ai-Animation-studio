from app.models.full_episode import FullEpisodeProductionRequest
from app.services.episode_stage_adapters import build_episode_stage_handlers
from app.services.production_stage_contracts import EPISODE_PRODUCTION_STAGES


def test_real_episode_adapter_registry_matches_durable_stage_contract():
    request = FullEpisodeProductionRequest(
        episode={"brief": "A short story about a curious fox finding a lost star."},
        workflow={},
        positive_node_id="6",
        narrator_voice_id="narrator-test",
    )

    handlers = build_episode_stage_handlers(request)

    assert tuple(handlers) == EPISODE_PRODUCTION_STAGES
    assert all(callable(handler) for handler in handlers.values())
