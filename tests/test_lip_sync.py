import pytest

from app.models.lip_sync import LipSyncRequest
from app.services.lip_sync import _viseme_for_character


def test_lip_sync_request_accepts_media_audio_and_asset_filenames():
    request = LipSyncRequest(
        audio_url="/media/audio/voice-line.mp3",
        open_mouth_image="mouth-open.png",
        closed_mouth_image="mouth-closed.png",
    )
    assert request.sample_window_ms == 80
    assert request.sensitivity == 0.035


@pytest.mark.parametrize("name", ["../mouth.png", "folder/mouth.png", r"folder\\mouth.png"])
def test_lip_sync_request_rejects_overlay_paths(name):
    with pytest.raises(ValueError, match="filenames"):
        LipSyncRequest(
            audio_url="/media/audio/voice-line.mp3",
            open_mouth_image=name,
            closed_mouth_image="mouth-closed.png",
        )


def test_lip_sync_request_rejects_audio_outside_media_audio():
    with pytest.raises(ValueError):
        LipSyncRequest(
            audio_url="/media/renders/voice-line.mp3",
            open_mouth_image="mouth-open.png",
            closed_mouth_image="mouth-closed.png",
        )


def test_lip_sync_request_bounds_analysis_parameters():
    with pytest.raises(ValueError):
        LipSyncRequest(
            audio_url="/media/audio/voice-line.mp3",
            open_mouth_image="mouth-open.png",
            closed_mouth_image="mouth-closed.png",
            sensitivity=0,
        )


def test_lip_sync_request_accepts_absolute_episode_offset():
    request = LipSyncRequest(
        audio_url="/media/audio/voice-line.mp3",
        open_mouth_image="mouth-open.png",
        closed_mouth_image="mouth-closed.png",
        start_offset_seconds=12.5,
    )
    assert request.start_offset_seconds == 12.5




@pytest.mark.parametrize(
    ("character", "expected"),
    [
        ("a", "open"),
        ("e", "open"),
        ("i", "wide"),
        ("o", "round"),
        ("u", "round"),
        ("m", "closed"),
        ("b", "closed"),
        ("f", "teeth"),
        ("ب", "closed"),
        ("م", "closed"),
        ("ف", "teeth"),
        ("و", "round"),
        ("ي", "wide"),
        ("ا", "open"),
        (" ", "rest"),
        (",", "rest"),
    ],
)
def test_character_alignment_maps_to_viseme_groups(character, expected):
    assert _viseme_for_character(character) == expected


def test_aligned_viseme_request_requires_six_viseme_assets():
    from app.models.lip_sync import AlignedSpeechLipSyncRequest

    with pytest.raises(ValueError, match="exactly"):
        AlignedSpeechLipSyncRequest(
            text="Hello",
            voice_id="voice-1",
            viseme_images={"open": "open.png"},
        )


def test_aligned_viseme_request_accepts_complete_asset_set():
    from app.models.lip_sync import AlignedSpeechLipSyncRequest

    request = AlignedSpeechLipSyncRequest(
        text="Hello",
        voice_id="voice-1",
        viseme_images={
            "rest": "rest.png",
            "open": "open.png",
            "wide": "wide.png",
            "round": "round.png",
            "closed": "closed.png",
            "teeth": "teeth.png",
        },
    )
    assert request.model_id == "eleven_multilingual_v2"


def test_aligned_lip_sync_request_configures_minimum_viseme_duration():
    from app.models.lip_sync import AlignedSpeechLipSyncRequest

    request = AlignedSpeechLipSyncRequest(
        text="Hello",
        voice_id="voice-1",
        viseme_images={name: f"{name}.png" for name in ("rest", "open", "wide", "round", "closed", "teeth")},
    )
    assert request.min_viseme_duration_ms == 45


def test_short_viseme_runs_merge_into_previous_shape_without_gaps():
    from app.services.lip_sync import _merge_short_viseme_runs

    runs = [("open", 0.0, 0.12), ("wide", 0.12, 0.14), ("round", 0.14, 0.30)]
    assert _merge_short_viseme_runs(runs, 0.05) == [
        ("open", 0.0, 0.14),
        ("round", 0.14, 0.30),
    ]


