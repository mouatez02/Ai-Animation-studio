import pytest
from PIL import Image

from app.models.character_animation import LayeredCharacterRequest
from app.services.character_animation import _compose_character_frame, _sample_keyframes


def base_request(**extra):
    data = {"duration_seconds": 2, "layers": [{"name": "body", "image_name": "body.png", "keyframes": [{"time": 0}]}]}
    data.update(extra)
    return LayeredCharacterRequest.model_validate(data)


def test_keyframes_are_interpolated_linearly():
    request = LayeredCharacterRequest.model_validate({
        "duration_seconds": 2,
        "layers": [{"name": "arm", "image_name": "arm.png", "keyframes": [{"time": 0}, {"time": 2, "x": 100, "rotation": 40, "scale": 2}]}],
    })
    assert _sample_keyframes(request.layers[0].keyframes, 1) == (50, 0, 20, 1.5)


def test_keyframes_must_be_ascending_and_unique():
    with pytest.raises(ValueError, match="unique and ascending"):
        base_request(layers=[{"name": "body", "image_name": "body.png", "keyframes": [{"time": 1}, {"time": 1}]}])


def test_keyframe_cannot_exceed_episode_duration():
    with pytest.raises(ValueError, match="cannot exceed"):
        base_request(layers=[{"name": "body", "image_name": "body.png", "keyframes": [{"time": 3}]}])


def test_layer_filename_cannot_escape_assets_directory():
    with pytest.raises(ValueError, match="filename inside"):
        base_request(layers=[{"name": "body", "image_name": "../body.png", "keyframes": [{"time": 0}]}])


def test_face_cues_reject_invalid_filename_and_duration():
    with pytest.raises(ValueError, match="filename inside"):
        base_request(face_cues=[{"kind": "mouth", "image_name": "../mouth.png", "start_time": 0, "end_time": 1}])
    with pytest.raises(ValueError, match="cannot exceed"):
        base_request(face_cues=[{"kind": "mouth", "image_name": "mouth.png", "start_time": 1, "end_time": 3}])


def test_face_cues_must_not_overlap_per_track():
    with pytest.raises(ValueError, match="cannot overlap"):
        base_request(face_cues=[
            {"kind": "mouth", "image_name": "a.png", "start_time": 0, "end_time": 1},
            {"kind": "mouth", "image_name": "b.png", "start_time": 0.8, "end_time": 1.5},
        ])


def test_face_overlay_appears_only_during_its_interval():
    request = base_request(face_cues=[{"kind": "mouth", "image_name": "mouth.png", "start_time": 0.5, "end_time": 1.5, "x": 0, "y": 0}])
    body = Image.new("RGBA", (2, 2), (255, 0, 0, 255))
    mouth = Image.new("RGBA", (8, 8), (0, 255, 0, 255))
    cue = request.face_cues[0]
    before = _compose_character_frame([(request.layers[0], body)], request, 0.49, [(cue, mouth)])
    during = _compose_character_frame([(request.layers[0], body)], request, 0.5, [(cue, mouth)])
    after = _compose_character_frame([(request.layers[0], body)], request, 1.5, [(cue, mouth)])
    assert before.getpixel((540, 960)) == (255, 0, 0)
    assert during.getpixel((540, 960)) == (0, 255, 0)
    assert after.getpixel((540, 960)) == (255, 0, 0)


def test_frame_composition_returns_hd_rgb_frame():
    request = base_request()
    layer = Image.new("RGBA", (100, 100), (255, 0, 0, 255))
    frame = _compose_character_frame([(request.layers[0], layer)], request, 0)
    assert frame.size == (1080, 1920) and frame.mode == "RGB"


def test_layer_pivot_controls_attachment_position():
    request = base_request(layers=[{"name": "arm", "image_name": "arm.png", "pivot_x": 0, "pivot_y": 0, "keyframes": [{"time": 0}]}])
    layer = Image.new("RGBA", (20, 20), (255, 0, 0, 255))
    frame = _compose_character_frame([(request.layers[0], layer)], request, 0)
    assert frame.getpixel((540, 960)) == (255, 0, 0)
    assert frame.getpixel((530, 950)) == (0, 0, 0)


def test_rotation_keeps_configured_pivot_fixed():
    request = base_request(layers=[{"name": "arm", "image_name": "arm.png", "pivot_x": 0, "pivot_y": 0, "keyframes": [{"time": 0, "rotation": 90}]}])
    layer = Image.new("RGBA", (10, 30), (255, 0, 0, 255))
    frame = _compose_character_frame([(request.layers[0], layer)], request, 0)
    assert frame.getpixel((540, 955)) == (255, 0, 0)


def test_wave_motion_changes_layer_rotation():
    from app.services.character_animation import _apply_motion_preset
    request = base_request(layers=[{"name": "arm", "image_name": "arm.png", "motion_preset": "wave", "keyframes": [{"time": 0}]}])
    assert _apply_motion_preset(request.layers[0], (0, 0, 0, 1), 1 / 6)[2] == pytest.approx(28)


def test_idle_motion_is_bounded_and_deterministic():
    from app.services.character_animation import _apply_motion_preset
    request = base_request(layers=[{"name": "body", "image_name": "body.png", "motion_preset": "idle", "keyframes": [{"time": 0}]}])
    first = _apply_motion_preset(request.layers[0], (0, 0, 0, 1), 0.5)
    assert first == _apply_motion_preset(request.layers[0], (0, 0, 0, 1), 0.5)
    assert abs(first[1]) <= 3 and abs(first[2]) <= 2



def test_walk_motion_supports_alternating_limb_phases():
    from app.services.character_animation import _apply_motion_preset

    request = base_request(layers=[{
        "name": "left-leg",
        "image_name": "left-leg.png",
        "motion_preset": "walk",
        "motion_phase": 0,
        "keyframes": [{"time": 0}],
    }])
    opposite = request.layers[0].model_copy(update={"motion_phase": 3.141592653589793})
    first = _apply_motion_preset(request.layers[0], (0, 0, 0, 1), 0.125)
    second = _apply_motion_preset(opposite, (0, 0, 0, 1), 0.125)
    assert first[2] == pytest.approx(-second[2])
    assert first[0] == pytest.approx(-second[0])


