import pytest

from app.models.lip_sync import LipSyncRequest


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
