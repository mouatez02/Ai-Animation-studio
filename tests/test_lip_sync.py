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