def test_motion_speed_changes_gait_frequency():
    from app.services.character_animation import _apply_motion_preset

    slow = base_request(layers=[{
        "name": "arm",
        "image_name": "arm.png",
        "motion_preset": "wave",
        "motion_speed": 0.5,
        "keyframes": [{"time": 0}],
    }])
    fast = slow.layers[0].model_copy(update={"motion_speed": 2})
    slow_rotation = _apply_motion_preset(slow.layers[0], (0, 0, 0, 1), 0.2)[2]
    fast_rotation = _apply_motion_preset(fast, (0, 0, 0, 1), 0.2)[2]
    assert slow_rotation != pytest.approx(fast_rotation)


def test_parent_layer_transform_moves_and_rotates_child():
    from app.services.character_animation import _resolve_layer_transforms

    request = LayeredCharacterRequest.model_validate({
        "duration_seconds": 2,
        "layers": [
            {"name": "torso", "image_name": "torso.png", "keyframes": [{"time": 0, "x": 100, "rotation": 90, "scale": 2}]},
            {"name": "arm", "image_name": "arm.png", "parent_layer": "torso", "keyframes": [{"time": 0, "x": 10, "y": 0}]},
        ],
    })
    images = [(layer, Image.new("RGBA", (10, 10), "red")) for layer in request.layers]
    transforms = _resolve_layer_transforms(images, 0)
    assert transforms["arm"] == pytest.approx((100, 20, 90, 2))


def test_parent_layer_hierarchy_rejects_cycles_and_unknown_parent():
    with pytest.raises(ValueError, match="Unknown parent layer"):
        base_request(layers=[{"name": "arm", "image_name": "arm.png", "parent_layer": "torso", "keyframes": [{"time": 0}]}])
    with pytest.raises(ValueError, match="cycles"):
        base_request(layers=[
            {"name": "arm", "image_name": "arm.png", "parent_layer": "body", "keyframes": [{"time": 0}]},
            {"name": "body", "image_name": "body.png", "parent_layer": "arm", "keyframes": [{"time": 0}]},
        ])


def test_keyframes_support_smooth_ease_in_out_interpolation():
    request = LayeredCharacterRequest.model_validate({
        "duration_seconds": 2,
        "layers": [{
            "name": "arm",
            "image_name": "arm.png",
            "keyframes": [
                {"time": 0, "x": 0},
                {"time": 2, "x": 100, "easing": "ease_in_out"},
            ],
        }],
    })
    keyframes = request.layers[0].keyframes
    assert _sample_keyframes(keyframes, 0.5)[0] == pytest.approx(15.625)
    assert _sample_keyframes(keyframes, 1)[0] == pytest.approx(50)
    assert _sample_keyframes(keyframes, 1.5)[0] == pytest.approx(84.375)


def test_keyframes_default_to_legacy_linear_interpolation():
    request = LayeredCharacterRequest.model_validate({
        "duration_seconds": 2,
        "layers": [{
            "name": "arm",
            "image_name": "arm.png",
            "keyframes": [{"time": 0, "x": 0}, {"time": 2, "x": 100}],
        }],
    })
    assert request.layers[0].keyframes[1].easing == "linear"
    assert _sample_keyframes(request.layers[0].keyframes, 0.5)[0] == pytest.approx(25)


def test_keyframe_rejects_unknown_easing_mode():
    with pytest.raises(ValueError):
        base_request(layers=[{
            "name": "arm",
            "image_name": "arm.png",
            "keyframes": [{"time": 0, "easing": "bounce"}],
        }])


def test_run_motion_has_faster_alternating_gait_and_vertical_bounce():
    from app.services.character_animation import _apply_motion_preset

    request = base_request(layers=[{
        "name": "left-leg",
        "image_name": "left-leg.png",
        "motion_preset": "run",
        "motion_phase": 0,
        "keyframes": [{"time": 0}],
    }])
    opposite = request.layers[0].model_copy(update={"motion_phase": 3.141592653589793})
    first = _apply_motion_preset(request.layers[0], (0, 0, 0, 1), 0.125)
    second = _apply_motion_preset(opposite, (0, 0, 0, 1), 0.125)

    assert first[2] == pytest.approx(-second[2])
    assert first[0] == pytest.approx(-second[0])
    assert first[1] == pytest.approx(3.4549150281252636)
    assert first[3] > 1


def test_run_motion_strength_zero_disables_procedural_offsets():
    from app.services.character_animation import _apply_motion_preset

    request = base_request(layers=[{
        "name": "body",
        "image_name": "body.png",
        "motion_preset": "run",
        "motion_strength": 0,
        "keyframes": [{"time": 0}],
    }])
    assert _apply_motion_preset(request.layers[0], (4, 5, 6, 1.2), 0.37) == (4, 5, 6, 1.2)

def test_sitting_pose_applies_role_aware_offsets():
    from app.services.character_animation import _apply_pose_preset
    torso = base_request(layers=[{"name": "torso", "image_name": "torso.png", "pose_preset": "sitting", "pose_role": "torso", "keyframes": [{"time": 0}]}]).layers[0]
    leg = torso.model_copy(update={"pose_role": "left_leg"})
    assert _apply_pose_preset(torso, (0, 0, 0, 1)) == (0, 18, -5, 1)
    assert _apply_pose_preset(leg, (0, 0, 0, 1)) == (-12, 42, 68, 1)

def test_pose_strength_blends_to_neutral_and_zero_disables_pose():
    from app.services.character_animation import _apply_pose_preset
    layer = base_request(layers=[{"name": "torso", "image_name": "torso.png", "pose_preset": "bending", "pose_role": "torso", "pose_strength": 0.5, "keyframes": [{"time": 0}]}]).layers[0]
    assert _apply_pose_preset(layer, (10, 20, 5, 1)) == (10, 29, 19, 1)
    neutral = layer.model_copy(update={"pose_strength": 0})
    assert _apply_pose_preset(neutral, (10, 20, 5, 1)) == (10, 20, 5, 1)

def test_unknown_pose_preset_is_rejected():
    with pytest.raises(ValueError):
        base_request(layers=[{"name": "body", "image_name": "body.png", "pose_preset": "flying", "keyframes": [{"time": 0}]}])


