bl_info = {
    "name": "Previs Builder (Gemini JSON to 3D)",
    "author": "Previs Builder",
    "version": (1, 1, 0),
    "blender": (4, 0, 0),
    "location": "View3D > Sidebar (N) > Previs Builder",
    "description": "Turn Gemini/LLM scene JSON into animated 3D previs scenes (environments, rigged characters, props, camera & V2V render modes).",
    "category": "3D View",
}

import json
import math
import os
import re
import bpy
import bmesh
from mathutils import Euler, Matrix, Vector


# =============================================================================
# CONSTANTS & GEMINI SYSTEM PROMPT
# =============================================================================

COLLECTION_NAME = "Previs_Scene"
MAT_CLAY_NAME = "Previs_Override_Clay"
MAT_DEPTH_NAME = "Previs_Override_Depth"

GEMINI_SYSTEM_PROMPT = r"""Kamu adalah Director & 3D Pre-Visualization Layout Artist.
Tugasmu: terjemahkan cerita/skenario dari user menjadi JSON Blueprint 3D yang VALID untuk Blender Add-on "Previs Builder".

ATURAN WAJIB:
1. Jawab HANYA dalam satu blok kode ```json ... ``` tanpa penjelasan tambahan di luar JSON (kecuali diminta).
2. Sistem koordinat (satuan METER, Blender Z-Up):
   - X = Kanan (+X) / Kiri (-X)
   - Y = Depan/Masuk ke dalam ruangan (+Y adalah dinding belakang, -Y adalah sisi depan/kamera)
   - Z = Atas (+Z, lantai selalu Z = 0.0)
   - rotation_z = derajat (0 = menghadap +Y, 180 = menghadap -Y, -90 = menghadap +X, 90 = menghadap -X).
3. Grounding & Relasi Spasial (agar objek tidak melayang atau bertabrakan):
   - Untuk benda di atas meja/counter/sofa, WAJIB pakai `"place_on": "<prop_id>"` dan `"offset": [dx, dy]`.
   - Untuk prop yang ditaruh di dekat prop lain, boleh pakai `"place_relative": {"target": "<prop_id>", "relation": "in_front_of|behind|left_of|right_of", "distance": 0.7}`.
   - Semua posisi di lantai pakai Z = 0.0.
4. Gunakan tipe yang didukung:
   - environment.type: "indoor_room", "street", "outdoor", "stage"
   - environment.lighting: "daylight", "golden_hour", "moody_night", "studio", "dramatic_horror"
   - props[].type: "table", "round_table", "desk", "chair", "stool", "sofa", "bed", "bookshelf", "counter", "laptop", "monitor", "cup", "bottle", "book", "phone", "lamp", "plant", "box", "briefcase", "tv", "car", "sports_car", "suv", "truck", "motorcycle", "tree", "street_lamp", "bench", "building", "pillar", "door", "window", "barrel", "barrier", "cube"
   - characters[].actions[].type: "idle", "walk", "run", "sit", "stand_up", "talk", "wave", "point", "crouch", "look_around", "punch", "fall", "jump", "celebrate", "drive"
   - camera.preset: "wide", "medium", "close_up", "over_the_shoulder", "low_angle", "high_angle", "side_tracking", "chase_cam", "custom"
   - camera.movement: "static", "dolly_in", "dolly_out", "truck_left", "truck_right", "orbit_left", "orbit_right", "crane_up", "crane_down", "pan_left", "pan_right", "follow"
5. Warna gunakan RGB array 0.0 sampai 1.0, contoh: [0.8, 0.2, 0.2] untuk merah.
6. Selalu sertakan "v2v_prompt" dalam bahasa Inggris yang detail untuk dipakai di AI Video-to-Video (Artlist / Kling / Runway / ComfyUI).

CONTOH FORMAT JSON:
```json
{
  "scene": {
    "name": "Adegan Kafe Malam",
    "fps": 24,
    "duration_sec": 6.0,
    "aspect_ratio": "16:9",
    "environment": {
      "type": "indoor_room",
      "width": 8.0,
      "depth": 8.0,
      "height": 3.2,
      "lighting": "moody_night",
      "floor_color": [0.22, 0.16, 0.12],
      "wall_color": [0.30, 0.27, 0.24],
      "openings": [
        {"type": "door", "wall": "back", "offset": 0.0, "width": 1.0, "height": 2.1},
        {"type": "window", "wall": "right", "offset": 0.5, "width": 2.2, "height": 1.4}
      ]
    }
  },
  "props": [
    {
      "id": "table_1",
      "type": "table",
      "position": [0.0, 0.5, 0.0],
      "rotation_z": 0,
      "scale": [1.4, 0.8, 0.75],
      "color": [0.42, 0.25, 0.14]
    },
    {
      "id": "chair_1",
      "type": "chair",
      "place_relative": {"target": "table_1", "relation": "in_front_of", "distance": 0.7},
      "face_target": "table_1",
      "color": [0.30, 0.18, 0.10]
    },
    {
      "id": "laptop_1",
      "type": "laptop",
      "place_on": "table_1",
      "offset": [-0.2, 0.0],
      "rotation_z": 180
    },
    {
      "id": "cup_1",
      "type": "cup",
      "place_on": "table_1",
      "offset": [0.35, 0.1]
    }
  ],
  "characters": [
    {
      "id": "andi",
      "name": "Andi",
      "height": 1.75,
      "shirt_color": [0.18, 0.42, 0.78],
      "pants_color": [0.15, 0.18, 0.24],
      "skin_color": [0.82, 0.65, 0.52],
      "start_position": [0.0, -0.2, 0.0],
      "face_target": "budi",
      "actions": [
        {"type": "sit", "start_sec": 0.0, "end_sec": 3.8, "target_prop": "chair_1"},
        {"type": "wave", "start_sec": 3.8, "end_sec": 6.0, "seated": true, "face_target": "budi"}
      ]
    },
    {
      "id": "budi",
      "name": "Budi",
      "height": 1.78,
      "shirt_color": [0.80, 0.22, 0.22],
      "pants_color": [0.16, 0.16, 0.18],
      "start_position": [0.0, 3.6, 0.0],
      "actions": [
        {"type": "walk", "start_sec": 0.0, "end_sec": 3.5, "to_position": [0.7, 1.4, 0.0]},
        {"type": "wave", "start_sec": 3.5, "end_sec": 6.0, "face_target": "andi"}
      ]
    }
  ],
  "camera": {
    "lens_mm": 35,
    "preset": "over_the_shoulder",
    "from_character": "andi",
    "subject": "budi",
    "movement": "dolly_in",
    "handheld_shake": 0.04
  },
  "v2v_prompt": "Cinematic night cafe interior, warm tungsten practical lighting, shallow depth of field, 35mm film grain, realistic Indonesian young men in casual clothing, moody atmosphere, 4k photorealistic."
}
```

Untuk prop bergerak (seperti mobil kejar-kejaran), tambahkan `"motion"` pada prop:
`"motion": {"start_sec": 0.0, "end_sec": 6.0, "waypoints": [[0, -15, 0], [0, 5, 0], [2, 25, 0]]}`
Untuk beberapa shot dalam 1 video, boleh tambahkan array `"shots": [{"start_sec": 0, "end_sec": 3, "preset": "wide", ...}, {"start_sec": 3, "end_sec": 6, "preset": "close_up", ...}]` di dalam `"camera"`.

Sekarang, ubah skenario berikut menjadi JSON Blueprint:
"""

SAMPLE_SCENES = {
    "CAFE": {
        "scene": {
            "name": "Adegan Kafe Malam",
            "fps": 24,
            "duration_sec": 6.0,
            "aspect_ratio": "16:9",
            "environment": {
                "type": "indoor_room",
                "width": 8.0,
                "depth": 8.0,
                "height": 3.2,
                "lighting": "moody_night",
                "floor_color": [0.22, 0.16, 0.12],
                "wall_color": [0.28, 0.25, 0.22],
                "openings": [
                    {"type": "door", "wall": "back", "offset": 0.0, "width": 1.0, "height": 2.1},
                    {"type": "window", "wall": "right", "offset": 0.5, "width": 2.2, "height": 1.4},
                ],
            },
        },
        "props": [
            {
                "id": "table_1",
                "type": "table",
                "position": [0.0, 0.5, 0.0],
                "rotation_z": 0,
                "scale": [1.4, 0.8, 0.75],
                "color": [0.42, 0.25, 0.14],
            },
            {
                "id": "chair_1",
                "type": "chair",
                "place_relative": {"target": "table_1", "relation": "in_front_of", "distance": 0.72},
                "face_target": "table_1",
                "color": [0.30, 0.18, 0.10],
            },
            {
                "id": "chair_2",
                "type": "chair",
                "place_relative": {"target": "table_1", "relation": "behind", "distance": 0.72},
                "face_target": "table_1",
                "color": [0.30, 0.18, 0.10],
            },
            {"id": "laptop_1", "type": "laptop", "place_on": "table_1", "offset": [-0.22, 0.0], "rotation_z": 180},
            {"id": "cup_1", "type": "cup", "place_on": "table_1", "offset": [0.35, 0.12]},
            {"id": "lamp_1", "type": "lamp", "position": [-3.0, 3.0, 0.0]},
            {"id": "plant_1", "type": "plant", "position": [3.0, 3.1, 0.0]},
        ],
        "characters": [
            {
                "id": "andi",
                "name": "Andi",
                "height": 1.75,
                "shirt_color": [0.18, 0.42, 0.78],
                "pants_color": [0.15, 0.18, 0.24],
                "skin_color": [0.82, 0.65, 0.52],
                "start_position": [0.0, -0.22, 0.0],
                "face_target": "budi",
                "actions": [
                    {"type": "sit", "start_sec": 0.0, "end_sec": 3.8, "target_prop": "chair_1"},
                    {"type": "wave", "start_sec": 3.8, "end_sec": 6.0, "seated": True, "face_target": "budi"},
                ],
            },
            {
                "id": "budi",
                "name": "Budi",
                "height": 1.78,
                "shirt_color": [0.80, 0.22, 0.22],
                "pants_color": [0.16, 0.16, 0.18],
                "start_position": [0.0, 3.5, 0.0],
                "actions": [
                    {"type": "walk", "start_sec": 0.0, "end_sec": 3.5, "to_position": [0.85, 1.35, 0.0]},
                    {"type": "wave", "start_sec": 3.5, "end_sec": 6.0, "face_target": "andi"},
                ],
            },
        ],
        "camera": {
            "lens_mm": 35,
            "preset": "over_the_shoulder",
            "from_character": "andi",
            "subject": "budi",
            "movement": "dolly_in",
            "handheld_shake": 0.03,
        },
        "v2v_prompt": "Cinematic moody night cafe interior, warm tungsten lamps, shallow depth of field, 35mm anamorphic lens, realistic young men meeting at a wooden coffee table, steam rising from coffee mug, photorealistic 4k.",
    },
    "CAR_CHASE": {
        "scene": {
            "name": "Aksi Kejar-Kejaran Mobil Malam",
            "fps": 24,
            "duration_sec": 6.0,
            "aspect_ratio": "16:9",
            "environment": {
                "type": "street",
                "width": 16.0,
                "depth": 70.0,
                "lighting": "moody_night",
            },
        },
        "props": [
            {
                "id": "hero_car",
                "type": "sports_car",
                "position": [-1.8, -18.0, 0.0],
                "color": [0.85, 0.14, 0.14],
                "motion": {
                    "start_sec": 0.0,
                    "end_sec": 6.0,
                    "waypoints": [[-1.8, -18.0, 0.0], [1.4, 2.0, 0.0], [-1.2, 24.0, 0.0]],
                },
            },
            {
                "id": "police_car",
                "type": "suv",
                "position": [-1.8, -26.5, 0.0],
                "color": [0.12, 0.22, 0.55],
                "motion": {
                    "start_sec": 0.0,
                    "end_sec": 6.0,
                    "waypoints": [[-1.8, -26.5, 0.0], [1.0, -6.5, 0.0], [-1.0, 16.0, 0.0]],
                },
            },
            {"id": "barrier_1", "type": "barrier", "position": [-2.2, 1.5, 0.0], "rotation_z": 12},
            {"id": "bench_1", "type": "bench", "position": [5.8, 3.0, 0.0], "rotation_z": 90},
        ],
        "characters": [
            {
                "id": "pedestrian",
                "name": "Pejalan Kaki",
                "height": 1.72,
                "shirt_color": [0.90, 0.72, 0.18],
                "pants_color": [0.15, 0.15, 0.20],
                "start_position": [5.2, 1.0, 0.0],
                "actions": [
                    {"type": "walk", "start_sec": 0.0, "end_sec": 2.5, "to_position": [5.2, 4.5, 0.0]},
                    {"type": "look_around", "start_sec": 2.5, "end_sec": 6.0, "face_target": "hero_car"},
                ],
            }
        ],
        "camera": {
            "lens_mm": 28,
            "preset": "chase_cam",
            "subject": "hero_car",
            "movement": "follow",
            "handheld_shake": 0.08,
        },
        "v2v_prompt": "High-octane cinematic night street car chase, red sports car weaving past barriers pursued by dark police SUV with flashing lights, wet asphalt reflections, neon city glow, dynamic tracking camera, Hollywood action movie look.",
    },
    "DIALOGUE": {
        "scene": {
            "name": "Konfrontasi Ruang Kantor",
            "fps": 24,
            "duration_sec": 6.0,
            "aspect_ratio": "16:9",
            "environment": {
                "type": "indoor_room",
                "width": 7.0,
                "depth": 6.5,
                "height": 3.0,
                "lighting": "golden_hour",
                "openings": [
                    {"type": "window", "wall": "back", "offset": 0.0, "width": 3.0, "height": 1.6},
                ],
            },
        },
        "props": [
            {"id": "desk_1", "type": "desk", "position": [0.0, 1.6, 0.0], "scale": [1.8, 0.85, 0.76]},
            {"id": "monitor_1", "type": "monitor", "place_on": "desk_1", "offset": [0.0, 0.1], "rotation_z": 180},
            {"id": "bookshelf_1", "type": "bookshelf", "position": [-3.0, 2.5, 0.0], "rotation_z": -90},
            {"id": "sofa_1", "type": "sofa", "position": [2.4, 0.0, 0.0], "rotation_z": 90},
        ],
        "characters": [
            {
                "id": "boss",
                "name": "Raka",
                "height": 1.80,
                "shirt_color": [0.14, 0.16, 0.22],
                "pants_color": [0.10, 0.10, 0.12],
                "start_position": [-0.9, 0.2, 0.0],
                "face_target": "sinta",
                "actions": [
                    {"type": "talk", "start_sec": 0.0, "end_sec": 3.0, "face_target": "sinta"},
                    {"type": "point", "start_sec": 3.0, "end_sec": 6.0, "face_target": "sinta"},
                ],
            },
            {
                "id": "sinta",
                "name": "Sinta",
                "height": 1.66,
                "shirt_color": [0.76, 0.30, 0.42],
                "pants_color": [0.18, 0.20, 0.25],
                "start_position": [1.0, 0.2, 0.0],
                "face_target": "boss",
                "actions": [
                    {"type": "idle", "start_sec": 0.0, "end_sec": 2.5, "face_target": "boss"},
                    {"type": "walk", "start_sec": 2.5, "end_sec": 4.2, "to_position": [0.25, 0.2, 0.0]},
                    {"type": "talk", "start_sec": 4.2, "end_sec": 6.0, "face_target": "boss"},
                ],
            },
        ],
        "camera": {
            "lens_mm": 50,
            "preset": "medium",
            "subject": "boss",
            "movement": "orbit_right",
            "handheld_shake": 0.02,
        },
        "v2v_prompt": "Dramatic golden hour modern office confrontation, warm sunset light streaming through blinds, 50mm cinematic lens, shallow depth of field, tense business drama film still in motion, 4k photorealistic.",
    },
}


