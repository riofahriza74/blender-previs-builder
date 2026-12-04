"""Headless Blender verification suite for Previs Builder add-on."""

import json
import math
import os
import sys
import bpy

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_DIR)

import previs_builder

OUT_DIR = "/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/9a4f3620-130d-46d9-a716-41a42e7c5ab9/scratch/renders"
os.makedirs(OUT_DIR, exist_ok=True)


def assert_close(a, b, tol=1e-3, msg=""):
    if abs(a - b) > tol:
        raise AssertionError(f"{msg}: expected {b}, got {a} (diff={abs(a - b)})")


def render_quick_cycles(filepath: str, frame: int, width=640, height=360, samples=12):
    scene = bpy.context.scene
    scene.frame_set(frame)
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = False
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = filepath
    bpy.ops.render.render(write_still=True)
    assert os.path.isfile(filepath) and os.path.getsize(filepath) > 1000, f"Render missing: {filepath}"


def run_tests():
    # 1. Register add-on
    previs_builder.register()
    assert hasattr(bpy.context.scene, "previs_builder"), "PropertyGroup not registered"
    print("[PASS] Add-on registered cleanly.")

    # 2. Test JSON parser with Gemini markdown fence + prose
    fenced = 'Ini blueprint scene-nya:\n```json\n{"scene": {"name": "Test"}, "props": []}\n```\nSemoga membantu!'
    parsed = previs_builder.parse_json_payload(fenced)
    assert parsed["scene"]["name"] == "Test"
    print("[PASS] Markdown-fenced JSON parsing works.")

    # 3. Test Cafe Scene (grounding, stacking, sit + walk + wave, OTS camera)
    with open(os.path.join(REPO_DIR, "examples", "01_cafe_meeting.json"), "r", encoding="utf-8") as f:
        cafe_data = json.load(f)
    msg = previs_builder.build_scene_from_data(bpy.context, cafe_data)
    print(f"[INFO] {msg}")

    table = bpy.data.objects["Prop_table_1"]
    laptop = bpy.data.objects["Prop_laptop_1"]
    cup = bpy.data.objects["Prop_cup_1"]
    assert_close(table.location.z, 0.0, 1e-4, "Table Z grounded")
    assert_close(laptop.location.z, 0.75, 1e-3, "Laptop stacked on table top")
    assert_close(cup.location.z, 0.75, 1e-3, "Cup stacked on table top")

    budi = bpy.data.objects["Char_Budi"]
    andi = bpy.data.objects["Char_Andi"]
    assert budi.type == "ARMATURE" and len(budi.pose.bones) == 13, f"Unexpected bones: {len(budi.pose.bones)}"

    bpy.context.scene.frame_set(1)
    budi_pos_f1 = budi.matrix_world.translation.copy()
    thigh_rot_f1 = budi.pose.bones["thigh_L"].rotation_euler.x
    bpy.context.scene.frame_set(42)
    budi_pos_f42 = budi.matrix_world.translation.copy()
    thigh_rot_f42 = budi.pose.bones["thigh_L"].rotation_euler.x
    assert (budi_pos_f42 - budi_pos_f1).length > 0.5, "Budi did not walk!"
    assert abs(thigh_rot_f42 - thigh_rot_f1) > 0.05 or abs(thigh_rot_f42) > 0.05, "Budi leg bones did not animate!"

    # Check Andi sitting pose
    bpy.context.scene.frame_set(10)
    andi_thigh_x = math.degrees(andi.pose.bones["thigh_L"].rotation_euler.x)
    assert andi_thigh_x > 60.0, f"Andi not sitting properly: thigh_L.x={andi_thigh_x}"
    print("[PASS] Cafe scene grounding, stacking, walk/sit skeletal animations verified.")

    assert "Cube" not in bpy.data.objects, "Default Cube was not removed!"
    # Render Cafe Shaded (frame 40: Budi walking) & (frame 115: both waving!) + Depth Map
    previs_builder.apply_render_mode(bpy.context, "SHADED")
    render_quick_cycles(os.path.join(OUT_DIR, "cafe_shaded_walk.png"), frame=40)
    render_quick_cycles(os.path.join(OUT_DIR, "cafe_shaded_wave.png"), frame=115)

    pui = bpy.context.scene.previs_builder
    previs_builder.apply_render_mode(bpy.context, "DEPTH", depth_near=pui.depth_near, depth_far=pui.depth_far)
    render_quick_cycles(os.path.join(OUT_DIR, "cafe_depth_wave.png"), frame=115)
    print("[PASS] Cafe Shaded & Depth Map rendered.")

    # 4. Test Street Car Chase Scene (moving cars + chase cam)
    with open(os.path.join(REPO_DIR, "examples", "02_street_chase.json"), "r", encoding="utf-8") as f:
        chase_data = json.load(f)
    msg = previs_builder.build_scene_from_data(bpy.context, chase_data)
    print(f"[INFO] {msg}")
    car = bpy.data.objects["Prop_hero_car"]
    bpy.context.scene.frame_set(1)
    c1 = car.matrix_world.translation.copy()
    bpy.context.scene.frame_set(72)
    c72 = car.matrix_world.translation.copy()
    assert (c72 - c1).length > 10.0, "Hero car did not move along waypoints!"
    previs_builder.apply_render_mode(bpy.context, "SHADED")
    render_quick_cycles(os.path.join(OUT_DIR, "chase_shaded_mid.png"), frame=72)
    print("[PASS] Street car chase motion & render verified.")

    # 5. Test Dialogue Scene
    with open(os.path.join(REPO_DIR, "examples", "03_dialogue_room.json"), "r", encoding="utf-8") as f:
        dlg_data = json.load(f)
    msg = previs_builder.build_scene_from_data(bpy.context, dlg_data)
    print(f"[INFO] {msg}")
    previs_builder.apply_render_mode(bpy.context, "SHADED")
    render_quick_cycles(os.path.join(OUT_DIR, "dialogue_shaded_point.png"), frame=96)
    print("[PASS] Dialogue scene verified & rendered.")

    # 6. Test Clear & Unregister
    previs_builder.clear_previs_collection()
    col = bpy.data.collections.get(previs_builder.COLLECTION_NAME)
    assert col is None or len(col.objects) == 0, "Clear did not remove all previs objects!"
    previs_builder.unregister()
    print("[PASS] Clear & unregister clean. ALL TESTS PASSED!")


if __name__ == "__main__":
    run_tests()