def test_timed_pose_transition_interpolates_with_ease_in_out():
    from app.services.character_animation import _apply_pose_preset
    layer = base_request(layers=[{
        "name": "torso", "image_name": "torso.png", "pose_role": "torso",
        "pose_keyframes": [
            {"time": 0, "preset": "standing"},
            {"time": 2, "preset": "bending", "easing": "ease_in_out"},
        ],
        "keyframes": [{"time": 0}],
    }]).layers[0]
    assert _apply_pose_preset(layer, (0, 0, 0, 1), 0) == (0, 0, 0, 1)
    assert _apply_pose_preset(layer, (0, 0, 0, 1), 1) == pytest.approx((0, 9, 14, 1))
    assert _apply_pose_preset(layer, (0, 0, 0, 1), 2) == (0, 18, 28, 1)


def test_timed_pose_transition_does_not_overshoot():
    from app.services.character_animation import _apply_pose_preset
    layer = base_request(layers=[{
        "name": "torso", "image_name": "torso.png", "pose_role": "torso",
        "pose_keyframes": [
            {"time": 0, "preset": "standing"},
            {"time": 2, "preset": "bending", "easing": "ease_in_out"},
        ],
        "keyframes": [{"time": 0}],
    }]).layers[0]
    y = _apply_pose_preset(layer, (0, 0, 0, 1), 0.5)[1]
    assert y == pytest.approx(2.8125)
    assert 0 <= y <= 18


def test_pose_keyframes_reject_duplicate_times():
    with pytest.raises(ValueError, match="unique and ascending"):
        base_request(layers=[{
            "name": "torso", "image_name": "torso.png",
            "pose_keyframes": [{"time": 1, "preset": "standing"}, {"time": 1, "preset": "sitting"}],
            "keyframes": [{"time": 0}],
        }])

def test_two_character_approach_is_synchronized_and_eased():
    from app.services.character_animation import _apply_interaction_cues
    request = base_request(duration_seconds=2, layers=[
        {"name": "alice", "image_name": "alice.png", "keyframes": [{"time": 0, "x": -100}]},
        {"name": "bob", "image_name": "bob.png", "keyframes": [{"time": 0, "x": 100}]},
    ], interaction_cues=[{"participants": ["alice", "bob"], "action": "approach", "start_time": 0, "end_time": 2, "distance": 80}])
    base = {"alice": (-100, 0, 0, 1), "bob": (100, 0, 0, 1)}
    middle = _apply_interaction_cues(base, request, 1)
    assert middle["alice"][0] == pytest.approx(-80)
    assert middle["bob"][0] == pytest.approx(80)
    assert base["alice"][0] == -100

def test_interaction_cues_validate_participants_and_timing():
    with pytest.raises(ValueError, match="Unknown interaction participant"):
        base_request(interaction_cues=[{"participants": ["body", "missing"], "action": "approach", "start_time": 0, "end_time": 1}])
    with pytest.raises(ValueError, match="cannot overlap"):
        base_request(duration_seconds=2, layers=[
            {"name": "a", "image_name": "a.png", "keyframes": [{"time": 0}]},
            {"name": "b", "image_name": "b.png", "keyframes": [{"time": 0}]},
            {"name": "c", "image_name": "c.png", "keyframes": [{"time": 0}]},
        ], interaction_cues=[
            {"participants": ["a", "b"], "action": "approach", "start_time": 0, "end_time": 1},
            {"participants": ["b", "c"], "action": "separate", "start_time": 0.5, "end_time": 1.5},
        ])

def test_interaction_cue_holds_final_offset_after_end_time():
    from app.services.character_animation import _apply_interaction_cues
    request = base_request(duration_seconds=2, layers=[
        {"name": "alice", "image_name": "alice.png", "keyframes": [{"time": 0}]},
        {"name": "bob", "image_name": "bob.png", "keyframes": [{"time": 0}]},
    ], interaction_cues=[{"participants": ["alice", "bob"], "action": "approach", "start_time": 0, "end_time": 1, "distance": 80}])
    base = {"alice": (0, 0, 0, 1), "bob": (0, 0, 0, 1)}
    at_end = _apply_interaction_cues(base, request, 1)
    after_end = _apply_interaction_cues(base, request, 1.5)
    assert at_end == after_end
    assert at_end["alice"][0] == pytest.approx(40)
    assert at_end["bob"][0] == pytest.approx(-40)


def test_layer_facing_left_mirrors_artwork_without_moving_center_pivot():
    request = base_request(layers=[{
        "name": "character", "image_name": "character.png", "facing": "left",
        "pivot_x": 0.5, "pivot_y": 0.5, "keyframes": [{"time": 0}],
    }])
    artwork = Image.new("RGBA", (20, 10))
    for x in range(20):
        for y in range(10):
            artwork.putpixel((x, y), (255, 0, 0, 255) if x < 10 else (0, 0, 255, 255))
    frame = _compose_character_frame([(request.layers[0], artwork)], request, 0)
    assert frame.getpixel((532, 960)) == (0, 0, 255)
    assert frame.getpixel((547, 960)) == (255, 0, 0)


def test_layer_facing_defaults_right_and_rejects_unknown_direction():
    assert base_request().layers[0].facing == "right"
    with pytest.raises(ValueError):
        base_request(layers=[{
            "name": "character", "image_name": "character.png",
            "facing": "up", "keyframes": [{"time": 0}],
        }])



def test_target_aware_facing_tracks_target_and_restores_authored_direction():
    from app.services.character_animation import _resolve_facing_overrides
    request = base_request(duration_seconds=2, layers=[
        {"name": "hero", "image_name": "hero.png", "facing": "right", "keyframes": [{"time": 0, "x": 100}]},
        {"name": "friend", "image_name": "friend.png", "keyframes": [{"time": 0, "x": -100}]},
    ], facing_cues=[{"character": "hero", "target": "friend", "start_time": 0, "end_time": 1}])
    transforms = {"hero": (100, 0, 0, 1), "friend": (-100, 0, 0, 1)}
    images = [(layer, Image.new("RGBA", (2, 2))) for layer in request.layers]
    assert _resolve_facing_overrides(images, transforms, request, 0.5) == {"hero": "left"}
    assert _resolve_facing_overrides(images, transforms, request, 1) == {}