# =============================================================================
# COMPATIBILITY & UTILITY HELPERS (Blender 4.0 - 5.x Safe)
# =============================================================================

def clamp(val, lo, hi):
    return max(lo, min(hi, val))


def vec3(val, default=(0.0, 0.0, 0.0)):
    if isinstance(val, (list, tuple)) and len(val) >= 3:
        return Vector((float(val[0]), float(val[1]), float(val[2])))
    if isinstance(val, (list, tuple)) and len(val) == 2:
        return Vector((float(val[0]), float(val[1]), float(default[2])))
    return Vector(default)


def rgba(val, default=(0.6, 0.6, 0.6)):
    if isinstance(val, (list, tuple)) and len(val) >= 3:
        r, g, b = float(val[0]), float(val[1]), float(val[2])
        if r > 1.0 or g > 1.0 or b > 1.0:
            r, g, b = r / 255.0, g / 255.0, b / 255.0
        a = float(val[3]) if len(val) >= 4 else 1.0
        return (clamp(r, 0.0, 1.0), clamp(g, 0.0, 1.0), clamp(b, 0.0, 1.0), clamp(a, 0.0, 1.0))
    return (default[0], default[1], default[2], 1.0)


def look_at_yaw(src: Vector, dst: Vector) -> float:
    """Return Z-rotation in radians so local +Y faces from src toward dst."""
    dx = dst.x - src.x
    dy = dst.y - src.y
    if abs(dx) < 1e-6 and abs(dy) < 1e-6:
        return 0.0
    return math.atan2(dy, dx) - math.pi / 2.0


def parse_json_payload(raw_text: str) -> dict:
    """Extract and parse JSON even if wrapped in markdown fences or prose."""
    if not raw_text or not raw_text.strip():
        raise ValueError("Clipboard / teks kosong. Copy dulu hasil JSON dari Gemini.")

    text = raw_text.strip()

    # Try fenced ```json ... ``` first
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text, re.IGNORECASE)
    if fence_match:
        text = fence_match.group(1).strip()

    # Fallback: find outermost { ... }
    if not text.startswith("{"):
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            text = text[start : end + 1]

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Format JSON tidak valid (baris {exc.lineno}, kolom {exc.colno}): {exc.msg}") from exc

    if not isinstance(data, dict):
        raise ValueError("JSON harus berupa objek root { ... }.")
    return data


def get_best_eevee_engine(scene) -> str:
    items = [item.identifier for item in scene.render.bl_rna.properties["engine"].enum_items]
    for candidate in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE", "BLENDER_WORKBENCH", "CYCLES"):
        if candidate in items:
            return candidate
    return items[0]


def iter_action_fcurves(action):
    """Iterate F-Curves safely across Blender 4.x and 5.x layered/slotted actions."""
    if action is None:
        return
    fcurves = getattr(action, "fcurves", None)
    if fcurves:
        for fc in fcurves:
            yield fc
        return
    layers = getattr(action, "layers", None)
    if layers:
        for layer in layers:
            for strip in getattr(layer, "strips", []):
                for bag in getattr(strip, "channelbags", []):
                    for fc in getattr(bag, "fcurves", []):
                        yield fc


def set_interpolation_for_object(obj, interp="BEZIER"):
    if not obj or not obj.animation_data or not obj.animation_data.action:
        return
    for fc in iter_action_fcurves(obj.animation_data.action):
        for kp in fc.keyframe_points:
            kp.interpolation = interp


def get_or_create_collection(name=COLLECTION_NAME):
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(col)
    elif col.name not in [c.name for c in bpy.context.scene.collection.children]:
        bpy.context.scene.collection.children.link(col)
    return col


def clear_default_startup_objects():
    """Remove Blender's untouched default startup Cube & Light so they never block previs shots."""
    default_col = bpy.data.collections.get("Collection")
    if default_col is None:
        return
    for name in ("Cube", "Light"):
        obj = default_col.objects.get(name)
        if obj is not None:
            bpy.data.objects.remove(obj, do_unlink=True)


def clear_previs_collection(name=COLLECTION_NAME):
    col = bpy.data.collections.get(name)
    if col is not None:
        objs = list(col.objects)
        for obj in objs:
            bpy.data.objects.remove(obj, do_unlink=True)
        for child_col in list(col.children):
            bpy.data.collections.remove(child_col)
    # Clean unused data blocks created by previs
    for mesh in list(bpy.data.meshes):
        if mesh.users == 0 and mesh.name.startswith("Previs_"):
            bpy.data.meshes.remove(mesh)
    for arm in list(bpy.data.armatures):
        if arm.users == 0 and arm.name.startswith("Previs_"):
            bpy.data.armatures.remove(arm)
    for cam in list(bpy.data.cameras):
        if cam.users == 0 and cam.name.startswith("Previs_"):
            bpy.data.cameras.remove(cam)
    for light in list(bpy.data.lights):
        if light.users == 0 and light.name.startswith("Previs_"):
            bpy.data.lights.remove(light)


def get_material(name: str, color=(0.6, 0.6, 0.6, 1.0), roughness=0.65, metallic=0.0, emission=0.0):
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name=name)
        try:
            mat.use_nodes = True
        except Exception:
            pass
    nt = mat.node_tree
    if nt:
        bsdf = None
        for node in nt.nodes:
            if node.type == "BSDF_PRINCIPLED":
                bsdf = node
                break
        if bsdf is None:
            nt.nodes.clear()
            bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
            out = nt.nodes.new("ShaderNodeOutputMaterial")
            nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        bsdf.inputs["Base Color"].default_value = rgba(color)
        if "Roughness" in bsdf.inputs:
            bsdf.inputs["Roughness"].default_value = roughness
        if "Metallic" in bsdf.inputs:
            bsdf.inputs["Metallic"].default_value = metallic
        if emission > 0.0:
            if "Emission Color" in bsdf.inputs:
                bsdf.inputs["Emission Color"].default_value = rgba(color)
            if "Emission Strength" in bsdf.inputs:
                bsdf.inputs["Emission Strength"].default_value = emission
    mat.diffuse_color = rgba(color)
    return mat


def get_clay_material():
    return get_material(MAT_CLAY_NAME, color=(0.74, 0.74, 0.74, 1.0), roughness=0.82, metallic=0.0)


def get_depth_material(near=1.0, far=25.0):
    mat = bpy.data.materials.get(MAT_DEPTH_NAME)
    if mat is None:
        mat = bpy.data.materials.new(name=MAT_DEPTH_NAME)
        try:
            mat.use_nodes = True
        except Exception:
            pass
    nt = mat.node_tree
    nt.nodes.clear()

    cam_data = nt.nodes.new("ShaderNodeCameraData")
    cam_data.location = (-500, 0)

    map_range = nt.nodes.new("ShaderNodeMapRange")
    map_range.location = (-250, 0)
    map_range.clamp = True
    # Near = white (1.0), Far = black (0.0) — standard ControlNet / V2V depth convention
    map_range.inputs["From Min"].default_value = float(near)
    map_range.inputs["From Max"].default_value = max(float(near) + 0.1, float(far))
    map_range.inputs["To Min"].default_value = 1.0
    map_range.inputs["To Max"].default_value = 0.0

    emission = nt.nodes.new("ShaderNodeEmission")
    emission.location = (0, 0)
    emission.inputs["Strength"].default_value = 1.0

    output = nt.nodes.new("ShaderNodeOutputMaterial")
    output.location = (220, 0)

    nt.links.new(cam_data.outputs["View Z Depth"], map_range.inputs["Value"])
    nt.links.new(map_range.outputs["Result"], emission.inputs["Color"])
    nt.links.new(emission.outputs["Emission"], output.inputs["Surface"])
    return mat


def create_mesh_object(name: str, bm: bmesh.types.BMesh, collection, material=None, smooth=False, materials=None):
    mesh = bpy.data.meshes.new(f"Previs_{name}_Mesh")
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    if smooth:
        for poly in mesh.polygons:
            poly.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    if materials:
        for m in materials:
            obj.data.materials.append(m)
    elif material is not None:
        obj.data.materials.append(material)
    return obj


# =============================================================================
# BMESH PRIMITIVE HELPERS (All build clean geometry with local bottom/center)
# =============================================================================

def bm_add_box(bm, size=(1.0, 1.0, 1.0), center=(0.0, 0.0, 0.0), rot_euler=(0.0, 0.0, 0.0), mat_idx=0):
    sx, sy, sz = size
    mat = (
        Matrix.Translation(Vector(center))
        @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
        @ Matrix.Diagonal((sx, sy, sz, 1.0))
    )
    res = bmesh.ops.create_cube(bm, size=1.0, matrix=mat)
    if mat_idx != 0:
        verts = set(res["verts"])
        for f in bm.faces:
            if all(v in verts for v in f.verts):
                f.material_index = mat_idx


def bm_add_beveled_box(bm, size=(1.0, 1.0, 1.0), center=(0.0, 0.0, 0.0), bevel=0.03, segments=2, mat_idx=0):
    tmp = bmesh.new()
    sx, sy, sz = size
    bmesh.ops.create_cube(tmp, size=1.0, matrix=Matrix.Diagonal((sx, sy, sz, 1.0)))
    b_amt = min(bevel, min(sx, sy, sz) * 0.35)
    if b_amt > 1e-4:
        bmesh.ops.bevel(
            tmp,
            geom=list(tmp.edges),
            offset=b_amt,
            segments=segments,
            affect="EDGES",
            clamp_overlap=True,
        )
    bmesh.ops.translate(tmp, verts=tmp.verts, vec=Vector(center))
    for f in tmp.faces:
        f.material_index = mat_idx
    # Merge tmp into bm
    mesh_tmp = bpy.data.meshes.new("_previs_tmp")
    tmp.to_mesh(mesh_tmp)
    tmp.free()
    bm.from_mesh(mesh_tmp)
    bpy.data.meshes.remove(mesh_tmp)


def bm_add_cylinder(bm, radius=0.1, depth=1.0, segments=16, center=(0.0, 0.0, 0.0), rot_euler=(0.0, 0.0, 0.0), mat_idx=0):
    mat = Matrix.Translation(Vector(center)) @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    res = bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segments,
        radius1=radius,
        radius2=radius,
        depth=depth,
        matrix=mat,
    )
    if mat_idx != 0:
        verts = set(res["verts"])
        for f in bm.faces:
            if all(v in verts for v in f.verts):
                f.material_index = mat_idx


def bm_add_cone(bm, radius1=0.2, radius2=0.05, depth=0.5, segments=16, center=(0.0, 0.0, 0.0), rot_euler=(0.0, 0.0, 0.0), mat_idx=0):
    mat = Matrix.Translation(Vector(center)) @ Euler(rot_euler, "XYZ").to_matrix().to_4x4()
    res = bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segments,
        radius1=radius1,
        radius2=radius2,
        depth=depth,
        matrix=mat,
    )
    if mat_idx != 0:
        verts = set(res["verts"])
        for f in bm.faces:
            if all(v in verts for v in f.verts):
                f.material_index = mat_idx


def bm_add_sphere(bm, radius=0.1, segments=16, rings=10, center=(0.0, 0.0, 0.0), scale=(1.0, 1.0, 1.0), mat_idx=0):
    mat = Matrix.Translation(Vector(center)) @ Matrix.Diagonal((scale[0], scale[1], scale[2], 1.0))
    res = bmesh.ops.create_uvsphere(bm, u_segments=segments, v_segments=rings, radius=radius, matrix=mat)
    if mat_idx != 0:
        verts = set(res["verts"])
        for f in bm.faces:
            if all(v in verts for v in f.verts):
                f.material_index = mat_idx


def bm_add_capsule(bm, radius=0.06, length=0.35, segments=14, center=(0.0, 0.0, 0.0), rot_euler=(0.0, 0.0, 0.0)):
    """Create a clean limb capsule aligned along local Z, centered at `center`."""
    cyl_len = max(0.01, length - 2.0 * radius)
    bm_add_cylinder(bm, radius=radius, depth=cyl_len, segments=segments, center=center, rot_euler=rot_euler)
    rot_m = Euler(rot_euler, "XYZ").to_matrix()
    offset = rot_m @ Vector((0.0, 0.0, cyl_len * 0.5))
    c = Vector(center)
    bm_add_sphere(bm, radius=radius, segments=segments, rings=8, center=c + offset)
    bm_add_sphere(bm, radius=radius, segments=segments, rings=8, center=c - offset)


# =============================================================================
# ENVIRONMENT & LIGHTING BUILDER
# =============================================================================

def setup_lighting(env_cfg: dict, collection):
    preset = str(env_cfg.get("lighting", "daylight")).lower()
    scene = bpy.context.scene

    world = scene.world
    if world is None:
        world = bpy.data.worlds.new("Previs_World")
        scene.world = world
    try:
        world.use_nodes = True
    except Exception:
        pass

    bg_colors = {
        "daylight": ((0.45, 0.62, 0.85, 1.0), 0.9),
        "golden_hour": ((0.75, 0.42, 0.22, 1.0), 0.8),
        "moody_night": ((0.04, 0.06, 0.12, 1.0), 0.35),
        "studio": ((0.18, 0.18, 0.20, 1.0), 0.65),
        "dramatic_horror": ((0.02, 0.02, 0.04, 1.0), 0.2),
    }
    bg_col, bg_strength = bg_colors.get(preset, bg_colors["daylight"])

    if world.node_tree:
        bg_node = None
        for node in world.node_tree.nodes:
            if node.type == "BACKGROUND":
                bg_node = node
                break
        if bg_node:
            bg_node.inputs["Color"].default_value = bg_col
            bg_node.inputs["Strength"].default_value = bg_strength

    def add_light(name, ltype, loc, rot_deg, energy, color, size=2.0):
        ldata = bpy.data.lights.new(f"Previs_{name}", type=ltype)
        ldata.energy = energy
        ldata.color = color
        if ltype == "AREA":
            ldata.size = size
        lobj = bpy.data.objects.new(name, ldata)
        lobj.location = Vector(loc)
        lobj.rotation_euler = Euler(tuple(math.radians(a) for a in rot_deg), "XYZ")
        collection.objects.link(lobj)
        return lobj

    if preset == "moody_night":
        add_light("Key_Warm_Area", "AREA", (1.8, -1.5, 2.8), (35, 0, 25), 140.0, (1.0, 0.72, 0.45), size=1.8)
        add_light("Rim_Cool_Area", "AREA", (-3.2, 3.2, 2.6), (55, 0, -135), 90.0, (0.40, 0.65, 1.0), size=2.5)
        add_light("Fill_Soft", "AREA", (-2.0, -3.0, 2.2), (65, 0, -25), 35.0, (0.55, 0.65, 0.85), size=3.0)
    elif preset == "golden_hour":
        add_light("Sun_Golden", "SUN", (6.0, 6.0, 5.0), (68, 0, 145), 4.0, (1.0, 0.68, 0.38))
        add_light("Fill_Sky", "AREA", (-3.0, -4.0, 3.5), (50, 0, -30), 80.0, (0.55, 0.72, 1.0), size=4.0)
    elif preset == "dramatic_horror":
        add_light("Key_Hard_Spot", "SPOT", (2.5, -2.5, 3.0), (48, 0, 40), 220.0, (0.75, 0.85, 1.0))
        add_light("Rim_Red", "AREA", (-2.8, 3.0, 2.2), (65, 0, -140), 55.0, (0.95, 0.25, 0.25), size=1.5)
    elif preset == "studio":
        add_light("Key_Studio", "AREA", (3.0, -3.5, 3.2), (52, 0, 35), 240.0, (1.0, 0.98, 0.95), size=2.5)
        add_light("Fill_Studio", "AREA", (-3.5, -2.5, 2.6), (58, 0, -45), 110.0, (0.88, 0.94, 1.0), size=3.5)
        add_light("Rim_Studio", "AREA", (0.0, 4.0, 3.0), (50, 0, 180), 140.0, (1.0, 1.0, 1.0), size=2.5)
    else:  # daylight
        add_light("Sun_Daylight", "SUN", (5.0, -5.0, 8.0), (42, 0, 35), 3.2, (1.0, 0.96, 0.88))
        add_light("Bounce_Fill", "AREA", (-3.0, -4.0, 3.0), (55, 0, -30), 90.0, (0.78, 0.88, 1.0), size=4.0)


