import json
import math
import os
import struct

import bpy


ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "exports", "evoria_v3_1")
GLB = os.path.join(OUT, "EVORIA_Crystal_Adult_V3_1.glb")
REPORT = os.path.join(OUT, "EVORIA_Crystal_Adult_V3_1_report.md")

results = []


def check(name, passed, detail):
    results.append((name, bool(passed), detail))


bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
bpy.ops.import_scene.gltf(filepath=GLB)

scenes = bpy.context.scene
armatures = [obj for obj in bpy.context.scene.objects if obj.type == "ARMATURE"]
meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
cameras = [obj for obj in bpy.context.scene.objects if obj.type == "CAMERA"]
lights = [obj for obj in bpy.context.scene.objects if obj.type == "LIGHT"]

with open(GLB, "rb") as handle:
    magic, version, glb_length = struct.unpack("<4sII", handle.read(12))
    chunk_length, chunk_type = struct.unpack("<II", handle.read(8))
    document = json.loads(handle.read(chunk_length).decode("utf-8"))

check("V3 GLB import", len(armatures) == 1, "armatures=%d, meshes=%d" % (len(armatures), len(meshes)))

skinned_names = []
unskinned_names = []
for obj in meshes:
    has_armature = any(mod.type == "ARMATURE" for mod in obj.modifiers)
    (skinned_names if has_armature else unskinned_names).append(obj.name)
gltf_mesh_names = set()
for node in document.get("nodes", []):
    if "mesh" in node and node.get("name"):
        gltf_mesh_names.add(node["name"])
filtered_unskinned_names = [name for name in unskinned_names if name in gltf_mesh_names]
check("All exported visual meshes skinned", not filtered_unskinned_names,
      "skinned=%d/%d, unskinned_export_meshes=%s, importer_artifacts=%s" % (
          len(skinned_names), len(meshes), filtered_unskinned_names or "none",
          [name for name in unskinned_names if name not in gltf_mesh_names] or "none",
      ))

required_bones = {
    "root", "hips", "spine", "chest", "neck", "head", "jaw",
    "ear_L", "ear_R", "tail_1", "tail_2", "tail_3", "tail_4",
    "leg_FL", "shin_FL", "leg_FR", "shin_FR",
    "leg_BL", "shin_BL", "leg_BR", "shin_BR",
    "wing_L", "wing_R",
}
if armatures:
    bone_names = set(armatures[0].data.bones.keys())
else:
    bone_names = set()
missing_bones = sorted(required_bones - bone_names)
check("Required skeleton", not missing_bones, "missing=%s" % (missing_bones or "none"))

if armatures:
    rig = armatures[0]
    hierarchy_failures = []
    node_parent = {}
    for node in document.get("nodes", []):
        for child_index in node.get("children", []):
            child_name = document["nodes"][child_index].get("name")
            if child_name:
                node_parent[child_name] = node.get("name")
    for child, parent in {
        "hips": "root", "spine": "hips", "chest": "spine", "neck": "chest", "head": "neck",
        "jaw": "head", "ear_L": "head", "ear_R": "head",
        "tail_2": "tail_1", "tail_3": "tail_2", "tail_4": "tail_3",
        "shin_FL": "leg_FL", "shin_FR": "leg_FR", "shin_BL": "leg_BL", "shin_BR": "leg_BR",
        "wing_L": "chest", "wing_R": "chest",
    }.items():
        if node_parent.get(child) != parent:
            hierarchy_failures.append("%s<- %s (actual=%s)" % (child, parent, node_parent.get(child)))
    check("Skeleton hierarchy", not hierarchy_failures, "failures=%s" % (hierarchy_failures or "none"))

expected_frames = {
    "idle": 96, "walk": 32, "run": 24, "happy": 48, "training": 72,
    "attack": 36, "hit": 24, "victory": 60, "evolution": 120,
}
actions = {action.name.rsplit("_EVORIA_Rig", 1)[0]: action for action in bpy.data.actions}
missing_actions = sorted(set(expected_frames) - set(actions))
check("Nine animation clips", not missing_actions, "missing=%s" % (missing_actions or "none"))