def test_target_aware_facing_applies_to_all_descendant_rig_layers():
    from app.services.character_animation import _resolve_facing_overrides
    request = base_request(duration_seconds=2, layers=[
        {"name": "hero", "image_name": "hero.png", "keyframes": [{"time": 0, "x": 80}]},
        {"name": "torso", "image_name": "torso.png", "parent_layer": "hero", "keyframes": [{"time": 0}]},
        {"name": "head", "image_name": "head.png", "parent_layer": "torso", "keyframes": [{"time": 0}]},
        {"name": "other", "image_name": "other.png", "keyframes": [{"time": 0, "x": -80}]},
    ], facing_cues=[{"character": "hero", "target": "other", "start_time": 0, "end_time": 2}])
    transforms = {"hero": (80, 0, 0, 1), "torso": (80, 0, 0, 1), "head": (80, 0, 0, 1), "other": (-80, 0, 0, 1)}
    images = [(layer, Image.new("RGBA", (2, 2))) for layer in request.layers]
    assert _resolve_facing_overrides(images, transforms, request, 1) == {"hero": "left", "torso": "left", "head": "left"}


def test_facing_cues_validate_roots_targets_and_overlapping_tracks():
    with pytest.raises(ValueError, match="Unknown facing cue character"):
        base_request(facing_cues=[{"character": "body", "target": "missing", "start_time": 0, "end_time": 1}])
    with pytest.raises(ValueError, match="cannot overlap"):
        base_request(duration_seconds=2, layers=[
            {"name": "a", "image_name": "a.png", "keyframes": [{"time": 0}]},
            {"name": "b", "image_name": "b.png", "keyframes": [{"time": 0}]},
            {"name": "c", "image_name": "c.png", "keyframes": [{"time": 0}]},
        ], facing_cues=[
            {"character": "a", "target": "b", "start_time": 0, "end_time": 1},
            {"character": "a", "target": "c", "start_time": 0.5, "end_time": 1.5},
        ])


def test_head_orientation_cue_rotates_only_head_layer_with_smooth_progress():
    from app.services.character_animation import _apply_head_orientation_cues
    request = base_request(layers=[
        {"name": "body", "image_name": "body.png", "pose_role": "torso", "keyframes": [{"time": 0, "rotation": 5}]},
        {"name": "head", "image_name": "head.png", "parent_layer": "body", "pose_role": "head", "keyframes": [{"time": 0, "rotation": 2}]},
    ], head_orientation_cues=[{"layer": "head", "start_time": 0, "end_time": 2, "angle_degrees": 30, "easing": "ease_in_out"}])
    transforms = {"body": (0, 0, 5, 1), "head": (0, -20, 7, 1)}
    middle = _apply_head_orientation_cues(transforms, request, 1)
    assert middle["head"] == pytest.approx((0, -20, 22, 1))
    assert middle["body"] == transforms["body"]
    assert transforms["head"][2] == 7


def test_head_orientation_cue_is_inactive_before_and_after_its_interval():
    from app.services.character_animation import _apply_head_orientation_cues
    request = base_request(layers=[{"name": "head", "image_name": "head.png", "pose_role": "head", "keyframes": [{"time": 0}]}],
        head_orientation_cues=[{"layer": "head", "start_time": 0.5, "end_time": 1.5, "angle_degrees": -20}])
    transforms = {"head": (0, 0, 4, 1)}
    assert _apply_head_orientation_cues(transforms, request, 0.49) == transforms
    assert _apply_head_orientation_cues(transforms, request, 1.5) == transforms
    assert _apply_head_orientation_cues(transforms, request, 1.0)["head"][2] == pytest.approx(-6)


def test_head_orientation_cues_validate_head_layer_duration_and_overlap():
    with pytest.raises(ValueError, match="pose_role='head'"):
        base_request(head_orientation_cues=[{"layer": "body", "start_time": 0, "end_time": 1, "angle_degrees": 20}])
    with pytest.raises(ValueError, match="Unknown head orientation layer"):
        base_request(head_orientation_cues=[{"layer": "missing", "start_time": 0, "end_time": 1, "angle_degrees": 20}])
    with pytest.raises(ValueError, match="cannot overlap"):
        base_request(layers=[{"name": "head", "image_name": "head.png", "pose_role": "head", "keyframes": [{"time": 0}]}],
            head_orientation_cues=[
                {"layer": "head", "start_time": 0, "end_time": 1, "angle_degrees": 20},
                {"layer": "head", "start_time": 0.5, "end_time": 1.5, "angle_degrees": -20},
            ])



def test_eye_gaze_cue_offsets_only_eye_layer_with_easing():
    from app.services.character_animation import _apply_eye_gaze_cues
    request = base_request(layers=[
        {"name": "head", "image_name": "head.png", "pose_role": "head", "keyframes": [{"time": 0}]},
        {"name": "eyes", "image_name": "eyes.png", "parent_layer": "head", "pose_role": "eyes", "keyframes": [{"time": 0}]},
    ], eye_gaze_cues=[{"layer": "eyes", "start_time": 0, "end_time": 2, "x": 12, "y": -8}])
    transforms = {"head": (0, 0, 0, 1), "eyes": (4, -10, 3, 1)}
    middle = _apply_eye_gaze_cues(transforms, request, 1)
    assert middle["eyes"] == pytest.approx((10, -14, 3, 1))
    assert middle["head"] == transforms["head"]
    assert transforms["eyes"] == (4, -10, 3, 1)


def test_eye_gaze_cue_is_inactive_outside_its_interval():
    from app.services.character_animation import _apply_eye_gaze_cues
    request = base_request(layers=[{"name": "eyes", "image_name": "eyes.png", "pose_role": "eyes", "keyframes": [{"time": 0}]}],
        eye_gaze_cues=[{"layer": "eyes", "start_time": 0.5, "end_time": 1.5, "x": -10, "y": 5}])
    transforms = {"eyes": (2, 3, 0, 1)}
    assert _apply_eye_gaze_cues(transforms, request, 0.49) == transforms
    assert _apply_eye_gaze_cues(transforms, request, 1.5) == transforms
    assert _apply_eye_gaze_cues(transforms, request, 1.0)["eyes"] == pytest.approx((-3, 5.5, 0, 1))