def build_environment(env_cfg: dict, collection):
    etype = str(env_cfg.get("type", "indoor_room")).lower()
    width = float(env_cfg.get("width", 8.0))
    depth = float(env_cfg.get("depth", 8.0))
    height = float(env_cfg.get("height", 3.2))

    if etype in ("indoor_room", "room", "cafe", "office", "bedroom", "interior"):
        floor_mat = get_material("Previs_Env_Floor", env_cfg.get("floor_color", [0.24, 0.19, 0.15]), roughness=0.72)
        wall_mat = get_material("Previs_Env_Wall", env_cfg.get("wall_color", [0.38, 0.36, 0.34]), roughness=0.85)
        frame_mat = get_material("Previs_Env_Frame", (0.20, 0.14, 0.10), roughness=0.6)
        glass_mat = get_material("Previs_Env_Window", (0.45, 0.65, 0.88), roughness=0.15, emission=0.35)

        # Floor (top at Z=0)
        bm = bmesh.new()
        bm_add_box(bm, size=(width, depth, 0.12), center=(0.0, 0.0, -0.06))
        create_mesh_object("Env_Floor", bm, collection, floor_mat)

        # Walls (Back +Y, Left -X, Right +X; Front -Y open for unobstructed camera)
        wall_t = 0.15
        bm_w = bmesh.new()
        # Back wall (+Y)
        bm_add_box(bm_w, size=(width + wall_t * 2, wall_t, height), center=(0.0, depth * 0.5 + wall_t * 0.5, height * 0.5))
        # Left wall (-X)
        bm_add_box(bm_w, size=(wall_t, depth, height), center=(-width * 0.5 - wall_t * 0.5, 0.0, height * 0.5))
        # Right wall (+X)
        bm_add_box(bm_w, size=(wall_t, depth, height), center=(width * 0.5 + wall_t * 0.5, 0.0, height * 0.5))
        # Baseboard trim along walls
        bm_add_box(bm_w, size=(width, 0.04, 0.12), center=(0.0, depth * 0.5 - 0.02, 0.06))
        if env_cfg.get("close_front_wall", False):
            bm_add_box(bm_w, size=(width + wall_t * 2, wall_t, height), center=(0.0, -depth * 0.5 - wall_t * 0.5, height * 0.5))
        create_mesh_object("Env_Walls", bm_w, collection, wall_mat)

        # Door & Window visual cues on walls
        for idx, op in enumerate(env_cfg.get("openings", [])):
            otype = str(op.get("type", "door")).lower()
            wall = str(op.get("wall", "back")).lower()
            off = float(op.get("offset", 0.0))
            ow = float(op.get("width", 1.0 if otype == "door" else 2.0))
            oh = float(op.get("height", 2.1 if otype == "door" else 1.3))
            z_base = 0.0 if otype == "door" else float(op.get("sill_height", 0.95))

            bm_f = bmesh.new()
            bm_p = bmesh.new()
            if wall == "back":
                cx, cy, rot_z = off, depth * 0.5 - 0.03, 0.0
            elif wall == "left":
                cx, cy, rot_z = -width * 0.5 + 0.03, off, -math.pi / 2.0
            elif wall == "right":
                cx, cy, rot_z = width * 0.5 - 0.03, off, math.pi / 2.0
            else:
                cx, cy, rot_z = off, -depth * 0.5 + 0.03, math.pi

            # Frame posts & lintel (non-overlapping to avoid corner Z-fighting)
            ft = 0.08
            post_bottom = z_base + (ft if otype != "door" else 0.0)
            post_h = max(0.1, oh - ft - (ft if otype != "door" else 0.0))
            bm_add_box(bm_f, size=(ft, 0.12, post_h), center=(-ow * 0.5, 0.0, post_bottom + post_h * 0.5))
            bm_add_box(bm_f, size=(ft, 0.12, post_h), center=(ow * 0.5, 0.0, post_bottom + post_h * 0.5))
            bm_add_box(bm_f, size=(ow + ft, 0.12, ft), center=(0.0, 0.0, z_base + oh - ft * 0.5))
            if otype != "door":
                bm_add_box(bm_f, size=(ow + ft, 0.14, ft), center=(0.0, 0.0, z_base + ft * 0.5))

            # Panel (door slab or glowing window pane)
            bm_add_box(bm_p, size=(ow - ft, 0.04, oh - ft), center=(0.0, 0.01, z_base + (oh - ft) * 0.5))

            f_obj = create_mesh_object(f"Env_{otype.title()}_Frame_{idx}", bm_f, collection, frame_mat)
            f_obj.location = Vector((cx, cy, 0.0))
            f_obj.rotation_euler = Euler((0.0, 0.0, rot_z), "XYZ")

            p_mat = frame_mat if otype == "door" else glass_mat
            p_obj = create_mesh_object(f"Env_{otype.title()}_Panel_{idx}", bm_p, collection, p_mat)
            p_obj.location = Vector((cx, cy, 0.0))
            p_obj.rotation_euler = Euler((0.0, 0.0, rot_z), "XYZ")

    elif etype in ("street", "city_street", "road", "alley", "highway"):
        road_w = float(env_cfg.get("road_width", 8.0))
        road_l = max(float(env_cfg.get("depth", 60.0)), 40.0)
        asphalt_mat = get_material("Previs_Road_Asphalt", (0.14, 0.14, 0.16), roughness=0.8)
        line_mat = get_material("Previs_Road_Line", (0.92, 0.85, 0.25), roughness=0.5, emission=0.15)
        sidewalk_mat = get_material("Previs_Sidewalk", (0.42, 0.42, 0.44), roughness=0.88)
        bldg_mat = get_material("Previs_City_Building", (0.24, 0.26, 0.30), roughness=0.85)
        lamp_pole_mat = get_material("Previs_Lamp_Pole", (0.20, 0.22, 0.24), roughness=0.5, metallic=0.6)
        lamp_glow_mat = get_material("Previs_Lamp_Glow", (1.0, 0.85, 0.55), roughness=0.2, emission=3.0)

        # Asphalt road
        bm_r = bmesh.new()
        bm_add_box(bm_r, size=(road_w, road_l, 0.1), center=(0.0, 0.0, -0.05))
        create_mesh_object("Env_Road", bm_r, collection, asphalt_mat)

        # Dashed center road markings
        bm_l = bmesh.new()
        y_pos = -road_l * 0.45
        while y_pos < road_l * 0.45:
            bm_add_box(bm_l, size=(0.16, 2.2, 0.01), center=(0.0, y_pos, 0.006))
            y_pos += 5.0
        create_mesh_object("Env_Road_Lines", bm_l, collection, line_mat)

        # Sidewalks left & right
        sw_w = 3.5
        bm_sw = bmesh.new()
        bm_add_box(bm_sw, size=(sw_w, road_l, 0.16), center=(-(road_w * 0.5 + sw_w * 0.5), 0.0, 0.02))
        bm_add_box(bm_sw, size=(sw_w, road_l, 0.16), center=((road_w * 0.5 + sw_w * 0.5), 0.0, 0.02))
        create_mesh_object("Env_Sidewalks", bm_sw, collection, sidewalk_mat)

        # Background building blocks & street lamps
        bm_b = bmesh.new()
        bm_p = bmesh.new()
        bm_g = bmesh.new()
        b_heights = [9.0, 14.0, 11.0, 17.0, 10.0, 13.0]
        y_b = -road_l * 0.42
        bi = 0
        while y_b < road_l * 0.42:
            bh_l = b_heights[bi % len(b_heights)]
            bh_r = b_heights[(bi + 2) % len(b_heights)]
            bm_add_box(bm_b, size=(6.5, 7.2, bh_l), center=(-(road_w * 0.5 + sw_w + 3.4), y_b, bh_l * 0.5))
            bm_add_box(bm_b, size=(6.5, 7.2, bh_r), center=((road_w * 0.5 + sw_w + 3.4), y_b, bh_r * 0.5))
            if bi % 2 == 0:
                for side in (-1, 1):
                    px = side * (road_w * 0.5 + 0.5)
                    bm_add_cylinder(bm_p, radius=0.07, depth=5.2, segments=8, center=(px, y_b, 2.6))
                    bm_add_box(bm_p, size=(1.1, 0.08, 0.08), center=(px - side * 0.5, y_b, 5.15))
                    bm_add_box(bm_g, size=(0.45, 0.22, 0.08), center=(px - side * 0.9, y_b, 5.08))
            y_b += 8.4
            bi += 1
        create_mesh_object("Env_Buildings", bm_b, collection, bldg_mat)
        create_mesh_object("Env_StreetLamp_Poles", bm_p, collection, lamp_pole_mat)
        create_mesh_object("Env_StreetLamp_Glow", bm_g, collection, lamp_glow_mat)

    elif etype in ("outdoor", "park", "forest", "field", "open"):
        ground_mat = get_material("Previs_Outdoor_Ground", env_cfg.get("floor_color", [0.22, 0.34, 0.18]), roughness=0.92)
        bm = bmesh.new()
        bm_add_box(bm, size=(max(width, 40.0), max(depth, 40.0), 0.12), center=(0.0, 0.0, -0.06))
        create_mesh_object("Env_Ground", bm, collection, ground_mat)

    else:  # stage / empty
        stage_mat = get_material("Previs_Stage_Floor", env_cfg.get("floor_color", [0.26, 0.26, 0.28]), roughness=0.8)
        bm = bmesh.new()
        bm_add_box(bm, size=(max(width, 20.0), max(depth, 20.0), 0.1), center=(0.0, 0.0, -0.05))
        create_mesh_object("Env_Stage", bm, collection, stage_mat)

    setup_lighting(env_cfg, collection)


# =============================================================================
# MODULAR 3D PROP BUILDER (All bottom-grounded at Z=0, returning metadata)
# =============================================================================

DEFAULT_PROP_COLORS = {
    "table": (0.44, 0.27, 0.15),
    "round_table": (0.44, 0.27, 0.15),
    "desk": (0.38, 0.25, 0.16),
    "chair": (0.32, 0.20, 0.12),
    "stool": (0.30, 0.20, 0.12),
    "sofa": (0.28, 0.34, 0.42),
    "bed": (0.76, 0.78, 0.82),
    "bookshelf": (0.36, 0.22, 0.13),
    "counter": (0.35, 0.32, 0.30),
    "laptop": (0.22, 0.24, 0.28),
    "monitor": (0.14, 0.15, 0.18),
    "cup": (0.88, 0.86, 0.82),
    "bottle": (0.20, 0.52, 0.30),
    "book": (0.65, 0.22, 0.20),
    "phone": (0.12, 0.12, 0.14),
    "lamp": (0.82, 0.72, 0.45),
    "plant": (0.20, 0.50, 0.22),
    "box": (0.58, 0.44, 0.28),
    "briefcase": (0.22, 0.16, 0.12),
    "tv": (0.10, 0.11, 0.13),
    "car": (0.25, 0.42, 0.75),
    "sports_car": (0.82, 0.14, 0.14),
    "suv": (0.18, 0.24, 0.34),
    "truck": (0.75, 0.75, 0.78),
    "motorcycle": (0.75, 0.18, 0.15),
    "tree": (0.18, 0.42, 0.16),
    "street_lamp": (0.24, 0.26, 0.28),
    "bench": (0.45, 0.28, 0.16),
    "building": (0.32, 0.34, 0.38),
    "pillar": (0.62, 0.60, 0.56),
    "barrel": (0.22, 0.38, 0.62),
    "barrier": (0.88, 0.42, 0.10),
}