def test_leading_short_viseme_run_merges_forward():
    from app.services.lip_sync import _merge_short_viseme_runs

    runs = [("closed", 0.0, 0.02), ("open", 0.02, 0.18)]
    assert _merge_short_viseme_runs(runs, 0.05) == [("open", 0.0, 0.18)]


def test_viseme_run_smoothing_preserves_single_run_and_long_transitions():
    from app.services.lip_sync import _merge_short_viseme_runs

    runs = [("closed", 0.0, 0.08), ("open", 0.08, 0.20)]
    assert _merge_short_viseme_runs(runs, 0.05) == runs



@pytest.mark.parametrize(
    ("characters", "starts", "ends"),
    [
        ([], [], []),
        (["a"], [0.0, 0.1], [0.1, 0.2]),
        (["a"], [float("nan")], [0.1]),
        (["a"], [0.0], [float("inf")]),
        (["a"], [-0.1], [0.1]),
        (["a"], [0.2], [0.1]),
        (["a", "b"], [0.0, 0.2], [0.3, 0.1]),
        (["a", ""], [0.0, 0.1], [0.1, 0.2]),
        (["a"], ["not-a-time"], [0.1]),
    ],
)
def test_provider_character_alignment_rejects_invalid_timestamps(characters, starts, ends):
    from app.services.lip_sync import _validate_character_alignment

    with pytest.raises(ValueError):
        _validate_character_alignment(characters, starts, ends)


def test_provider_character_alignment_normalizes_valid_monotonic_timestamps():
    from app.services.lip_sync import _validate_character_alignment

    normalized, duration = _validate_character_alignment(
        ["H", "i", " "], [0, 0.12, 0.2], [0.12, 0.2, 0.24]
    )
    assert normalized == [("H", 0.0, 0.12), ("i", 0.12, 0.2), (" ", 0.2, 0.24)]
    assert duration == 0.24



def test_aligned_viseme_audio_is_removed_when_cue_generation_fails(monkeypatch, tmp_path):
    import asyncio
    import base64
    from types import SimpleNamespace

    from app.models.lip_sync import AlignedSpeechLipSyncRequest
    from app.services import lip_sync

    audio_dir = tmp_path / "audio"
    audio_dir.mkdir()
    asset_dir = tmp_path / "assets"
    asset_dir.mkdir()
    for name in ("rest", "open", "wide", "round", "closed", "teeth"):
        (asset_dir / f"{name}.png").write_bytes(b"viseme")
    unrelated = audio_dir / "user-track.mp3"
    unrelated.write_bytes(b"user-audio")

    class FakeResponse:
        status_code = 200
        content = b"response"

        def json(self):
            return {
                "audio_base64": base64.b64encode(b"generated-audio").decode("ascii"),
                "normalized_alignment": {
                    "characters": ["H", "i"],
                    "character_start_times_seconds": [0.0, 0.1],
                    "character_end_times_seconds": [0.1, 0.2],
                },
            }

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def post(self, *args, **kwargs):
            return FakeResponse()

    monkeypatch.setattr(
        lip_sync,
        "get_settings",
        lambda: SimpleNamespace(elevenlabs_api_key="test-key", media_dir=tmp_path),
    )
    import httpx
    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)

    def fail_cue_smoothing(*args, **kwargs):
        raise RuntimeError("cue smoothing failed")

    monkeypatch.setattr(lip_sync, "_merge_short_viseme_runs", fail_cue_smoothing)
    request = AlignedSpeechLipSyncRequest(
        text="Hi",
        voice_id="voice-1",
        viseme_images={name: f"{name}.png" for name in ("rest", "open", "wide", "round", "closed", "teeth")},
    )

    with pytest.raises(RuntimeError, match="cue smoothing failed"):
        asyncio.run(lip_sync.synthesize_aligned_visemes(request))

    assert sorted(path.name for path in audio_dir.glob("*.mp3")) == ["user-track.mp3"]
    assert unrelated.read_bytes() == b"user-audio"