def test_eye_gaze_cues_validate_role_layer_duration_and_overlap():
    with pytest.raises(ValueError, match="pose_role='eyes'"):
        base_request(eye_gaze_cues=[{"layer": "body", "start_time": 0, "end_time": 1, "x": 5}])
    with pytest.raises(ValueError, match="Unknown eye gaze layer"):
        base_request(eye_gaze_cues=[{"layer": "missing", "start_time": 0, "end_time": 1, "x": 5}])
    with pytest.raises(ValueError, match="cannot overlap"):
        base_request(layers=[{"name": "eyes", "image_name": "eyes.png", "pose_role": "eyes", "keyframes": [{"time": 0}]}],
            eye_gaze_cues=[
                {"layer": "eyes", "start_time": 0, "end_time": 1, "x": 10},
                {"layer": "eyes", "start_time": 0.5, "end_time": 1.5, "x": -10},
            ])



def test_eye_target_cue_tracks_moving_target_with_bounded_eased_offsets():
    from app.services.character_animation import _apply_eye_target_cues
    request = base_request(duration_seconds=2, layers=[
        {"name": "eyes", "image_name": "eyes.png", "pose_role": "eyes", "keyframes": [{"time": 0}]},
        {"name": "target", "image_name": "target.png", "keyframes": [{"time": 0}]},
    ], eye_target_cues=[{
        "layer": "eyes", "target": "target", "start_time": 0, "end_time": 2,
        "max_x": 30, "max_y": 20, "reference_distance": 160,
    }])
    transforms = {"eyes": (0, 0, 2, 1), "target": (80, -40, 0, 1)}
    middle = _apply_eye_target_cues(transforms, request, 1)
    assert middle["eyes"] == pytest.approx((7.5, -2.5, 2, 1))
    moved_target = {"eyes": (0, 0, 2, 1), "target": (400, -400, 0, 1)}
    bounded = _apply_eye_target_cues(moved_target, request, 1)
    assert bounded["eyes"] == pytest.approx((15, -10, 2, 1))
    assert transforms["eyes"] == (0, 0, 2, 1)


def test_eye_target_cue_is_inactive_outside_interval():
    from app.services.character_animation import _apply_eye_target_cues
    request = base_request(duration_seconds=2, layers=[
        {"name": "eyes", "image_name": "eyes.png", "pose_role": "eyes", "keyframes": [{"time": 0}]},
        {"name": "target", "image_name": "target.png", "keyframes": [{"time": 0}]},
    ], eye_target_cues=[{
        "layer": "eyes", "target": "target", "start_time": 0.5, "end_time": 1.5,
    }])
    transforms = {"eyes": (1, 2, 0, 1), "target": (100, 0, 0, 1)}
    assert _apply_eye_target_cues(transforms, request, 0.49) == transforms
    assert _apply_eye_target_cues(transforms, request, 1.5) == transforms


def test_eye_target_cues_validate_target_eye_role_duration_and_conflicts():
    with pytest.raises(ValueError, match="pose_role='eyes'"):
        base_request(eye_target_cues=[{"layer": "body", "target": "target", "start_time": 0, "end_time": 1}])
    with pytest.raises(ValueError, match="Unknown eye gaze target"):
        base_request(layers=[
            {"name": "eyes", "image_name": "eyes.png", "pose_role": "eyes", "keyframes": [{"time": 0}]},
        ], eye_target_cues=[{"layer": "eyes", "target": "missing", "start_time": 0, "end_time": 1}])
    with pytest.raises(ValueError, match="cannot overlap"):
        base_request(duration_seconds=2, layers=[
            {"name": "eyes", "image_name": "eyes.png", "pose_role": "eyes", "keyframes": [{"time": 0}]},
            {"name": "target", "image_name": "target.png", "keyframes": [{"time": 0}]},
        ], eye_gaze_cues=[{"layer": "eyes", "start_time": 0, "end_time": 1, "x": 5}],
           eye_target_cues=[{"layer": "eyes", "target": "target", "start_time": 0.5, "end_time": 1.5}])


def test_face_overlay_opacity_fades_in_and_out_linearly():
    from app.services.character_animation import _face_cue_opacity
    from app.models.character_animation import FaceOverlayCue
    cue = FaceOverlayCue(kind="expression", image_name="smile.png", start_time=1, end_time=5,
                         opacity=0.8, fade_in_seconds=1, fade_out_seconds=2)
    assert _face_cue_opacity(cue, 1) == pytest.approx(0)
    assert _face_cue_opacity(cue, 1.5) == pytest.approx(0.4)
    assert _face_cue_opacity(cue, 2.5) == pytest.approx(0.8)
    assert _face_cue_opacity(cue, 4) == pytest.approx(0.4)
    assert _face_cue_opacity(cue, 5) == pytest.approx(0)


def test_face_overlay_fade_durations_cannot_exceed_interval():
    from app.models.character_animation import FaceOverlayCue
    with pytest.raises(ValueError, match="fade durations cannot exceed"):
        FaceOverlayCue(kind="mouth", image_name="mouth.png", start_time=1, end_time=2,
                       fade_in_seconds=0.7, fade_out_seconds=0.5)


def test_blink_cue_closes_and_reopens_eye_layer_smoothly():
    from app.services.character_animation import _blink_vertical_scale
    request = base_request(layers=[
        {"name": "head", "image_name": "head.png", "keyframes": [{"time": 0}]},
        {"name": "eyes", "image_name": "eyes.png", "parent_layer": "head", "pose_role": "eyes", "keyframes": [{"time": 0}]},
    ], blink_cues=[{"layer": "eyes", "start_time": 0, "end_time": 1, "closed_scale": 0.08}])
    cue = request.blink_cues
    assert _blink_vertical_scale(cue, "eyes", 0) == pytest.approx(1)
    assert _blink_vertical_scale(cue, "eyes", 0.5) == pytest.approx(0.08)
    assert _blink_vertical_scale(cue, "eyes", 0.75) > 0.08
    assert _blink_vertical_scale(cue, "eyes", 1) == pytest.approx(1)
    assert _blink_vertical_scale(cue, "head", 0.5) == pytest.approx(1)