def build_prop_mesh(ptype: str, scale_override=None):
    """Build recognizable procedural prop mesh with bottom at Z=0.
    Returns (bmesh, dims=(w, d, h), seat_z_or_None).
    """
    bm = bmesh.new()
    pt = ptype.lower().strip()
    seat_z = None

    def get_dims(default):
        if isinstance(scale_override, (list, tuple)) and len(scale_override) >= 3:
            return (max(0.05, float(scale_override[0])), max(0.05, float(scale_override[1])), max(0.05, float(scale_override[2])))
        if isinstance(scale_override, (int, float)):
            s = max(0.1, float(scale_override))
            return (default[0] * s, default[1] * s, default[2] * s)
        return default

    if pt in ("table", "desk"):
        w, d, h = get_dims((1.4, 0.8, 0.75))
        top_t = 0.06
        leg = 0.06
        bm_add_box(bm, (w, d, top_t), (0, 0, h - top_t * 0.5))
        for sx in (-1, 1):
            for sy in (-1, 1):
                bm_add_box(bm, (leg, leg, h - top_t), (sx * (w * 0.5 - leg), sy * (d * 0.5 - leg), (h - top_t) * 0.5))
        return bm, (w, d, h), None

    if pt == "round_table":
        w, d, h = get_dims((0.95, 0.95, 0.75))
        r = min(w, d) * 0.5
        bm_add_cylinder(bm, radius=r, depth=0.05, segments=20, center=(0, 0, h - 0.025))
        bm_add_cylinder(bm, radius=0.05, depth=h - 0.08, segments=12, center=(0, 0, (h - 0.05) * 0.5))
        bm_add_cylinder(bm, radius=r * 0.55, depth=0.04, segments=16, center=(0, 0, 0.02))
        return bm, (w, d, h), None

    if pt == "chair":
        w, d, h = get_dims((0.48, 0.48, 0.90))
        seat_h = h * 0.50
        seat_z = seat_h
        leg = 0.045
        bm_add_box(bm, (w, d, 0.05), (0, 0, seat_h - 0.025))
        # Backrest at -Y so sitting character faces +Y
        bm_add_box(bm, (w, 0.05, h - seat_h), (0, -d * 0.5 + 0.025, seat_h + (h - seat_h) * 0.5))
        for sx in (-1, 1):
            for sy in (-1, 1):
                bm_add_box(bm, (leg, leg, seat_h - 0.04), (sx * (w * 0.5 - leg * 0.8), sy * (d * 0.5 - leg * 0.8), (seat_h - 0.04) * 0.5))
        return bm, (w, d, h), seat_z

    if pt == "stool":
        w, d, h = get_dims((0.38, 0.38, 0.65))
        seat_z = h
        bm_add_cylinder(bm, radius=w * 0.5, depth=0.05, segments=16, center=(0, 0, h - 0.025))
        bm_add_cylinder(bm, radius=0.035, depth=h - 0.05, segments=10, center=(0, 0, (h - 0.05) * 0.5))
        bm_add_cylinder(bm, radius=w * 0.4, depth=0.03, segments=14, center=(0, 0, 0.015))
        return bm, (w, d, h), seat_z

    if pt == "sofa":
        w, d, h = get_dims((2.0, 0.88, 0.84))
        seat_h = 0.42
        seat_z = seat_h
        bm_add_box(bm, (w, d, seat_h), (0, 0, seat_h * 0.5))
        bm_add_box(bm, (w, 0.18, h - seat_h), (0, -d * 0.5 + 0.09, seat_h + (h - seat_h) * 0.5))
        bm_add_box(bm, (0.16, d, 0.62), (-w * 0.5 + 0.08, 0, 0.31))
        bm_add_box(bm, (0.16, d, 0.62), (w * 0.5 - 0.08, 0, 0.31))
        return bm, (w, d, h), seat_z

    if pt == "bed":
        w, d, h = get_dims((1.6, 2.05, 0.95))
        seat_z = 0.52
        bm_add_box(bm, (w, d, 0.48), (0, 0, 0.24))
        bm_add_box(bm, (w, 0.10, h), (0, -d * 0.5 + 0.05, h * 0.5))
        bm_add_box(bm, (0.55, 0.35, 0.12), (-0.38, -d * 0.5 + 0.32, 0.54))
        bm_add_box(bm, (0.55, 0.35, 0.12), (0.38, -d * 0.5 + 0.32, 0.54))
        return bm, (w, d, h), seat_z

    if pt in ("bookshelf", "cabinet"):
        w, d, h = get_dims((1.1, 0.38, 1.95))
        bm_add_box(bm, (0.04, d, h), (-w * 0.5 + 0.02, 0, h * 0.5))
        bm_add_box(bm, (0.04, d, h), (w * 0.5 - 0.02, 0, h * 0.5))
        bm_add_box(bm, (w - 0.082, 0.03, h), (0, -d * 0.5 + 0.015, h * 0.5))
        for i in range(5):
            sz = 0.05 + i * ((h - 0.10) / 4.0)
            bm_add_box(bm, (w - 0.082, d - 0.035, 0.04), (0, 0.016, sz))
        return bm, (w, d, h), None

    if pt in ("counter", "bar_counter"):
        w, d, h = get_dims((2.4, 0.70, 1.02))
        bm_add_box(bm, (w - 0.06, d - 0.08, h - 0.06), (0, 0, (h - 0.06) * 0.5))
        bm_add_box(bm, (w, d, 0.06), (0, 0, h - 0.03))
        return bm, (w, d, h), None

    if pt == "laptop":
        w, d, h = get_dims((0.34, 0.24, 0.22))
        bm_add_box(bm, (w, d, 0.018), (0, 0, 0.009))
        bm_add_box(bm, (w, 0.014, h), (0, d * 0.45, h * 0.5 + 0.01), rot_euler=(-0.22, 0, 0))
        return bm, (w, d, h), None

    if pt in ("monitor", "tv"):
        default_sz = (0.58, 0.18, 0.45) if pt == "monitor" else (1.35, 0.16, 0.85)
        w, d, h = get_dims(default_sz)
        bm_add_box(bm, (w * 0.35, d, 0.02), (0, 0, 0.01))
        bm_add_box(bm, (0.06, 0.05, h * 0.32), (0, 0, h * 0.16))
        bm_add_box(bm, (w, 0.05, h * 0.72), (0, 0, h * 0.64))
        return bm, (w, d, h), None

    if pt in ("cup", "mug"):
        w, d, h = get_dims((0.09, 0.09, 0.11))
        bm_add_cylinder(bm, radius=w * 0.5, depth=h, segments=14, center=(0, 0, h * 0.5))
        bm_add_box(bm, (0.035, 0.018, h * 0.55), (w * 0.58, 0, h * 0.52))
        return bm, (w, d, h), None

    if pt == "bottle":
        w, d, h = get_dims((0.08, 0.08, 0.26))
        bm_add_cylinder(bm, radius=w * 0.5, depth=h * 0.65, segments=14, center=(0, 0, h * 0.325))
        bm_add_cone(bm, radius1=w * 0.5, radius2=w * 0.18, depth=h * 0.20, segments=14, center=(0, 0, h * 0.75))
        bm_add_cylinder(bm, radius=w * 0.18, depth=h * 0.15, segments=12, center=(0, 0, h * 0.925))
        return bm, (w, d, h), None

    if pt in ("book", "phone", "briefcase", "box", "crate"):
        defaults = {
            "book": (0.20, 0.26, 0.035),
            "phone": (0.075, 0.15, 0.012),
            "briefcase": (0.45, 0.12, 0.34),
            "box": (0.55, 0.55, 0.55),
            "crate": (0.65, 0.65, 0.65),
        }
        w, d, h = get_dims(defaults.get(pt, (0.5, 0.5, 0.5)))
        bm_add_box(bm, (w, d, h), (0, 0, h * 0.5))
        if pt == "briefcase":
            bm_add_box(bm, (0.14, 0.03, 0.04), (0, 0, h + 0.02))
        return bm, (w, d, h), None

    if pt in ("lamp", "desk_lamp", "street_lamp"):
        if pt == "street_lamp":
            w, d, h = get_dims((0.6, 0.6, 4.8))
            bm_add_cylinder(bm, radius=0.07, depth=h, segments=10, center=(0, 0, h * 0.5))
            bm_add_box(bm, (0.9, 0.10, 0.10), (0.4, 0, h - 0.05))
            bm_add_box(bm, (0.35, 0.20, 0.10), (0.75, 0, h - 0.12))
        else:
            default_sz = (0.38, 0.38, 1.55) if pt == "lamp" else (0.24, 0.24, 0.48)
            w, d, h = get_dims(default_sz)
            bm_add_cylinder(bm, radius=w * 0.36, depth=0.04, segments=14, center=(0, 0, 0.02))
            bm_add_cylinder(bm, radius=0.022, depth=h * 0.72, segments=10, center=(0, 0, h * 0.38))
            bm_add_cone(bm, radius1=w * 0.5, radius2=w * 0.26, depth=h * 0.28, segments=16, center=(0, 0, h * 0.84))
        return bm, (w, d, h), None

    if pt in ("plant", "tree"):
        if pt == "tree":
            w, d, h = get_dims((2.4, 2.4, 4.2))
            bm_add_cylinder(bm, radius=0.18, depth=h * 0.45, segments=10, center=(0, 0, h * 0.225))
            bm_add_sphere(bm, radius=w * 0.48, segments=12, rings=8, center=(0, 0, h * 0.66))
            bm_add_sphere(bm, radius=w * 0.36, segments=12, rings=8, center=(0.35, 0.2, h * 0.80))
        else:
            w, d, h = get_dims((0.48, 0.48, 1.05))
            bm_add_cone(bm, radius1=w * 0.28, radius2=w * 0.36, depth=h * 0.36, segments=14, center=(0, 0, h * 0.18))
            bm_add_sphere(bm, radius=w * 0.46, segments=12, rings=8, center=(0, 0, h * 0.66), scale=(1.0, 1.0, 1.25))
        return bm, (w, d, h), None

    if pt in ("car", "sedan", "sports_car", "suv", "truck"):
        car_specs = {
            "car": (1.85, 4.3, 1.42, 0.55),
            "sedan": (1.85, 4.4, 1.44, 0.55),
            "sports_car": (1.94, 4.45, 1.20, 0.48),
            "suv": (1.98, 4.7, 1.76, 0.68),
            "truck": (2.25, 6.2, 2.55, 0.35),
        }
        dw, dd, dh, cabin_ratio = car_specs[pt]
        w, d, h = get_dims((dw, dd, dh))
        wheel_r = min(0.38, h * 0.28)
        wheel_w = 0.26
        body_h = h * 0.40
        body_z = wheel_r + body_h * 0.5
        # Lower chassis (front is +Y, mat_idx=0)
        bm_add_beveled_box(bm, (w, d, body_h), (0, 0, body_z), bevel=0.10, segments=2, mat_idx=0)
        # Cabin / upper roof
        if pt == "truck":
            bm_add_beveled_box(bm, (w * 0.94, d * 0.32, h * 0.48), (0, d * 0.30, wheel_r + body_h + h * 0.22), bevel=0.08, mat_idx=0)
            bm_add_box(bm, (w * 0.98, d * 0.62, h * 0.62), (0, -d * 0.18, wheel_r + body_h + h * 0.28), mat_idx=0)
            bm_add_box(bm, (w * 0.86, 0.04, h * 0.26), (0, d * 0.46, wheel_r + body_h + h * 0.24), mat_idx=2)
        else:
            cab_w = w * 0.82
            cab_d = d * cabin_ratio
            cab_h = h * 0.40
            cab_y = -d * 0.06
            cab_z = wheel_r + body_h + cab_h * 0.44
            bm_add_beveled_box(bm, (cab_w, cab_d, cab_h), (0, cab_y, cab_z), bevel=0.12, segments=2, mat_idx=0)
            # Dark windshield + rear glass + side windows (mat_idx=2)
            bm_add_box(bm, (cab_w * 0.88, cab_d + 0.02, cab_h * 0.62), (0, cab_y, cab_z + 0.02), mat_idx=2)
            bm_add_box(bm, (cab_w + 0.02, cab_d * 0.78, cab_h * 0.58), (0, cab_y, cab_z + 0.02), mat_idx=2)
        # Headlights (+Y, mat_idx=3) & Taillights (-Y, mat_idx=4)
        for sx in (-1, 1):
            bm_add_box(bm, (w * 0.20, 0.06, body_h * 0.28), (sx * w * 0.32, d * 0.50, body_z + body_h * 0.12), mat_idx=3)
            bm_add_box(bm, (w * 0.24, 0.06, body_h * 0.26), (sx * w * 0.30, -d * 0.50, body_z + body_h * 0.14), mat_idx=4)
        # 4 Dark Rubber Wheels (mat_idx=1)
        for sx in (-1, 1):
            for sy in (-1, 1):
                bm_add_cylinder(
                    bm,
                    radius=wheel_r,
                    depth=wheel_w,
                    segments=18,
                    center=(sx * (w * 0.5 - 0.04), sy * (d * 0.31), wheel_r),
                    rot_euler=(0.0, math.pi / 2.0, 0.0),
                    mat_idx=1,
                )
        return bm, (w, d, h), wheel_r + h * 0.22

    if pt == "motorcycle":
        w, d, h = get_dims((0.72, 2.05, 1.12))
        wr = 0.32
        bm_add_cylinder(bm, radius=wr, depth=0.14, segments=16, center=(0, d * 0.34, wr), rot_euler=(0, math.pi / 2, 0), mat_idx=1)
        bm_add_cylinder(bm, radius=wr, depth=0.14, segments=16, center=(0, -d * 0.34, wr), rot_euler=(0, math.pi / 2, 0), mat_idx=1)
        bm_add_box(bm, (0.34, d * 0.62, 0.36), (0, 0, wr + 0.22))
        bm_add_box(bm, (0.68, 0.06, 0.06), (0, d * 0.24, h * 0.88))
        return bm, (w, d, h), 0.72

    if pt == "bench":
        w, d, h = get_dims((1.55, 0.58, 0.85))
        seat_z = 0.45
        bm_add_box(bm, (w, d, 0.06), (0, 0, 0.42))
        bm_add_box(bm, (w, 0.06, 0.38), (0, -d * 0.45, 0.66))
        bm_add_box(bm, (0.08, d * 0.85, 0.42), (-w * 0.42, 0, 0.21))
        bm_add_box(bm, (0.08, d * 0.85, 0.42), (w * 0.42, 0, 0.21))
        return bm, (w, d, h), seat_z

    if pt == "barrel":
        w, d, h = get_dims((0.58, 0.58, 0.90))
        bm_add_cylinder(bm, radius=w * 0.5, depth=h, segments=16, center=(0, 0, h * 0.5))
        return bm, (w, d, h), None

    if pt == "barrier":
        w, d, h = get_dims((1.8, 0.45, 0.95))
        bm_add_box(bm, (w, 0.14, 0.32), (0, 0, h * 0.72))
        bm_add_box(bm, (0.14, d, h), (-w * 0.42, 0, h * 0.5))
        bm_add_box(bm, (0.14, d, h), (w * 0.42, 0, h * 0.5))
        return bm, (w, d, h), None

    if pt in ("pillar", "column"):
        w, d, h = get_dims((0.5, 0.5, 3.2))
        bm_add_cylinder(bm, radius=w * 0.5, depth=h, segments=16, center=(0, 0, h * 0.5))
        return bm, (w, d, h), None

    if pt == "building":
        w, d, h = get_dims((6.0, 6.0, 12.0))
        bm_add_box(bm, (w, d, h), (0, 0, h * 0.5))
        return bm, (w, d, h), None

    # Generic fallback (never crash on unfamiliar prop names!)
    w, d, h = get_dims((0.6, 0.6, 0.6))
    bm_add_box(bm, (w, d, h), (0, 0, h * 0.5))
    return bm, (w, d, h), None


def build_props(props_cfg: list, fps: int, collection) -> dict:
    """Build all props with deterministic spatial grounding & optional motion.
    Returns dict mapping prop_id -> metadata dict.
    """
    prop_registry = {}

    for idx, p in enumerate(props_cfg):
        pid = str(p.get("id", f"prop_{idx + 1}"))
        ptype = str(p.get("type", "cube")).lower()
        color = p.get("color", DEFAULT_PROP_COLORS.get(ptype, (0.55, 0.55, 0.58)))
        is_vehicle = ptype in ("car", "sedan", "sports_car", "suv", "truck", "motorcycle")
        mat = get_material(f"Previs_PropMat_{pid}", color=color, roughness=0.32 if is_vehicle else 0.6, metallic=0.25 if is_vehicle else 0.0)

        bm, dims, seat_z = build_prop_mesh(ptype, p.get("scale"))
        if is_vehicle:
            mats = [
                mat,
                get_material("Previs_Vehicle_Tire", (0.06, 0.06, 0.07), roughness=0.85),
                get_material("Previs_Vehicle_Glass", (0.06, 0.09, 0.14), roughness=0.12, metallic=0.3),
                get_material("Previs_Vehicle_Headlight", (1.0, 0.96, 0.85), roughness=0.1, emission=6.0),
                get_material("Previs_Vehicle_Taillight", (1.0, 0.08, 0.06), roughness=0.15, emission=5.0),
            ]
            obj = create_mesh_object(f"Prop_{pid}", bm, collection, materials=mats, smooth=True)
        else:
            obj = create_mesh_object(f"Prop_{pid}", bm, collection, mat, smooth=(ptype in ("cup", "bottle", "plant", "tree", "barrel", "round_table")))

        # Resolve world position
        pos = vec3(p.get("position"), (0.0, 0.0, 0.0))

        # 1) place_on another prop (snapped accurately to top surface!)
        place_on = p.get("place_on")
        if place_on and place_on in prop_registry:
            host = prop_registry[place_on]
            off = p.get("offset", [0.0, 0.0])
            ox = float(off[0]) if len(off) >= 1 else 0.0
            oy = float(off[1]) if len(off) >= 2 else 0.0
            # Rotate local offset by host rotation_z
            hrot = host["rotation_z"]
            rx = ox * math.cos(hrot) - oy * math.sin(hrot)
            ry = ox * math.sin(hrot) + oy * math.cos(hrot)
            pos = Vector((host["position"].x + rx, host["position"].y + ry, host["top_z"]))

        # 2) place_relative to another prop
        rel = p.get("place_relative")
        if isinstance(rel, dict) and rel.get("target") in prop_registry:
            target = prop_registry[rel["target"]]
            relation = str(rel.get("relation", "in_front_of")).lower()
            dist = float(rel.get("distance", max(target["dims"][0], target["dims"][1]) * 0.5 + max(dims[0], dims[1]) * 0.5 + 0.15))
            tpos = target["position"]
            if relation == "in_front_of":
                pos = Vector((tpos.x, tpos.y - dist, 0.0))
            elif relation == "behind":
                pos = Vector((tpos.x, tpos.y + dist, 0.0))
            elif relation == "left_of":
                pos = Vector((tpos.x - dist, tpos.y, 0.0))
            elif relation == "right_of":
                pos = Vector((tpos.x + dist, tpos.y, 0.0))
            else:
                pos = Vector((tpos.x + dist, tpos.y, 0.0))

        # Resolve rotation_z
        rot_z = math.radians(float(p.get("rotation_z", 0.0)))
        face_target = p.get("face_target")
        if face_target and face_target in prop_registry:
            rot_z = look_at_yaw(pos, prop_registry[face_target]["position"])

        obj.location = pos
        obj.rotation_euler = Euler((0.0, 0.0, rot_z), "XYZ")

        # Optional prop motion (e.g. moving car along waypoints!)
        motion = p.get("motion")
        if isinstance(motion, dict):
            waypoints = motion.get("waypoints") or []
            if not waypoints and "to_position" in motion:
                waypoints = [list(pos), motion["to_position"]]
            if len(waypoints) >= 2:
                s_sec = float(motion.get("start_sec", 0.0))
                e_sec = float(motion.get("end_sec", 5.0))
                pts = [vec3(wp, (0.0, 0.0, 0.0)) for wp in waypoints]
                # Calculate cumulative lengths for smooth constant-speed timing
                seg_lens = [(pts[i + 1] - pts[i]).length for i in range(len(pts) - 1)]
                total_len = sum(seg_lens) or 1.0
                cum = 0.0
                for i, pt_v in enumerate(pts):
                    if i > 0:
                        cum += seg_lens[i - 1]
                    t_ratio = cum / total_len
                    frame = max(1, int(round((s_sec + (e_sec - s_sec) * t_ratio) * fps)) + 1)
                    obj.location = pt_v
                    obj.keyframe_insert(data_path="location", frame=frame)
                    if i < len(pts) - 1:
                        yaw = look_at_yaw(pt_v, pts[i + 1])
                    else:
                        yaw = look_at_yaw(pts[i - 1], pt_v)
                    obj.rotation_euler = Euler((0.0, 0.0, yaw), "XYZ")
                    obj.keyframe_insert(data_path="rotation_euler", frame=frame)
                set_interpolation_for_object(obj, "BEZIER")

        prop_registry[pid] = {
            "object": obj,
            "type": ptype,
            "position": pos.copy(),
            "rotation_z": rot_z,
            "dims": dims,
            "top_z": pos.z + dims[2],
            "seat_z": (pos.z + seat_z) if seat_z is not None else None,
        }

    return prop_registry