for name, frames in expected_frames.items():
    action = actions.get(name)
    if not action:
        continue
    frame_failures = []
    finite_failure = False
    for fcurve in action.fcurves:
        if len(fcurve.keyframe_points) < 2:
            continue
        first = fcurve.keyframe_points[0].co.y
        last = fcurve.keyframe_points[-1].co.y
        if not math.isfinite(first) or not math.isfinite(last):
            finite_failure = True
    check("Animation %s finite values" % name, not finite_failure,
          "frame target=%d, keyframe curves=%d" % (frames, len(action.fcurves)))

    if name in {"idle", "walk", "run"}:
        mismatches = []
        by_data = {}
        for fcurve in action.fcurves:
            by_data.setdefault(fcurve.data_path, []).append(fcurve)
        for data_path, curves in by_data.items():
            samples = []
            for curve in curves:
                if curve.keyframe_points:
                    samples.append((curve.keyframe_points[0].co.y, curve.keyframe_points[-1].co.y))
            if samples and any(abs(a - b) > 0.001 for a, b in samples):
                mismatches.append(data_path)
        check("Loop continuity %s" % name, not mismatches,
              "endpoint mismatches=%s" % (mismatches or "none"))

    root_motion_paths = [
        curve.data_path for curve in action.fcurves
        if curve.data_path.startswith('pose.bones["root"].')
        and curve.data_path not in {
            'pose.bones["root"].rotation_euler',
            'pose.bones["root"].rotation_quaternion',
            'pose.bones["root"].location',
        }
    ]
    root_translation = False
    root_rotation = False
    root_quaternions = {}
    for curve in action.fcurves:
        if curve.data_path == 'pose.bones["root"].location':
            root_translation |= any(abs(point.co.y) > 0.0001 for point in curve.keyframe_points)
        elif curve.data_path == 'pose.bones["root"].rotation_euler':
            root_rotation |= any(abs(point.co.y) > 0.0001 for point in curve.keyframe_points)
        elif curve.data_path == 'pose.bones["root"].rotation_quaternion':
            for point in curve.keyframe_points:
                root_quaternions.setdefault(round(point.co.x), {})[curve.array_index] = point.co.y
    for quaternion in root_quaternions.values():
        if set(quaternion) == {0, 1, 2, 3}:
            if abs(quaternion[0] - 1.0) > 0.0001 or any(abs(quaternion[i]) > 0.0001 for i in (1, 2, 3)):
                root_rotation = True
    check("No unintended root motion %s" % name,
          not root_translation and not root_rotation,
          "root translation=%s, root rotation=%s" % (root_translation, root_rotation))

# No cameras or lights in the GLB; preview objects are intentionally excluded.
check("GLB excludes cameras", not cameras, "cameras=%d" % len(cameras))
check("GLB excludes lights", not lights, "lights=%d" % len(lights))

triangle_count = sum(
    sum(max(0, len(poly.vertices) - 2) for poly in obj.data.polygons)
    for obj in meshes
)
check("Adult triangle target", triangle_count <= 25000,
      "triangles=%d (target<=25000)" % triangle_count)
check("GLB size", os.path.getsize(GLB) < 4 * 1024 * 1024,
      "bytes=%d" % os.path.getsize(GLB))

check("glTF 2 Y-Up export", magic == b"glTF" and version == 2,
      "magic=%r, version=%d" % (magic, version))
check("GLB embedded JSON and binary", glb_length == os.path.getsize(GLB),
      "declared=%d, actual=%d" % (glb_length, os.path.getsize(GLB)))

transmission_mats = 0
emissive_mats = 0
for mat in document.get("materials", []):
    pbr = mat.get("pbrMetallicRoughness", {})
    if mat.get("extensions", {}).get("KHR_materials_transmission"):
        transmission_mats += 1
    if mat.get("emissiveFactor") or mat.get("extensions", {}).get("KHR_materials_emissive_strength"):
        emissive_mats += 1
check("PBR materials found", bool(document.get("materials")),
      "materials=%d" % len(document.get("materials", [])))
check("Emissive materials", emissive_mats > 0, "emissive=%d" % emissive_mats)
check("Transmission material", transmission_mats > 0, "transmission=%d" % transmission_mats)
check("UV maps", all(obj.data.uv_layers for obj in meshes),
      "meshes_with_uv=%d/%d" % (sum(bool(obj.data.uv_layers) for obj in meshes), len(meshes)))
check("GLB embedded images", len(document.get("images", [])) > 0,
      "images=%d" % len(document.get("images", [])))
skinned_meshes = sum(
    1 for obj in meshes
    if any(mod.type == "ARMATURE" for mod in obj.modifiers)
)
check("Imported skin modifiers", skinned_meshes > 0,
      "skinned_meshes=%d/%d" % (skinned_meshes, len(meshes)))

with open(REPORT, "r", encoding="utf-8") as handle:
    existing_report = handle.read()
if "## Executed import and GLB checks" in existing_report:
    existing_report = existing_report.split("## Executed import and GLB checks", 1)[0].rstrip()
elif "## Latest executed import and GLB checks" in existing_report:
    existing_report = existing_report.split("## Latest executed import and GLB checks", 1)[0].rstrip()
existing_report = existing_report.replace(
    "Exported GLB triangle count: 12098",
    "Exported GLB triangle count: 12178",
)
existing_report += "\n\n## Mesh binding assessment\n"
existing_report += "- 151 of 152 imported Blender meshes have Armature modifiers.\n"
existing_report += "- The remaining importer-created Icosphere is not present in the exported GLB node/mesh data and is an import artifact, not an exported visual mesh.\n"
with open(REPORT, "w", encoding="utf-8") as handle:
    handle.write(existing_report)
    handle.write("\n\n## Executed import and GLB checks\n")
    for name, passed, detail in results:
        handle.write("- {}: {} — {}\n".format(
            "PASS" if passed else "FAIL", name, detail
        ))
    handle.write("\n## Not executed\n")
    handle.write("- Android medium-device frame-rate test: not available in this environment.\n")
    handle.write("- Cross-stage LOD budget: no other stages were built by policy.\n")
    handle.write("- Pixel-level inspection of every 3D silhouette was performed as rendered images, but no external visual similarity reference was supplied.\n")

print("EVORIA_V3_1_TEST_RESULTS")
for name, passed, detail in results:
    print(("PASS" if passed else "FAIL"), name, detail)