def test_blink_can_hold_eyes_closed_for_a_configured_fraction():
    from app.services.character_animation import _blink_vertical_scale
    request = base_request(layers=[
        {"name": "eyes", "image_name": "eyes.png", "pose_role": "eyes", "keyframes": [{"time": 0}]},
    ], blink_cues=[{
        "layer": "eyes", "start_time": 0, "end_time": 1,
        "closed_scale": 0.08, "hold_closed_fraction": 0.2,
    }])
    scales = [_blink_vertical_scale(request.blink_cues, "eyes", t) for t in (0.4, 0.5, 0.6)]
    assert scales == pytest.approx([0.08, 0.08, 0.08])
    assert _blink_vertical_scale(request.blink_cues, "eyes", 0.9) > 0.08


def test_blink_closed_hold_is_bounded():
    with pytest.raises(ValueError):
        base_request(layers=[
            {"name": "eyes", "image_name": "eyes.png", "pose_role": "eyes", "keyframes": [{"time": 0}]},
        ], blink_cues=[{
            "layer": "eyes", "start_time": 0, "end_time": 1,
            "hold_closed_fraction": 0.51,
        }])


def test_blink_cues_validate_eye_role_duration_and_overlap():
    with pytest.raises(ValueError, match="pose_role='eyes'"):
        base_request(blink_cues=[{"layer": "body", "start_time": 0, "end_time": 1}])
    with pytest.raises(ValueError, match="Unknown blink layer"):
        base_request(blink_cues=[{"layer": "missing", "start_time": 0, "end_time": 1}])
    with pytest.raises(ValueError, match="cannot overlap"):
        base_request(layers=[{"name": "eyes", "image_name": "eyes.png", "pose_role": "eyes", "keyframes": [{"time": 0}]}],
            blink_cues=[{"layer": "eyes", "start_time": 0, "end_time": 1}, {"layer": "eyes", "start_time": 0.5, "end_time": 1.5}])
    with pytest.raises(ValueError, match="cannot exceed"):
        base_request(blink_cues=[{"layer": "body", "start_time": 1.5, "end_time": 2.5}])


def test_facial_acting_cue_coordinates_head_gaze_and_blink():
    from app.services.character_animation import (
        _apply_facial_acting_cues,
        _facial_acting_blink_scale,
    )

    request = base_request(
        duration_seconds=2,
        layers=[
            {"name": "character", "image_name": "body.png", "keyframes": [{"time": 0}]},
            {"name": "head", "image_name": "head.png", "parent_layer": "character", "pose_role": "head", "keyframes": [{"time": 0}]},
            {"name": "eyes", "image_name": "eyes.png", "parent_layer": "head", "pose_role": "eyes", "keyframes": [{"time": 0}]},
        ],
        facial_acting_cues=[{
            "character": "character",
            "start_time": 0,
            "end_time": 2,
            "head_layer": "head",
            "head_angle_degrees": 20,
            "eye_layer": "eyes",
            "eye_x": 12,
            "eye_y": -6,
            "blink_layer": "eyes",
            "blink_at_fraction": 0.5,
            "blink_duration_fraction": 0.2,
        }],
    )
    transforms = {"character": (0, 0, 0, 1), "head": (1, 2, 3, 1), "eyes": (4, 5, 0, 1)}
    middle = _apply_facial_acting_cues(transforms, request, 1)
    assert middle["head"] == pytest.approx((1, 2, 23, 1))
    assert middle["eyes"] == pytest.approx((16, -1, 0, 1))
    assert _facial_acting_blink_scale(request.facial_acting_cues, "eyes", 1) == pytest.approx(0.08)
    assert _facial_acting_blink_scale(request.facial_acting_cues, "eyes", 0.5) == pytest.approx(1)
    assert transforms["head"] == (1, 2, 3, 1)


def test_facial_acting_cue_returns_head_and_gaze_to_authored_pose():
    from app.services.character_animation import _apply_facial_acting_cues

    request = base_request(
        layers=[
            {"name": "character", "image_name": "body.png", "keyframes": [{"time": 0}]},
            {"name": "head", "image_name": "head.png", "parent_layer": "character", "pose_role": "head", "keyframes": [{"time": 0}]},
            {"name": "eyes", "image_name": "eyes.png", "parent_layer": "head", "pose_role": "eyes", "keyframes": [{"time": 0}]},
        ],
        facial_acting_cues=[{
            "character": "character", "start_time": 0, "end_time": 2,
            "head_layer": "head", "head_angle_degrees": -15,
            "eye_layer": "eyes", "eye_x": -10,
        }],
    )
    transforms = {"character": (0, 0, 0, 1), "head": (0, 0, 5, 1), "eyes": (2, 3, 0, 1)}
    assert _apply_facial_acting_cues(transforms, request, 0) == transforms
    assert _apply_facial_acting_cues(transforms, request, 2) == transforms


def test_facial_acting_cues_validate_rig_roles_ownership_and_conflicts():
    layers = [
        {"name": "character", "image_name": "body.png", "keyframes": [{"time": 0}]},
        {"name": "head", "image_name": "head.png", "parent_layer": "character", "pose_role": "head", "keyframes": [{"time": 0}]},
        {"name": "eyes", "image_name": "eyes.png", "parent_layer": "head", "pose_role": "eyes", "keyframes": [{"time": 0}]},
        {"name": "other", "image_name": "other.png", "keyframes": [{"time": 0}]},
        {"name": "other-eyes", "image_name": "other-eyes.png", "parent_layer": "other", "pose_role": "eyes", "keyframes": [{"time": 0}]},
    ]
    cue = {
        "character": "character", "start_time": 0, "end_time": 1,
        "head_layer": "head", "eye_layer": "eyes", "blink_layer": "eyes",
    }
    with pytest.raises(ValueError, match="root character"):
        base_request(facial_acting_cues=[{**cue, "character": "head"}], layers=layers)
    with pytest.raises(ValueError, match="belong to the named root"):
        base_request(facial_acting_cues=[{**cue, "eye_layer": "other-eyes"}], layers=layers)
    with pytest.raises(ValueError, match="conflicts with an existing"):
        base_request(
            layers=layers,
            head_orientation_cues=[{"layer": "head", "start_time": 0.5, "end_time": 1.5, "angle_degrees": 10}],
            facial_acting_cues=[cue],
        )
    with pytest.raises(ValueError, match="cannot overlap"):
        base_request(
            layers=layers,
            facial_acting_cues=[cue, {**cue, "start_time": 0.5, "end_time": 1.5}],
        )