# =============================================================================
# ARTICULATED RIGGED HUMANOID CHARACTER & PROCEDURAL ANIMATION ENGINE
# =============================================================================

def build_rigged_character(char_cfg: dict, collection):
    """Create a properly proportioned rigged humanoid mannequin with Armature + Pose Bones.
    All bones are oriented cleanly so:
      - Local +Y = forward
      - Local +X = character's right (or left)
      - Local +Z = up
    Returns metadata dict with arm_obj and scale factor.
    """
    cid = str(char_cfg.get("id", "char"))
    cname = str(char_cfg.get("name", cid))
    height = clamp(float(char_cfg.get("height", 1.75)), 0.8, 2.4)
    s = height / 1.75  # Proportion scale factor

    shirt_mat = get_material(f"Previs_Char_{cid}_Shirt", char_cfg.get("shirt_color", [0.22, 0.45, 0.78]), roughness=0.65)
    pants_mat = get_material(f"Previs_Char_{cid}_Pants", char_cfg.get("pants_color", [0.16, 0.18, 0.22]), roughness=0.72)
    skin_mat = get_material(f"Previs_Char_{cid}_Skin", char_cfg.get("skin_color", [0.84, 0.67, 0.54]), roughness=0.60)
    shoe_mat = get_material(f"Previs_Char_{cid}_Shoe", (0.12, 0.12, 0.14), roughness=0.55)
    visor_mat = get_material(f"Previs_Char_{cid}_Visor", (0.08, 0.10, 0.14), roughness=0.25)

    # Create Armature
    arm_data = bpy.data.armatures.new(f"Previs_Rig_{cid}")
    arm_obj = bpy.data.objects.new(f"Char_{cname}", arm_data)
    collection.objects.link(arm_obj)

    # Key vertical heights (meters * s)
    z_ankle = 0.08 * s
    z_knee = 0.48 * s
    z_hip = 0.90 * s
    z_chest = 1.38 * s
    z_neck = 1.47 * s
    z_head_top = 1.74 * s
    x_hip = 0.105 * s
    x_shoulder = 0.215 * s
    z_shoulder = 1.38 * s
    z_elbow = 1.10 * s
    z_wrist = 0.84 * s

    # Build Edit Bones safely
    view_layer = bpy.context.view_layer
    prev_active = view_layer.objects.active
    view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode="EDIT")

    eb = arm_data.edit_bones

    def add_bone(name, head, tail, parent=None, roll=0.0):
        b = eb.new(name)
        b.head = Vector(head)
        b.tail = Vector(tail)
        b.roll = roll
        if parent is not None:
            b.parent = parent
        return b

    b_pelvis = add_bone("pelvis", (0, 0, z_hip), (0, 0, z_hip + 0.14 * s))
    b_torso = add_bone("torso", (0, 0, z_hip + 0.14 * s), (0, 0, z_neck), b_pelvis)
    b_head = add_bone("head", (0, 0, z_neck), (0, 0, z_head_top), b_torso)

    # Arms (pointing straight down in rest pose, roll=0 so local X bends forward/back cleanly!)
    b_uarm_l = add_bone("upper_arm_L", (-x_shoulder, 0, z_shoulder), (-x_shoulder, 0, z_elbow), b_torso)
    b_farm_l = add_bone("forearm_L", (-x_shoulder, 0, z_elbow), (-x_shoulder, 0, z_wrist), b_uarm_l)

    b_uarm_r = add_bone("upper_arm_R", (x_shoulder, 0, z_shoulder), (x_shoulder, 0, z_elbow), b_torso)
    b_farm_r = add_bone("forearm_R", (x_shoulder, 0, z_elbow), (x_shoulder, 0, z_wrist), b_uarm_r)

    # Legs (pointing straight down in rest pose)
    b_thigh_l = add_bone("thigh_L", (-x_hip, 0, z_hip), (-x_hip, 0, z_knee), b_pelvis)
    b_shin_l = add_bone("shin_L", (-x_hip, 0, z_knee), (-x_hip, 0, z_ankle), b_thigh_l)
    b_foot_l = add_bone("foot_L", (-x_hip, 0, z_ankle), (-x_hip, 0.18 * s, z_ankle), b_shin_l)

    b_thigh_r = add_bone("thigh_R", (x_hip, 0, z_hip), (x_hip, 0, z_knee), b_pelvis)
    b_shin_r = add_bone("shin_R", (x_hip, 0, z_knee), (x_hip, 0, z_ankle), b_thigh_r)
    b_foot_r = add_bone("foot_R", (x_hip, 0, z_ankle), (x_hip, 0.18 * s, z_ankle), b_shin_r)

    bpy.ops.object.mode_set(mode="OBJECT")

    # Set XYZ Euler rotation mode on all pose bones for predictable animation
    for pb in arm_obj.pose.bones:
        pb.rotation_mode = "XYZ"

    # Helper to attach a mesh part directly to a bone (in world-at-rest coordinates -> inverted into bone space)
    def attach_part(part_name, bm, bone_name, mat, smooth=True):
        part_obj = create_mesh_object(f"{cid}_{part_name}", bm, collection, mat, smooth=smooth)
        part_obj.parent = arm_obj
        part_obj.parent_type = "BONE"
        part_obj.parent_bone = bone_name
        bone = arm_data.bones[bone_name]
        # Compute parent inverse so mesh built in armature rest coordinates aligns seamlessly
        bone_tail_mat = Matrix.Translation(bone.tail_local) @ bone.matrix_local.to_3x3().to_4x4()
        part_obj.matrix_parent_inverse = bone_tail_mat.inverted()
        return part_obj

    # 1. Pelvis mesh (beveled hips + waist connector)
    bm = bmesh.new()
    bm_add_beveled_box(bm, (0.31 * s, 0.21 * s, 0.22 * s), (0, 0, z_hip + 0.06 * s), bevel=0.045 * s, segments=2)
    attach_part("Pelvis", bm, "pelvis", pants_mat, smooth=True)

    # 2. Torso mesh (beveled chest + waist overlap + shoulders — zero waist gap!)
    bm = bmesh.new()
    torso_bot = z_hip + 0.11 * s
    torso_top = z_neck - 0.02 * s
    bm_add_beveled_box(bm, (0.35 * s, 0.22 * s, torso_top - torso_bot), (0, 0, (torso_bot + torso_top) * 0.5), bevel=0.055 * s, segments=2)
    bm_add_sphere(bm, radius=0.068 * s, segments=12, rings=8, center=(-x_shoulder, 0, z_shoulder))
    bm_add_sphere(bm, radius=0.068 * s, segments=12, rings=8, center=(x_shoulder, 0, z_shoulder))
    attach_part("Torso", bm, "torso", shirt_mat, smooth=True)

    # 3. Head + Neck + Facing Visor/Nose cue (super helpful so V2V knows facing direction!)
    bm = bmesh.new()
    bm_add_cylinder(bm, radius=0.052 * s, depth=0.12 * s, segments=12, center=(0, 0, z_neck + 0.03 * s))
    bm_add_sphere(bm, radius=0.105 * s, segments=16, rings=12, center=(0, 0, z_neck + 0.16 * s), scale=(0.92, 1.0, 1.12))
    bm_add_box(bm, (0.03 * s, 0.045 * s, 0.045 * s), (0, 0.105 * s, z_neck + 0.155 * s))  # Nose cue facing +Y
    attach_part("Head", bm, "head", skin_mat, smooth=True)

    bm_v = bmesh.new()
    bm_add_box(bm_v, (0.12 * s, 0.025 * s, 0.032 * s), (0, 0.092 * s, z_neck + 0.185 * s))  # Sunglasses/brow cue
    attach_part("Visor", bm_v, "head", visor_mat, smooth=False)

    # 4. Arms (Upper arms shirt, Forearms + Hands skin)
    for side, sgn in (("L", -1), ("R", 1)):
        bm_u = bmesh.new()
        bm_add_capsule(bm_u, radius=0.052 * s, length=(z_shoulder - z_elbow), center=(sgn * x_shoulder, 0, (z_shoulder + z_elbow) * 0.5))
        attach_part(f"UpperArm_{side}", bm_u, f"upper_arm_{side}", shirt_mat, smooth=True)

        bm_f = bmesh.new()
        bm_add_capsule(bm_f, radius=0.043 * s, length=(z_elbow - z_wrist), center=(sgn * x_shoulder, 0, (z_elbow + z_wrist) * 0.5))
        bm_add_sphere(bm_f, radius=0.048 * s, segments=10, rings=8, center=(sgn * x_shoulder, 0, z_wrist - 0.03 * s), scale=(0.8, 1.1, 1.2))
        attach_part(f"Forearm_{side}", bm_f, f"forearm_{side}", skin_mat, smooth=True)

    # 5. Legs & Shoes
    for side, sgn in (("L", -1), ("R", 1)):
        bm_t = bmesh.new()
        bm_add_capsule(bm_t, radius=0.072 * s, length=(z_hip - z_knee), center=(sgn * x_hip, 0, (z_hip + z_knee) * 0.5))
        attach_part(f"Thigh_{side}", bm_t, f"thigh_{side}", pants_mat, smooth=True)

        bm_s = bmesh.new()
        bm_add_capsule(bm_s, radius=0.056 * s, length=(z_knee - z_ankle), center=(sgn * x_hip, 0, (z_knee + z_ankle) * 0.5))
        attach_part(f"Shin_{side}", bm_s, f"shin_{side}", pants_mat, smooth=True)

        bm_ft = bmesh.new()
        bm_add_box(bm_ft, (0.10 * s, 0.24 * s, z_ankle), (sgn * x_hip, 0.055 * s, z_ankle * 0.5))
        attach_part(f"Foot_{side}", bm_ft, f"foot_{side}", shoe_mat, smooth=False)

    if prev_active and prev_active.name in bpy.data.objects:
        view_layer.objects.active = prev_active

    return {
        "object": arm_obj,
        "height": height,
        "scale": s,
        "z_hip": z_hip,
        "position": vec3(char_cfg.get("start_position"), (0.0, 0.0, 0.0)),
    }


def _apply_pose_frame(arm_obj, frame: int, bone_rots: dict, pelvis_offset=(0.0, 0.0, 0.0)):
    """Keyframe pose bone Euler rotations (degrees) and pelvis local offset at `frame`."""
    pbones = arm_obj.pose.bones
    # Reset unspecified bones to zero so transitions stay clean
    for bname, pb in pbones.items():
        deg = bone_rots.get(bname, (0.0, 0.0, 0.0))
        pb.rotation_euler = Euler(tuple(math.radians(a) for a in deg), "XYZ")
        pb.keyframe_insert(data_path="rotation_euler", frame=frame)
        if bname == "pelvis":
            pb.location = Vector(pelvis_offset)
            pb.keyframe_insert(data_path="location", frame=frame)


def _compute_action_pose(atype: str, t_local: float, dur: float, seated: bool, scale: float, seat_drop: float):
    """Compute procedural pose (bone_rotations_deg, pelvis_local_offset) at local time t_local.
    Note on bone local axes (bones pointing -Z for limbs, +Z for spine/pelvis):
      - For limbs pointing DOWN (-Z), bone local +Y is -Z (down), local +X is +X (right), local +Z is +Y (forward).
        Rotating around local X by +angle swings limb FORWARD (+Y)!
        Rotating around local X by -angle swings limb BACKWARD (-Y)!
      - For spine/pelvis/head pointing UP (+Z), local +Y is +Z (up), local +X is +X, local +Z is -Y.
        Rotating around local X by +angle leans FORWARD (+Y)!
    """
    rots = {}
    pelvis_off = [0.0, 0.0, 0.0]

    # Seated base posture (can be layered with talk/wave/point/look_around)
    if seated or atype in ("sit", "drive"):
        # Pelvis bone points +Z, so bone local Y is world +Z!
        pelvis_off[1] = -seat_drop
        rots["thigh_L"] = (86.0, 0.0, 4.0)
        rots["thigh_R"] = (86.0, 0.0, -4.0)
        rots["shin_L"] = (-84.0, 0.0, 0.0)
        rots["shin_R"] = (-84.0, 0.0, 0.0)
        rots["upper_arm_L"] = (18.0, 0.0, 8.0)
        rots["upper_arm_R"] = (18.0, 0.0, -8.0)
        rots["forearm_L"] = (55.0, 0.0, -10.0)
        rots["forearm_R"] = (55.0, 0.0, 10.0)
        if atype == "drive":
            rots["upper_arm_L"] = (58.0, 0.0, -10.0)
            rots["upper_arm_R"] = (58.0, 0.0, 10.0)
            rots["forearm_L"] = (32.0, 0.0, -12.0)
            rots["forearm_R"] = (32.0, 0.0, 12.0)
            rots["torso"] = (-6.0, 0.0, 0.0)

    if atype in ("idle", "sit"):
        breath = math.sin(t_local * 2.2)
        rots["torso"] = (2.0 + breath * 1.5, math.sin(t_local * 0.9) * 2.5, 0.0)
        rots["head"] = (-1.5 * breath, math.sin(t_local * 0.7) * 5.0, 0.0)
        if not seated and atype == "idle":
            rots["upper_arm_L"] = (4.0, 0.0, 6.0 + breath * 1.5)
            rots["upper_arm_R"] = (4.0, 0.0, -6.0 - breath * 1.5)
            rots["forearm_L"] = (12.0, 0.0, 0.0)
            rots["forearm_R"] = (12.0, 0.0, 0.0)

    elif atype == "walk":
        freq = 1.85  # steps/sec cycle (~1.85 half-cycles -> 0.92 full cycles/sec)
        ph = t_local * freq * math.pi
        s_wave = math.sin(ph)
        c_wave = math.cos(ph)
        # Pelvis vertical bounce (2x stride frequency)
        pelvis_off[1] = -0.025 * scale + abs(s_wave) * 0.035 * scale
        rots["pelvis"] = (0.0, s_wave * 5.0, s_wave * 2.5)
        rots["torso"] = (4.0, -s_wave * 7.0, -s_wave * 2.0)
        rots["head"] = (-2.0, s_wave * 3.0, 0.0)
        # Legs
        rots["thigh_L"] = (s_wave * 28.0, 0.0, 0.0)
        rots["thigh_R"] = (-s_wave * 28.0, 0.0, 0.0)
        rots["shin_L"] = (-max(0.0, -c_wave) * 44.0 - 6.0, 0.0, 0.0)
        rots["shin_R"] = (-max(0.0, c_wave) * 44.0 - 6.0, 0.0, 0.0)
        # Opposite arms
        rots["upper_arm_L"] = (-s_wave * 24.0, 0.0, 6.0)
        rots["upper_arm_R"] = (s_wave * 24.0, 0.0, -6.0)
        rots["forearm_L"] = (18.0 + max(0.0, -s_wave) * 18.0, 0.0, 0.0)
        rots["forearm_R"] = (18.0 + max(0.0, s_wave) * 18.0, 0.0, 0.0)

    elif atype == "run":
        freq = 3.2
        ph = t_local * freq * math.pi
        s_wave = math.sin(ph)
        c_wave = math.cos(ph)
        pelvis_off[1] = -0.05 * scale + abs(s_wave) * 0.08 * scale
        rots["pelvis"] = (8.0, s_wave * 9.0, s_wave * 4.0)
        rots["torso"] = (14.0, -s_wave * 12.0, 0.0)
        rots["head"] = (-10.0, s_wave * 5.0, 0.0)
        rots["thigh_L"] = (s_wave * 52.0 + 10.0, 0.0, 0.0)
        rots["thigh_R"] = (-s_wave * 52.0 + 10.0, 0.0, 0.0)
        rots["shin_L"] = (-max(0.0, -c_wave) * 82.0 - 14.0, 0.0, 0.0)
        rots["shin_R"] = (-max(0.0, c_wave) * 82.0 - 14.0, 0.0, 0.0)
        rots["upper_arm_L"] = (-s_wave * 48.0, 0.0, 10.0)
        rots["upper_arm_R"] = (s_wave * 48.0, 0.0, -10.0)
        rots["forearm_L"] = (78.0, 0.0, 0.0)
        rots["forearm_R"] = (78.0, 0.0, 0.0)

    elif atype == "stand_up":
        p = clamp(t_local / max(0.1, dur), 0.0, 1.0)
        smooth_p = p * p * (3.0 - 2.0 * p)
        inv = 1.0 - smooth_p
        pelvis_off[1] = -seat_drop * inv
        rots["thigh_L"] = (86.0 * inv, 0.0, 0.0)
        rots["thigh_R"] = (86.0 * inv, 0.0, 0.0)
        rots["shin_L"] = (-84.0 * inv, 0.0, 0.0)
        rots["shin_R"] = (-84.0 * inv, 0.0, 0.0)
        rots["torso"] = (math.sin(smooth_p * math.pi) * 22.0, 0.0, 0.0)

    elif atype in ("talk", "gesture"):
        g1 = math.sin(t_local * 3.6)
        g2 = math.sin(t_local * 2.3 + 1.1)
        rots["torso"] = (4.0 + g2 * 3.0, g1 * 5.0, 0.0)
        rots["head"] = (g1 * 6.0, g2 * 8.0, 0.0)
        rots["upper_arm_R"] = (32.0 + g1 * 18.0, 0.0, -16.0 - abs(g2) * 10.0)
        rots["forearm_R"] = (65.0 + g2 * 22.0, 0.0, 14.0)
        rots["upper_arm_L"] = (24.0 + g2 * 14.0, 0.0, 14.0)
        rots["forearm_L"] = (55.0 + g1 * 18.0, 0.0, -12.0)

    elif atype == "wave":
        w = math.sin(t_local * 7.5)
        rots["torso"] = (2.0, -6.0, -4.0)
        rots["head"] = (-3.0, 6.0, w * 4.0)
        rots["upper_arm_R"] = (24.0, 0.0, -108.0)
        rots["forearm_R"] = (18.0, 0.0, -58.0 + 22.0 * w)
        if not seated:
            rots["upper_arm_L"] = (5.0, 0.0, 8.0)
            rots["forearm_L"] = (14.0, 0.0, 0.0)

    elif atype == "point":
        p = clamp(t_local / 0.45, 0.0, 1.0)
        rots["torso"] = (5.0 * p, -8.0 * p, 0.0)
        rots["head"] = (0.0, 6.0 * p, 0.0)
        rots["upper_arm_R"] = (88.0 * p, 0.0, -6.0 * p)
        rots["forearm_R"] = (8.0 * p, 0.0, 0.0)
        if not seated:
            rots["upper_arm_L"] = (6.0, 0.0, 8.0)
            rots["forearm_L"] = (20.0, 0.0, 0.0)

    elif atype in ("crouch", "sneak"):
        pelvis_off[1] = -0.32 * scale
        ph = t_local * 2.4 * math.pi
        s_wave = math.sin(ph) * 0.4
        rots["torso"] = (26.0, 0.0, 0.0)
        rots["head"] = (-18.0, math.sin(t_local * 1.4) * 10.0, 0.0)
        rots["thigh_L"] = (58.0 + s_wave * 20.0, 0.0, 4.0)
        rots["thigh_R"] = (58.0 - s_wave * 20.0, 0.0, -4.0)
        rots["shin_L"] = (-86.0, 0.0, 0.0)
        rots["shin_R"] = (-86.0, 0.0, 0.0)
        rots["upper_arm_L"] = (32.0, 0.0, 14.0)
        rots["upper_arm_R"] = (32.0, 0.0, -14.0)
        rots["forearm_L"] = (55.0, 0.0, 0.0)
        rots["forearm_R"] = (55.0, 0.0, 0.0)

    elif atype == "look_around":
        sweep = math.sin(t_local * 1.9)
        rots["torso"] = (2.0, sweep * 14.0, 0.0)
        rots["head"] = (math.sin(t_local * 0.9) * 5.0, sweep * 42.0, 0.0)
        if not seated:
            rots["upper_arm_L"] = (8.0, 0.0, 8.0)
            rots["upper_arm_R"] = (8.0, 0.0, -8.0)
            rots["forearm_L"] = (18.0, 0.0, 0.0)
            rots["forearm_R"] = (18.0, 0.0, 0.0)

    elif atype in ("punch", "fight"):
        ph = t_local * 4.5
        jab = max(0.0, math.sin(ph))
        cross = max(0.0, -math.sin(ph))
        pelvis_off[1] = -0.08 * scale
        rots["pelvis"] = (4.0, (jab - cross) * 18.0, 0.0)
        rots["torso"] = (10.0, (jab - cross) * 22.0, 0.0)
        rots["thigh_L"] = (26.0, 0.0, 8.0)
        rots["thigh_R"] = (-16.0, 0.0, -8.0)
        rots["shin_L"] = (-28.0, 0.0, 0.0)
        rots["shin_R"] = (-22.0, 0.0, 0.0)
        rots["upper_arm_R"] = (48.0 + jab * 46.0, 0.0, -14.0)
        rots["forearm_R"] = (95.0 - jab * 82.0, 0.0, 10.0)
        rots["upper_arm_L"] = (48.0 + cross * 44.0, 0.0, 14.0)
        rots["forearm_L"] = (95.0 - cross * 80.0, 0.0, -10.0)

    elif atype == "fall":
        p = clamp(t_local / max(0.4, min(1.0, dur)), 0.0, 1.0)
        ease = p * p
        pelvis_off[1] = -0.78 * scale * ease
        rots["pelvis"] = (-82.0 * ease, 0.0, 12.0 * ease)
        rots["torso"] = (12.0 * ease, 0.0, 0.0)
        rots["upper_arm_L"] = (35.0 * ease, 0.0, 55.0 * ease)
        rots["upper_arm_R"] = (45.0 * ease, 0.0, -55.0 * ease)
        rots["thigh_L"] = (18.0 * ease, 0.0, 12.0 * ease)
        rots["thigh_R"] = (25.0 * ease, 0.0, -10.0 * ease)

    elif atype == "jump":
        p = (t_local % 1.2) / 1.2
        if p < 0.25:
            c = math.sin((p / 0.25) * math.pi * 0.5)
            pelvis_off[1] = -0.22 * scale * c
            rots["thigh_L"] = (42.0 * c, 0.0, 0.0)
            rots["thigh_R"] = (42.0 * c, 0.0, 0.0)
            rots["shin_L"] = (-68.0 * c, 0.0, 0.0)
            rots["shin_R"] = (-68.0 * c, 0.0, 0.0)
            rots["upper_arm_L"] = (-28.0 * c, 0.0, 10.0)
            rots["upper_arm_R"] = (-28.0 * c, 0.0, -10.0)
        elif p < 0.75:
            arc = math.sin(((p - 0.25) / 0.5) * math.pi)
            pelvis_off[1] = 0.45 * scale * arc
            rots["thigh_L"] = (28.0 * arc, 0.0, 0.0)
            rots["thigh_R"] = (28.0 * arc, 0.0, 0.0)
            rots["shin_L"] = (-42.0 * arc, 0.0, 0.0)
            rots["shin_R"] = (-42.0 * arc, 0.0, 0.0)
            rots["upper_arm_L"] = (125.0 * arc, 0.0, 18.0)
            rots["upper_arm_R"] = (125.0 * arc, 0.0, -18.0)
        else:
            l = math.sin(((p - 0.75) / 0.25) * math.pi)
            pelvis_off[1] = -0.18 * scale * l
            rots["thigh_L"] = (34.0 * l, 0.0, 0.0)
            rots["thigh_R"] = (34.0 * l, 0.0, 0.0)
            rots["shin_L"] = (-54.0 * l, 0.0, 0.0)
            rots["shin_R"] = (-54.0 * l, 0.0, 0.0)

    elif atype in ("celebrate", "hands_up"):
        bob = math.sin(t_local * 5.0)
        pelvis_off[1] = abs(bob) * 0.05 * scale
        rots["torso"] = (-6.0, bob * 5.0, 0.0)
        rots["head"] = (-10.0, 0.0, 0.0)
        rots["upper_arm_L"] = (145.0, 0.0, 26.0 + bob * 8.0)
        rots["upper_arm_R"] = (145.0, 0.0, -26.0 - bob * 8.0)
        rots["forearm_L"] = (18.0, 0.0, -10.0)
        rots["forearm_R"] = (18.0, 0.0, 10.0)

    return rots, tuple(pelvis_off)


def build_and_animate_characters(chars_cfg: list, prop_registry: dict, fps: int, duration_sec: float, collection) -> dict:
    """Create all characters first, then animate locations, facing, and skeletal poses."""
    char_registry = {}

    # Pass 1: Build rigs and initial positions
    for idx, ch in enumerate(chars_cfg):
        cid = str(ch.get("id", f"char_{idx + 1}"))
        meta = build_rigged_character(ch, collection)
        meta["config"] = ch
        arm_obj = meta["object"]
        start_pos = vec3(ch.get("start_position"), (0.0, 0.0, 0.0))

        # Snap to target_prop chair if first action is sit
        actions = ch.get("actions") or []
        if actions and str(actions[0].get("type", "")).lower() == "sit":
            tprop = actions[0].get("target_prop")
            if tprop and tprop in prop_registry:
                start_pos = prop_registry[tprop]["position"].copy()
                start_pos.z = 0.0

        meta["position"] = start_pos.copy()
        arm_obj.location = start_pos
        rot_z = math.radians(float(ch.get("rotation_z", 0.0)))
        arm_obj.rotation_euler = Euler((0.0, 0.0, rot_z), "XYZ")
        char_registry[cid] = meta

    def resolve_target_pos(target_id: str, fallback: Vector) -> Vector:
        if not target_id:
            return fallback
        if target_id in char_registry:
            return char_registry[target_id]["object"].location.copy()
        if target_id in prop_registry:
            return prop_registry[target_id]["position"].copy()
        return fallback

    # Pass 2: Resolve initial facing & animate each character
    for cid, meta in char_registry.items():
        ch = meta["config"]
        arm_obj = meta["object"]
        scale = meta["scale"]
        z_hip = meta["z_hip"]

        cur_pos = meta["position"].copy()
        cur_yaw = math.radians(float(ch.get("rotation_z", 0.0)))
        if ch.get("face_target"):
            cur_yaw = look_at_yaw(cur_pos, resolve_target_pos(ch["face_target"], cur_pos + Vector((0, 1, 0))))

        # Attach to moving vehicle/prop if specified
        attached = ch.get("attached_to")
        if attached and attached in prop_registry:
            host_obj = prop_registry[attached]["object"]
            arm_obj.parent = host_obj
            arm_obj.location = Vector((0.0, 0.0, 0.0))
            cur_pos = Vector((0.0, 0.0, 0.0))

        actions = ch.get("actions") or [{"type": "idle", "start_sec": 0.0, "end_sec": duration_sec}]
        actions = sorted(actions, key=lambda a: float(a.get("start_sec", 0.0)))

        # Keyframe initial root transform
        arm_obj.location = cur_pos
        arm_obj.rotation_euler = Euler((0.0, 0.0, cur_yaw), "XYZ")
        arm_obj.keyframe_insert(data_path="location", frame=1)
        arm_obj.keyframe_insert(data_path="rotation_euler", frame=1)

        step_frames = max(2, int(round(fps / 8.0)))  # ~8 pose samples/sec = smooth & lightweight

        for act in actions:
            atype = str(act.get("type", "idle")).lower()
            s_sec = clamp(float(act.get("start_sec", 0.0)), 0.0, duration_sec)
            e_sec = clamp(float(act.get("end_sec", duration_sec)), s_sec + 0.1, duration_sec)
            s_frame = int(round(s_sec * fps)) + 1
            e_frame = int(round(e_sec * fps)) + 1
            dur = max(0.1, e_sec - s_sec)

            seated = bool(act.get("seated", False)) or atype in ("sit", "drive")
            seat_drop = 0.43 * scale
            tprop = act.get("target_prop")
            if tprop and tprop in prop_registry:
                pinfo = prop_registry[tprop]
                if atype == "sit":
                    cur_pos = pinfo["position"].copy()
                    cur_pos.z = 0.0
                    cur_yaw = pinfo["rotation_z"]
                if pinfo["seat_z"] is not None:
                    seat_drop = clamp(z_hip - pinfo["seat_z"] + 0.05 * scale, 0.15, 0.65 * scale)

            # Determine movement waypoints if any
            waypoints = act.get("waypoints")
            to_pos = act.get("to_position")
            path_pts = None
            if isinstance(waypoints, list) and len(waypoints) >= 2:
                path_pts = [vec3(wp, (0.0, 0.0, 0.0)) for wp in waypoints]
                cur_pos = path_pts[0].copy()
            elif to_pos is not None:
                dst = vec3(to_pos, (0.0, 0.0, 0.0))
                path_pts = [cur_pos.copy(), dst]

            # Resolve explicit facing for this action
            action_face_target = act.get("face_target")
            if action_face_target:
                cur_yaw = look_at_yaw(cur_pos, resolve_target_pos(action_face_target, cur_pos + Vector((0, 1, 0))))
            elif "rotation_z" in act:
                cur_yaw = math.radians(float(act["rotation_z"]))

            # Keyframe root movement & pose along action duration
            frames = list(range(s_frame, e_frame, step_frames))
            if not frames or frames[-1] != e_frame:
                frames.append(e_frame)

            for f in frames:
                t_local = (f - s_frame) / float(fps)
                ratio = clamp(t_local / dur, 0.0, 1.0)

                if path_pts:
                    # Piecewise linear interpolation along waypoints
                    seg_count = len(path_pts) - 1
                    scaled = ratio * seg_count
                    seg_i = min(seg_count - 1, int(math.floor(scaled)))
                    seg_t = scaled - seg_i
                    pos_now = path_pts[seg_i].lerp(path_pts[seg_i + 1], seg_t)
                    yaw_now = look_at_yaw(path_pts[seg_i], path_pts[seg_i + 1])
                    arm_obj.location = pos_now
                    arm_obj.rotation_euler = Euler((0.0, 0.0, yaw_now), "XYZ")
                    arm_obj.keyframe_insert(data_path="location", frame=f)
                    arm_obj.keyframe_insert(data_path="rotation_euler", frame=f)
                    cur_pos = pos_now.copy()
                    cur_yaw = yaw_now
                else:
                    arm_obj.location = cur_pos
                    arm_obj.rotation_euler = Euler((0.0, 0.0, cur_yaw), "XYZ")
                    if f in (s_frame, e_frame):
                        arm_obj.keyframe_insert(data_path="location", frame=f)
                        arm_obj.keyframe_insert(data_path="rotation_euler", frame=f)

                bone_rots, pelvis_off = _compute_action_pose(atype, t_local, dur, seated, scale, seat_drop)
                _apply_pose_frame(arm_obj, f, bone_rots, pelvis_off)

        set_interpolation_for_object(arm_obj, "BEZIER")

    return char_registry