def test_layered_character_defaults_to_vertical_short_form_canvas():
    request = base_request()
    assert (request.width, request.height, request.fps) == (1080, 1920, 30)


def test_layered_character_rejects_odd_output_dimensions():
    with pytest.raises(ValueError, match="even numbers"):
        base_request(width=1081)


def test_trim_transparent_bounds_crops_padding_and_preserves_pivot():
    from app.services.character_animation import _trim_transparent_bounds

    image = Image.new("RGBA", (100, 80), (0, 0, 0, 0))
    for x in range(20, 80):
        for y in range(10, 70):
            image.putpixel((x, y), (255, 0, 0, 255))

    cropped, pivot_x, pivot_y = _trim_transparent_bounds(image, 0.5, 0.5)

    assert cropped.size == (60, 60)
    assert pivot_x == pytest.approx(30 / 60)
    assert pivot_y == pytest.approx(30 / 60)
    assert cropped.getchannel("A").getbbox() == (0, 0, 60, 60)


def test_trim_transparent_bounds_adjusts_off_center_pivot():
    from app.services.character_animation import _trim_transparent_bounds

    image = Image.new("RGBA", (100, 80), (0, 0, 0, 0))
    image.putpixel((20, 10), (255, 0, 0, 255))
    image.putpixel((79, 69), (255, 0, 0, 255))

    cropped, pivot_x, pivot_y = _trim_transparent_bounds(image, 0.25, 0.25)

    assert cropped.size == (60, 60)
    assert pivot_x == pytest.approx((25 - 20) / 60)
    assert pivot_y == pytest.approx((20 - 10) / 60)


def test_trim_transparent_bounds_keeps_fully_transparent_images_stable():
    from app.services.character_animation import _trim_transparent_bounds

    image = Image.new("RGBA", (32, 24), (255, 0, 0, 0))

    cropped, pivot_x, pivot_y = _trim_transparent_bounds(image, 0.2, 0.7)

    assert cropped.size == (32, 24)
    assert (pivot_x, pivot_y) == pytest.approx((0.2, 0.7))


def test_composition_trims_padding_without_shifting_visible_character():
    from app.services.character_animation import _trim_transparent_bounds

    request = base_request(layers=[{
        "name": "character", "image_name": "character.png",
        "pivot_x": 0.5, "pivot_y": 0.5, "keyframes": [{"time": 0}],
    }], width=1080, height=1920)
    padded = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
    for x in range(40, 60):
        for y in range(40, 60):
            padded.putpixel((x, y), (255, 0, 0, 255))

    cropped, px, py = _trim_transparent_bounds(padded, 0.5, 0.5)
    assert cropped.size == (20, 20)
    assert (px, py) == pytest.approx((0.5, 0.5))
    frame = _compose_character_frame([(request.layers[0], padded)], request, 0)
    assert frame.getpixel((540, 960)) == (255, 0, 0)
    assert frame.getpixel((520, 960)) == (0, 0, 0)



def test_measure_layer_visible_bounds_returns_normalized_alpha_rectangle():
    from app.services.character_animation import _measure_layer_visible_bounds

    layer = base_request().layers[0]
    image = Image.new("RGBA", (20, 10), (255, 0, 0, 255))
    bounds = _measure_layer_visible_bounds(layer, image, (0, 0, 0, 1), 100, 100)

    assert bounds.left == pytest.approx(0.4)
    assert bounds.top == pytest.approx(0.45)
    assert bounds.right == pytest.approx(0.6)
    assert bounds.bottom == pytest.approx(0.55)


def test_measure_layer_visible_bounds_accounts_for_rotation_and_trim():
    from app.services.character_animation import _measure_layer_visible_bounds

    layer = base_request().layers[0]
    image = Image.new("RGBA", (40, 30), (0, 0, 0, 0))
    for x in range(10, 30):
        for y in range(10, 20):
            image.putpixel((x, y), (255, 0, 0, 255))
    bounds = _measure_layer_visible_bounds(layer, image, (0, 0, 90, 1), 100, 100)

    assert bounds.width == pytest.approx(0.1, abs=0.02)
    assert bounds.height == pytest.approx(0.2, abs=0.02)


def test_measure_layer_visible_bounds_returns_none_when_not_visible():
    from app.services.character_animation import _measure_layer_visible_bounds

    layer = base_request().layers[0]
    transparent = Image.new("RGBA", (20, 10), (0, 0, 0, 0))
    assert _measure_layer_visible_bounds(layer, transparent, (0, 0, 0, 1), 100, 100) is None

    visible = Image.new("RGBA", (20, 10), (255, 0, 0, 255))
    assert _measure_layer_visible_bounds(layer, visible, (1000, 0, 0, 1), 100, 100) is None



def test_measure_character_visible_bounds_unions_root_and_descendant_layers():
    from app.services.character_animation import _measure_character_visible_bounds

    request = LayeredCharacterRequest.model_validate({
        "duration_seconds": 2,
        "layers": [
            {"name": "hero", "image_name": "body.png", "keyframes": [{"time": 0}]},
            {"name": "hero-arm", "image_name": "arm.png", "parent_layer": "hero",
             "keyframes": [{"time": 0, "x": 30}]},
            {"name": "rival", "image_name": "rival.png", "keyframes": [{"time": 0, "x": 50}]},
        ],
    })
    images = [
        (request.layers[0], Image.new("RGBA", (20, 20), "red")),
        (request.layers[1], Image.new("RGBA", (10, 10), "green")),
        (request.layers[2], Image.new("RGBA", (20, 20), "blue")),
    ]
    from app.services.character_animation import _resolve_layer_transforms
    transforms = _resolve_layer_transforms(images, 0)
    bounds = _measure_character_visible_bounds(images, transforms, 200, 100)

    assert set(bounds) == {"hero", "rival"}
    assert bounds["hero"].left == pytest.approx(0.45)
    assert bounds["hero"].right == pytest.approx(0.675)
    assert bounds["rival"].left == pytest.approx(0.70)
    assert bounds["rival"].right == pytest.approx(0.80)