# =============================================================================
# CINEMATOGRAPHY CAMERA SYSTEM (Presets, Movements, Multi-Shot, Tracking)
# =============================================================================

def _eval_object_pos_at_frame(obj, frame: int) -> Vector:
    scene = bpy.context.scene
    scene.frame_set(frame)
    return obj.matrix_world.translation.copy()


def _resolve_subject(subject_id: str, char_registry: dict, prop_registry: dict):
    """Return (obj_or_None, focus_height_z)."""
    if subject_id in char_registry:
        h = char_registry[subject_id]["height"]
        return char_registry[subject_id]["object"], h * 0.72
    if subject_id in prop_registry:
        dims = prop_registry[subject_id]["dims"]
        return prop_registry[subject_id]["object"], max(0.5, dims[2] * 0.55)
    # Fallback to first character, or first prop
    if char_registry:
        first = next(iter(char_registry.values()))
        return first["object"], first["height"] * 0.72
    if prop_registry:
        first = next(iter(prop_registry.values()))
        return first["object"], max(0.5, first["dims"][2] * 0.55)
    return None, 1.3


def build_camera(cam_cfg: dict, char_registry: dict, prop_registry: dict, fps: int, duration_sec: float, collection):
    cam_data = bpy.data.cameras.new("Previs_Camera_Data")
    cam_data.lens = float(cam_cfg.get("lens_mm", 35.0))
    cam_data.clip_start = 0.1
    cam_data.clip_end = 250.0
    cam_obj = bpy.data.objects.new("Previs_Camera", cam_data)
    collection.objects.link(cam_obj)

    target_obj = bpy.data.objects.new("Previs_Camera_Target", None)
    target_obj.empty_display_type = "PLAIN_AXES"
    target_obj.empty_display_size = 0.35
    collection.objects.link(target_obj)

    # Track-To constraint keeps subject cleanly framed
    track = cam_obj.constraints.new(type="TRACK_TO")
    track.target = target_obj
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"

    bpy.context.scene.camera = cam_obj

    shots = cam_cfg.get("shots")
    if not isinstance(shots, list) or not shots:
        shots = [dict(cam_cfg, start_sec=0.0, end_sec=duration_sec)]

    for shot in shots:
        s_sec = clamp(float(shot.get("start_sec", 0.0)), 0.0, duration_sec)
        e_sec = clamp(float(shot.get("end_sec", duration_sec)), s_sec + 0.1, duration_sec)
        s_frame = int(round(s_sec * fps)) + 1
        e_frame = int(round(e_sec * fps)) + 1

        lens = float(shot.get("lens_mm", cam_cfg.get("lens_mm", 35.0)))
        cam_data.lens = lens
        cam_data.keyframe_insert(data_path="lens", frame=s_frame)

        # Explicit custom keyframes take priority
        kfs = shot.get("keyframes")
        if isinstance(kfs, list) and len(kfs) >= 1:
            for kf in kfs:
                f = int(round(float(kf.get("sec", 0.0)) * fps)) + 1
                cam_obj.location = vec3(kf.get("position"), (0.0, -5.0, 1.8))
                cam_obj.keyframe_insert(data_path="location", frame=f)
                target_obj.location = vec3(kf.get("look_at"), (0.0, 0.0, 1.2))
                target_obj.keyframe_insert(data_path="location", frame=f)
                if "lens_mm" in kf:
                    cam_data.lens = float(kf["lens_mm"])
                    cam_data.keyframe_insert(data_path="lens", frame=f)
            continue

        preset = str(shot.get("preset", "medium")).lower()
        movement = str(shot.get("movement", "static")).lower()
        shake = clamp(float(shot.get("handheld_shake", 0.0)), 0.0, 1.0)
        subj_obj, focus_z = _resolve_subject(str(shot.get("subject", "")), char_registry, prop_registry)
        from_id = str(shot.get("from_character", ""))

        # Sample shot motion over time
        sample_step = max(2, int(round(fps / 6.0)))
        frames = list(range(s_frame, e_frame, sample_step))
        if not frames or frames[-1] != e_frame:
            frames.append(e_frame)

        # Compute base camera & target start/end positions
        subj_start = _eval_object_pos_at_frame(subj_obj, s_frame) if subj_obj else Vector((0.0, 0.5, 0.0))
        subj_end = _eval_object_pos_at_frame(subj_obj, e_frame) if subj_obj else Vector((0.0, 0.5, 0.0))
        t_start = subj_start + Vector((0.0, 0.0, focus_z))

        # Base offset vector from subject to camera
        if preset in ("over_the_shoulder", "ots") and from_id in char_registry:
            from_meta = char_registry[from_id]
            from_obj = from_meta["object"]
            from_h = from_meta["height"]
            from_pos = _eval_object_pos_at_frame(from_obj, s_frame)
            # Adjust shoulder height automatically if foreground character starts seated
            f_acts = from_meta.get("config", {}).get("actions") or []
            is_seated_fg = bool(f_acts and (f_acts[0].get("seated") or str(f_acts[0].get("type", "")).lower() in ("sit", "drive")))
            shoulder_h = from_h * (0.64 if is_seated_fg else 0.84)
            dir_v = t_start - (from_pos + Vector((0.0, 0.0, shoulder_h)))
            dir_xy = Vector((dir_v.x, dir_v.y, 0.0))
            if dir_xy.length < 0.01:
                dir_xy = Vector((0.0, 1.0, 0.0))
            dir_xy.normalize()
            right_xy = Vector((dir_xy.y, -dir_xy.x, 0.0))
            # Positioned behind & slightly over right shoulder so foreground character frames the shot
            cam_start = from_pos - dir_xy * 1.45 + right_xy * 0.46 + Vector((0.0, 0.0, shoulder_h + 0.14))
        elif preset in ("wide", "establishing"):
            cam_start = Vector((0.0, -5.8, 2.4))
            t_start = Vector((0.0, 0.8, 1.1))
        elif preset == "close_up":
            cam_start = subj_start + Vector((0.25, -1.35, focus_z + 0.12))
        elif preset == "low_angle":
            cam_start = subj_start + Vector((0.6, -2.6, 0.55))
        elif preset in ("high_angle", "top_down"):
            cam_start = subj_start + Vector((0.0, -2.8, 4.4))
        elif preset == "chase_cam":
            cam_start = subj_start + Vector((0.0, -7.2, 2.3))
        elif preset == "side_tracking":
            cam_start = subj_start + Vector((5.5, 0.0, 1.65))
        else:  # medium
            cam_start = subj_start + Vector((0.5, -3.2, focus_z + 0.15))

        base_offset = cam_start - subj_start

        for f in frames:
            u = clamp((f - s_frame) / max(1.0, float(e_frame - s_frame)), 0.0, 1.0)
            subj_now = _eval_object_pos_at_frame(subj_obj, f) if subj_obj else Vector((0.0, 0.5, 0.0))
            tgt = subj_now + Vector((0.0, 0.0, focus_z)) if (movement == "follow" or preset in ("chase_cam", "side_tracking", "over_the_shoulder", "ots")) else t_start.copy()

            if movement == "follow" or preset in ("chase_cam", "side_tracking"):
                cpos = subj_now + base_offset
            else:
                cpos = cam_start.copy()
                to_tgt = (tgt - cam_start)
                fwd = to_tgt.normalized() if to_tgt.length > 0.01 else Vector((0.0, 1.0, 0.0))
                right = Vector((fwd.y, -fwd.x, 0.0))
                if right.length > 0.01:
                    right.normalize()
                else:
                    right = Vector((1.0, 0.0, 0.0))

                if movement == "dolly_in":
                    cpos = cam_start + fwd * (min(to_tgt.length * 0.42, 2.2) * u)
                elif movement == "dolly_out":
                    cpos = cam_start - fwd * (1.8 * u)
                elif movement == "truck_left":
                    cpos = cam_start - right * (2.2 * u)
                elif movement == "truck_right":
                    cpos = cam_start + right * (2.2 * u)
                elif movement in ("orbit_left", "orbit_right"):
                    ang = (math.radians(48.0) * u) * (1.0 if movement == "orbit_right" else -1.0)
                    rel_v = cam_start - tgt
                    rot_m = Matrix.Rotation(ang, 3, "Z")
                    cpos = tgt + (rot_m @ rel_v)
                elif movement == "crane_up":
                    cpos = cam_start + Vector((0.0, 0.0, 1.8 * u))
                elif movement == "crane_down":
                    cpos = cam_start + Vector((0.0, 0.0, -min(cam_start.z - 0.45, 1.5) * u))
                elif movement == "pan_left":
                    tgt = t_start - right * (2.5 * u)
                elif movement == "pan_right":
                    tgt = t_start + right * (2.5 * u)

            # Subtle organic handheld shake
            if shake > 0.0:
                t_sec = (f - 1) / float(fps)
                amp = shake * 0.22
                cpos += Vector((
                    math.sin(t_sec * 3.7) * amp,
                    math.cos(t_sec * 2.9) * amp * 0.5,
                    math.sin(t_sec * 4.3 + 0.7) * amp * 0.7,
                ))

            cam_obj.location = cpos
            target_obj.location = tgt
            cam_obj.keyframe_insert(data_path="location", frame=f)
            target_obj.keyframe_insert(data_path="location", frame=f)

    # Restore frame 1
    bpy.context.scene.frame_set(1)
    return cam_obj


# =============================================================================
# RENDER MODE & VIDEO EXPORT HELPERS (SHADED / CLAY / DEPTH FOR AI V2V)
# =============================================================================

def apply_aspect_ratio(scene, aspect: str, resolution_preset="540P"):
    if resolution_preset == "1080P":
        base = 1080
    elif resolution_preset == "720P":
        base = 720
    else:  # 540P — ultra fast & crisp for AI V2V
        base = 540
    if aspect == "9:16":
        w, h = base, int(round(base * 16 / 9))
    elif aspect == "1:1":
        w, h = base, base
    elif aspect == "2.39:1":
        w, h = int(round(base * 16 / 9)), int(round((base * 16 / 9) / 2.39))
    else:  # 16:9
        w, h = int(round(base * 16 / 9)), base
    # H.264 requires even dimensions
    scene.render.resolution_x = w - (w % 2)
    scene.render.resolution_y = h - (h % 2)
    scene.render.resolution_percentage = 100


def _configure_eevee_fast(scene, samples=8, disable_shadows=False):
    scene.render.engine = get_best_eevee_engine(scene)
    eevee = getattr(scene, "eevee", None)
    if eevee is None:
        return
    for attr, val in (
        ("taa_render_samples", samples),
        ("taa_samples", max(1, min(samples, 8))),
        ("use_raytracing", False),
        ("use_shadows", not disable_shadows),
    ):
        if hasattr(eevee, attr):
            try:
                setattr(eevee, attr, val)
            except Exception:
                pass


def apply_render_mode(context, mode: str, depth_near=1.0, depth_far=25.0, render_speed="WORKBENCH"):
    scene = context.scene
    view_layer = context.view_layer
    avail_engines = [item.identifier for item in scene.render.bl_rna.properties["engine"].enum_items]
    use_workbench = (render_speed == "WORKBENCH") and ("BLENDER_WORKBENCH" in avail_engines) and (mode != "DEPTH")

    if mode == "DEPTH":
        # Depth map is unlit flat emission: 1 sample + no shadows/raytracing is mathematically exact & 64x faster
        _configure_eevee_fast(scene, samples=1, disable_shadows=True)
        view_layer.material_override = get_depth_material(depth_near, depth_far)
        try:
            scene.view_settings.view_transform = "Standard"
        except Exception:
            pass
        if scene.world and scene.world.node_tree:
            for node in scene.world.node_tree.nodes:
                if node.type == "BACKGROUND":
                    node.inputs["Color"].default_value = (0.0, 0.0, 0.0, 1.0)
                    node.inputs["Strength"].default_value = 1.0
    elif use_workbench:
        scene.render.engine = "BLENDER_WORKBENCH"
        view_layer.material_override = None
        sh = scene.display.shading
        try:
            sh.light = "STUDIO"
            sh.show_shadows = True
            sh.shadow_intensity = 0.45
            sh.show_cavity = True
            scene.display.render_aa = "FXAA"
            if mode == "CLAY":
                sh.color_type = "SINGLE"
                sh.single_color = (0.74, 0.74, 0.74)
            else:  # SHADED
                sh.color_type = "MATERIAL"
        except Exception:
            pass
        try:
            scene.view_settings.view_transform = "Standard"
        except Exception:
            pass
    else:
        _configure_eevee_fast(scene, samples=8, disable_shadows=False)
        if mode == "CLAY":
            view_layer.material_override = get_clay_material()
        else:
            view_layer.material_override = None
        try:
            scene.view_settings.view_transform = "AgX"
        except Exception:
            pass

    # Update 3D viewport shading so user sees clean preview immediately
    if context.screen:
        for area in context.screen.areas:
            if area.type == "VIEW_3D":
                for space in area.spaces:
                    if space.type == "VIEW_3D":
                        if mode == "DEPTH":
                            space.shading.type = "RENDERED"
                        elif use_workbench:
                            space.shading.type = "SOLID"
                            try:
                                space.shading.color_type = "SINGLE" if mode == "CLAY" else "MATERIAL"
                                space.shading.show_shadows = True
                                space.shading.show_cavity = True
                            except Exception:
                                pass
                        else:
                            space.shading.type = "MATERIAL"
                        space.region_3d.view_perspective = "CAMERA"
                        break


def configure_video_output(scene, output_path: str):
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    scene.render.filepath = output_path
    img = scene.render.image_settings
    # Blender 5.0 uses media_type = 'VIDEO'; Blender 4.x uses file_format = 'FFMPEG'
    if hasattr(img, "media_type"):
        try:
            img.media_type = "VIDEO"
        except Exception:
            pass
    try:
        img.file_format = "FFMPEG"
    except Exception:
        pass
    try:
        scene.render.ffmpeg.format = "MPEG4"
        scene.render.ffmpeg.codec = "H264"
        scene.render.ffmpeg.constant_rate_factor = "MEDIUM"
        scene.render.ffmpeg.ffmpeg_preset = "REALTIME"
    except Exception:
        pass


# =============================================================================
# MASTER SCENE BUILDER PIPELINE
# =============================================================================

def build_scene_from_data(context, data: dict) -> str:
    scene = context.scene
    scene_cfg = data.get("scene") or {}
    fps = int(scene_cfg.get("fps", 24))
    duration_sec = clamp(float(scene_cfg.get("duration_sec", 6.0)), 1.0, 60.0)
    aspect = str(scene_cfg.get("aspect_ratio", "16:9"))

    scene.render.fps = fps
    scene.frame_start = 1
    scene.frame_end = max(2, int(round(duration_sec * fps)))
    scene.frame_set(1)

    props_ui = scene.previs_builder
    if aspect in ("16:9", "9:16", "1:1", "2.39:1"):
        props_ui.aspect_ratio = aspect
    apply_aspect_ratio(scene, props_ui.aspect_ratio, props_ui.resolution_preset)

    clear_default_startup_objects()
    clear_previs_collection()
    col = get_or_create_collection()

    # 1. Environment & Lighting
    env_cfg = scene_cfg.get("environment") or {"type": "indoor_room"}
    build_environment(env_cfg, col)

    # Auto-calibrate Depth Map near/far range to environment scale
    etype = str(env_cfg.get("type", "indoor_room")).lower()
    if etype in ("street", "city_street", "road", "alley", "highway", "outdoor", "park", "forest"):
        props_ui.depth_near = 1.5
        props_ui.depth_far = 35.0
    else:
        props_ui.depth_near = 0.6
        props_ui.depth_far = max(6.0, float(env_cfg.get("depth", 8.0)) + 1.5)

    # 2. Props (grounded & stacked deterministically)
    prop_registry = build_props(data.get("props") or [], fps, col)

    # 3. Rigged Characters + Skeletal Animations
    char_registry = build_and_animate_characters(data.get("characters") or [], prop_registry, fps, duration_sec, col)

    # 4. Camera & Shot Movement
    build_camera(data.get("camera") or {}, char_registry, prop_registry, fps, duration_sec, col)

    # 5. Store V2V companion prompt & apply chosen render mode
    props_ui.v2v_prompt = str(data.get("v2v_prompt", ""))
    props_ui.last_scene_name = str(scene_cfg.get("name", "Previs Scene"))
    apply_render_mode(context, props_ui.render_mode, props_ui.depth_near, props_ui.depth_far, props_ui.render_speed)

    return (
        f"Berhasil build '{props_ui.last_scene_name}': "
        f"{len(char_registry)} karakter, {len(prop_registry)} prop, {scene.frame_end} frame ({duration_sec:.1f}s)."
    )


# =============================================================================
# UI PROPERTIES & OPERATORS
# =============================================================================

def _on_render_settings_update(self, context):
    apply_aspect_ratio(context.scene, self.aspect_ratio, self.resolution_preset)
    apply_render_mode(context, self.render_mode, self.depth_near, self.depth_far, self.render_speed)


class PrevisBuilderProperties(bpy.types.PropertyGroup):
    sample_preset: bpy.props.EnumProperty(
        name="Contoh Scene",
        items=[
            ("CAFE", "Adegan Kafe Malam", "2 karakter (duduk + jalan & melambai), meja/laptop/kopi, OTS dolly"),
            ("CAR_CHASE", "Kejar-Kejaran Mobil", "Jalan kota malam, 2 mobil kejar-kejaran, pejalan kaki, chase cam"),
            ("DIALOGUE", "Konfrontasi Kantor", "2 karakter dialog & menunjuk di ruang kantor, orbit camera"),
        ],
        default="CAFE",
    )
    render_mode: bpy.props.EnumProperty(
        name="Mode V2V",
        items=[
            ("SHADED", "Shaded (Warna)", "Warna & bentuk jelas — cocok buat Artlist, Kling, Runway"),
            ("CLAY", "Clay (Abu-abu)", "Bentuk polos tanpa warna — fokus ke komposisi & gerak"),
            ("DEPTH", "Depth Map", "Hitam-putih kedalaman (dekat=putih, jauh=hitam) — cocok buat ComfyUI/ControlNet"),
        ],
        default="SHADED",
        update=_on_render_settings_update,
    )
    render_speed: bpy.props.EnumProperty(
        name="Mesin Render",
        items=[
            ("WORKBENCH", "Ultra Ringan (MacBook)", "Workbench — 20x lebih cepat, selesai hitungan detik!"),
            ("EEVEE_FAST", "EEVEE Ringan (8 Sample)", "Ada lampu & bayangan lembut, lebih lambat dari Workbench"),
        ],
        default="WORKBENCH",
        update=_on_render_settings_update,
    )
    depth_near: bpy.props.FloatProperty(
        name="Depth Near (m)",
        default=1.0,
        min=0.1,
        max=50.0,
        update=_on_render_settings_update,
    )
    depth_far: bpy.props.FloatProperty(
        name="Depth Far (m)",
        default=22.0,
        min=1.0,
        max=150.0,
        update=_on_render_settings_update,
    )
    aspect_ratio: bpy.props.EnumProperty(
        name="Rasio",
        items=[
            ("16:9", "16:9 (Landscape)", "YouTube / Film"),
            ("9:16", "9:16 (Vertical)", "Reels / TikTok / Shorts"),
            ("1:1", "1:1 (Square)", "Feed kotak"),
            ("2.39:1", "2.39:1 (Cinema)", "Widescreen sinematik"),
        ],
        default="16:9",
        update=_on_render_settings_update,
    )
    resolution_preset: bpy.props.EnumProperty(
        name="Resolusi",
        items=[
            ("540P", "Ringan 540p (Cepat)", "Sangat ringan di MacBook, sudah cukup tajam buat AI V2V"),
            ("720P", "HD 720p", "Standar 720p"),
            ("1080P", "Full HD 1080p", "Paling tajam, lebih berat"),
        ],
        default="540P",
        update=_on_render_settings_update,
    )
    output_dir: bpy.props.StringProperty(
        name="Folder Output",
        subtype="DIR_PATH",
        default=os.path.join(os.path.expanduser("~"), "Desktop", "Previs_Output"),
    )
    v2v_prompt: bpy.props.StringProperty(
        name="V2V Prompt",
        default="",
    )
    last_scene_name: bpy.props.StringProperty(
        name="Scene Aktif",
        default="Belum ada scene",
    )


class PREVIS_OT_copy_gemini_prompt(bpy.types.Operator):
    bl_idname = "previs.copy_gemini_prompt"
    bl_label = "Copy Prompt Template untuk Gemini"
    bl_description = "Salin instruksi sistem ke clipboard, lalu paste ke Gemini Pro + tulis skenario kamu"

    def execute(self, context):
        context.window_manager.clipboard = GEMINI_SYSTEM_PROMPT
        self.report({"INFO"}, "Prompt Gemini disalin! Paste ke gemini.google.com lalu tambahkan skenario kamu.")
        return {"FINISHED"}


class PREVIS_OT_paste_and_build(bpy.types.Operator):
    bl_idname = "previs.paste_and_build"
    bl_label = "Paste JSON & Build Scene"
    bl_description = "Baca hasil JSON dari clipboard (balasan Gemini Pro) dan langsung bangun 3D scene"

    def execute(self, context):
        raw = context.window_manager.clipboard
        try:
            data = parse_json_payload(raw)
            msg = build_scene_from_data(context, data)
        except Exception as exc:
            self.report({"ERROR"}, f"Gagal build scene: {exc}")
            return {"CANCELLED"}
        self.report({"INFO"}, msg)
        return {"FINISHED"}


class PREVIS_OT_load_json_file(bpy.types.Operator):
    bl_idname = "previs.load_json_file"
    bl_label = "Import File JSON"
    bl_description = "Pilih file .json blueprint dari komputer dan bangun 3D scene"

    filepath: bpy.props.StringProperty(subtype="FILE_PATH")
    filter_glob: bpy.props.StringProperty(default="*.json;*.txt", options={"HIDDEN"})

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        try:
            with open(self.filepath, "r", encoding="utf-8") as f:
                data = parse_json_payload(f.read())
            msg = build_scene_from_data(context, data)
        except Exception as exc:
            self.report({"ERROR"}, f"Gagal baca file: {exc}")
            return {"CANCELLED"}
        self.report({"INFO"}, msg)
        return {"FINISHED"}


class PREVIS_OT_load_sample(bpy.types.Operator):
    bl_idname = "previs.load_sample"
    bl_label = "Muat Contoh Scene"
    bl_description = "Coba langsung bangun salah satu contoh scene bawaan"

    def execute(self, context):
        key = context.scene.previs_builder.sample_preset
        data = SAMPLE_SCENES.get(key, SAMPLE_SCENES["CAFE"])
        msg = build_scene_from_data(context, data)
        self.report({"INFO"}, msg)
        return {"FINISHED"}


class PREVIS_OT_clear_scene(bpy.types.Operator):
    bl_idname = "previs.clear_scene"
    bl_label = "Hapus Scene Previs"
    bl_description = "Bersihkan semua objek yang dibuat oleh Previs Builder"

    def execute(self, context):
        clear_previs_collection()
        context.view_layer.material_override = None
        context.scene.previs_builder.last_scene_name = "Belum ada scene"
        context.scene.previs_builder.v2v_prompt = ""
        self.report({"INFO"}, "Scene Previs dibersihkan.")
        return {"FINISHED"}


class PREVIS_OT_copy_v2v_prompt(bpy.types.Operator):
    bl_idname = "previs.copy_v2v_prompt"
    bl_label = "Copy V2V Prompt"
    bl_description = "Salin prompt pendamping untuk ditempel di Artlist / Kling / Runway / ComfyUI"

    def execute(self, context):
        txt = context.scene.previs_builder.v2v_prompt
        if not txt:
            self.report({"WARNING"}, "Belum ada V2V prompt pada scene ini.")
            return {"CANCELLED"}
        context.window_manager.clipboard = txt
        self.report({"INFO"}, "V2V Prompt disalin ke clipboard!")
        return {"FINISHED"}


class PREVIS_OT_render_video(bpy.types.Operator):
    bl_idname = "previs.render_video"
    bl_label = "Render Video MP4 (Cepat)"
    bl_description = "Render animasi kamera sebagai file MP4 (membuka jendela progress, tekan Esc kapan saja untuk batal)"

    def execute(self, context):
        scene = context.scene
        props = scene.previs_builder
        if scene.camera is None:
            self.report({"ERROR"}, "Belum ada kamera aktif. Build scene dulu.")
            return {"CANCELLED"}

        out_dir = bpy.path.abspath(props.output_dir) or os.path.join(os.path.expanduser("~"), "Desktop", "Previs_Output")
        safe_name = re.sub(r"[^a-zA-Z0-9_-]+", "_", props.last_scene_name).strip("_") or "previs"
        mode_tag = props.render_mode.lower()
        out_file = os.path.join(out_dir, f"{safe_name}_{mode_tag}.mp4")

        apply_aspect_ratio(scene, props.aspect_ratio, props.resolution_preset)
        apply_render_mode(context, props.render_mode, props.depth_near, props.depth_far, props.render_speed)
        configure_video_output(scene, out_file)

        # INVOKE_DEFAULT opens Blender's live progress window so macOS never freezes and Esc cancels cleanly
        if bpy.app.background:
            bpy.ops.render.render(animation=True)
        else:
            bpy.ops.render.render("INVOKE_DEFAULT", animation=True)
        self.report({"INFO"}, f"Rendering dimulai -> hasil akan tersimpan di: {out_file}")
        return {"FINISHED"}


class PREVIS_OT_render_still(bpy.types.Operator):
    bl_idname = "previs.render_still"
    bl_label = "Render 1 Frame (PNG)"
    bl_description = "Render frame saat ini sebagai gambar PNG untuk cek cepat"

    def execute(self, context):
        scene = context.scene
        props = scene.previs_builder
        if scene.camera is None:
            self.report({"ERROR"}, "Belum ada kamera aktif. Build scene dulu.")
            return {"CANCELLED"}

        out_dir = bpy.path.abspath(props.output_dir) or os.path.join(os.path.expanduser("~"), "Desktop", "Previs_Output")
        os.makedirs(out_dir, exist_ok=True)
        safe_name = re.sub(r"[^a-zA-Z0-9_-]+", "_", props.last_scene_name).strip("_") or "previs"
        out_file = os.path.join(out_dir, f"{safe_name}_{props.render_mode.lower()}_f{scene.frame_current:03d}.png")

        apply_aspect_ratio(scene, props.aspect_ratio, props.resolution_preset)
        apply_render_mode(context, props.render_mode, props.depth_near, props.depth_far, props.render_speed)
        if hasattr(scene.render.image_settings, "media_type"):
            try:
                scene.render.image_settings.media_type = "IMAGE"
            except Exception:
                pass
        scene.render.image_settings.file_format = "PNG"
        scene.render.filepath = out_file

        if bpy.app.background:
            bpy.ops.render.render(write_still=True)
        else:
            bpy.ops.render.render("INVOKE_DEFAULT", write_still=True)
        self.report({"INFO"}, f"Frame akan disimpan ke: {out_file}")
        return {"FINISHED"}


class PREVIS_PT_main_panel(bpy.types.Panel):
    bl_label = "Previs Builder"
    bl_idname = "PREVIS_PT_main_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Previs Builder"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        props = scene.previs_builder

        # Step 1: Gemini Prompt
        box1 = layout.box()
        box1.label(text="1. Buat Blueprint di Gemini Pro", icon="TEXT")
        box1.operator("previs.copy_gemini_prompt", icon="COPYDOWN")

        # Step 2: Build Scene
        box2 = layout.box()
        box2.label(text="2. Bangun 3D Scene", icon="OUTLINER_OB_ARMATURE")
        row_main = box2.row()
        row_main.scale_y = 1.45
        row_main.operator("previs.paste_and_build", icon="PASTEDOWN")

        row_sub = box2.row(align=True)
        row_sub.operator("previs.load_json_file", icon="FILE_FOLDER")
        row_sub.operator("previs.clear_scene", text="Hapus", icon="TRASH")

        box2.separator()
        box2.label(text="Atau coba contoh cepat:")
        row_ex = box2.row(align=True)
        row_ex.prop(props, "sample_preset", text="")
        row_ex.operator("previs.load_sample", text="Muat", icon="PLAY")

        # Step 3: V2V Render
        box3 = layout.box()
        box3.label(text="3. Export untuk AI Video-to-Video", icon="RENDER_ANIMATION")
        box3.prop(props, "render_speed", text="Mesin")
        box3.prop(props, "render_mode", text="Mode")
        if props.render_mode == "DEPTH":
            row_d = box3.row(align=True)
            row_d.prop(props, "depth_near")
            row_d.prop(props, "depth_far")
        box3.prop(props, "aspect_ratio")
        box3.prop(props, "resolution_preset")

        row_fr = box3.row(align=True)
        row_fr.prop(scene, "frame_start", text="Mulai")
        row_fr.prop(scene, "frame_end", text="Akhir")
        box3.prop(props, "output_dir", text="Folder")

        row_r = box3.row()
        row_r.scale_y = 1.35
        row_r.operator("previs.render_video", icon="FILE_MOVIE")
        box3.operator("previs.render_still", icon="RENDER_STILL")

        # Step 4: Companion Prompt
        if props.v2v_prompt:
            box4 = layout.box()
            box4.label(text="Prompt AI Video-to-Video:", icon="SHADERFX")
            box4.prop(props, "v2v_prompt", text="")
            box4.operator("previs.copy_v2v_prompt", icon="COPYDOWN")


CLASSES = (
    PrevisBuilderProperties,
    PREVIS_OT_copy_gemini_prompt,
    PREVIS_OT_paste_and_build,
    PREVIS_OT_load_json_file,
    PREVIS_OT_load_sample,
    PREVIS_OT_clear_scene,
    PREVIS_OT_copy_v2v_prompt,
    PREVIS_OT_render_video,
    PREVIS_OT_render_still,
    PREVIS_PT_main_panel,
)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.previs_builder = bpy.props.PointerProperty(type=PrevisBuilderProperties)


def unregister():
    if hasattr(bpy.types.Scene, "previs_builder"):
        del bpy.types.Scene.previs_builder
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