def test_measure_character_visible_bounds_omits_rigs_without_visible_pixels():
    from app.services.character_animation import _measure_character_visible_bounds

    request = base_request()
    transparent = Image.new("RGBA", (20, 20), (0, 0, 0, 0))
    assert _measure_character_visible_bounds(
        [(request.layers[0], transparent)],
        {"body": (0, 0, 0, 1)},
        100,
        100,
    ) == {}



def test_rendered_character_composition_accepts_separated_rigs_inside_safe_area():
    from app.services.character_animation import _validate_rendered_character_composition

    request = LayeredCharacterRequest.model_validate({
        "duration_seconds": 2,
        "layers": [
            {"name": "left", "image_name": "left.png", "keyframes": [{"time": 0, "x": -180}]},
            {"name": "right", "image_name": "right.png", "keyframes": [{"time": 0, "x": 180}]},
        ],
    })
    artwork = Image.new("RGBA", (120, 240), (255, 0, 0, 255))
    layers = [(layer, artwork) for layer in request.layers]

    assert _validate_rendered_character_composition(layers, request, 0) == ()


def test_rendered_character_composition_reports_overlap_between_root_rigs():
    from app.services.character_animation import _validate_rendered_character_composition

    request = LayeredCharacterRequest.model_validate({
        "duration_seconds": 2,
        "layers": [
            {"name": "first", "image_name": "first.png", "keyframes": [{"time": 0, "x": -20}]},
            {"name": "second", "image_name": "second.png", "keyframes": [{"time": 0, "x": 20}]},
        ],
    })
    artwork = Image.new("RGBA", (200, 300), (255, 0, 0, 255))
    layers = [(layer, artwork) for layer in request.layers]

    issues = _validate_rendered_character_composition(layers, request, 0)
    assert "first/second: overlapping subject bounds" in issues


def test_rendered_character_composition_reports_root_rig_outside_safe_area():
    from app.services.character_animation import _validate_rendered_character_composition

    request = base_request(layers=[{
        "name": "hero", "image_name": "hero.png",
        "keyframes": [{"time": 0, "y": -360}],
    }])
    artwork = Image.new("RGBA", (120, 240), (255, 0, 0, 255))

    from app.services.vertical_layout import VerticalSafeArea

    issues = _validate_rendered_character_composition(
        [(request.layers[0], artwork)],
        request,
        0,
        safe_area=VerticalSafeArea(top=0.45, bottom=0.45),
    )
    assert "hero: outside portrait safe area" in issues


def _run_render_with_composition_flag(monkeypatch, tmp_path, enabled):
    from io import BytesIO
    from types import SimpleNamespace
    import app.services.character_animation as service

    asset_dir = tmp_path / "assets"
    asset_dir.mkdir()
    Image.new("RGBA", (8, 8), (255, 0, 0, 255)).save(asset_dir / "body.png")

    class FakeProcess:
        def __init__(self, *args, **kwargs):
            self.stdin = BytesIO()
            self.stdout = None
            self.stderr = BytesIO()
            self._returncode = 0

        def wait(self):
            return self._returncode

        def poll(self):
            return self._returncode

    monkeypatch.setattr(service, "get_settings", lambda: SimpleNamespace(media_dir=tmp_path))
    monkeypatch.setattr(service.shutil, "which", lambda _: "/usr/bin/ffmpeg")
    monkeypatch.setattr(service.subprocess, "Popen", FakeProcess)
    calls = []
    transform_calls = []
    monkeypatch.setattr(
        service,
        "_resolve_frame_transforms",
        lambda layers, request, t: transform_calls.append(t) or {"body": (0, 0, 0, 1)},
    )
    monkeypatch.setattr(
        service,
        "_validate_rendered_character_composition",
        lambda layers, request, t, **kwargs: calls.append(t) or ("hero: diagnostic",),
    )
    monkeypatch.setattr(
        service,
        "_compose_character_frame",
        lambda layers, request, t, face_images=(), resolved_transforms=None: Image.new("RGB", (request.width, request.height)),
    )

    request = base_request(duration_seconds=1, fps=12, validate_composition=enabled)
    result = service.render_layered_character(request)
    return result, calls, transform_calls


def test_render_layered_character_skips_composition_validation_by_default(monkeypatch, tmp_path):
    result, calls, transform_calls = _run_render_with_composition_flag(monkeypatch, tmp_path, False)

    assert calls == []
    assert transform_calls == []
    assert result["composition_validation_enabled"] is False
    assert result["composition_warnings"] == []


def test_render_layered_character_collects_composition_warnings_when_enabled(monkeypatch, tmp_path):
    result, calls, transform_calls = _run_render_with_composition_flag(monkeypatch, tmp_path, True)

    expected_times = [frame / 12 for frame in range(12)]
    assert calls == pytest.approx(expected_times)
    assert transform_calls == pytest.approx(expected_times)
    assert result["composition_validation_enabled"] is True
    assert result["composition_warnings"] == ["hero: diagnostic"]


def test_shared_frame_transforms_preserve_composed_pixels_and_diagnostics():
    from app.services.character_animation import (
        _compose_character_frame,
        _resolve_frame_transforms,
        _validate_rendered_character_composition,
    )

    request = LayeredCharacterRequest.model_validate({
        "duration_seconds": 2,
        "layers": [
            {
                "name": "hero",
                "image_name": "hero.png",
                "keyframes": [
                    {"time": 0, "x": -12, "y": 8, "rotation": -4},
                    {"time": 1, "x": 18, "y": -6, "rotation": 9},
                ],
            },
            {
                "name": "rival",
                "image_name": "rival.png",
                "keyframes": [{"time": 0, "x": 170}],
            },
        ],
    })
    artwork = Image.new("RGBA", (64, 96), (220, 30, 40, 255))
    layers = [(layer, artwork) for layer in request.layers]
    time_value = 0.4

    resolved = _resolve_frame_transforms(layers, request, time_value)
    legacy_frame = _compose_character_frame(layers, request, time_value)
    shared_frame = _compose_character_frame(
        layers, request, time_value, resolved_transforms=resolved
    )
    legacy_warnings = _validate_rendered_character_composition(
        layers, request, time_value
    )
    shared_warnings = _validate_rendered_character_composition(
        layers, request, time_value, resolved_transforms=resolved
    )

    assert list(shared_frame.getdata()) == list(legacy_frame.getdata())
    assert shared_warnings == legacy_warnings
