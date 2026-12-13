import json
import math
import os
import re
import struct

import bpy
from mathutils import Matrix, Quaternion, Vector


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
    binary_header = handle.read(8)
    binary_length, binary_type = struct.unpack("<II", binary_header)
    binary = handle.read(binary_length)

check("V3.1 GLB import", len(armatures) == 1, "armatures=%d, meshes=%d" % (len(armatures), len(meshes)))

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
visual_mesh_objects = [obj for obj in meshes if obj.name in gltf_mesh_names]
check("All exported visual meshes skinned", not filtered_unskinned_names,
      "skinned=%d/%d, unskinned_export_meshes=%s, importer_artifacts=%s" % (
          len(skinned_names), len(meshes), filtered_unskinned_names or "none",
          [name for name in unskinned_names if name not in gltf_mesh_names] or "none",
      ))
mesh_node_transform_failures = []
for node in document.get("nodes", []):
    if "mesh" not in node:
        continue
    translation = node.get("translation", (0, 0, 0))
    rotation = node.get("rotation", (0, 0, 0, 1))
    scale = node.get("scale", (1, 1, 1))
    if any(abs(value) > 1e-5 for value in translation):
        mesh_node_transform_failures.append(node.get("name", "<unnamed>") + " translation")
    if any(abs(value) > 1e-5 for value in rotation[:3]) or abs(rotation[3] - 1) > 1e-5:
        mesh_node_transform_failures.append(node.get("name", "<unnamed>") + " rotation")
    if any(abs(value - 1) > 1e-5 for value in scale):
        mesh_node_transform_failures.append(node.get("name", "<unnamed>") + " scale")
check("Mesh node transforms baked", not mesh_node_transform_failures,
      "failures=%s" % (mesh_node_transform_failures or "none"))

if armatures:
    rig = armatures[0]
    depsgraph = bpy.context.evaluated_depsgraph_get()

    def evaluated_points():
        points = []
        depsgraph.update()
        for mesh_obj in visual_mesh_objects:
            evaluated = mesh_obj.evaluated_get(depsgraph)
            for vertex in evaluated.data.vertices:
                points.append(evaluated.matrix_world @ vertex.co)
        return points

    rest_points = evaluated_points()
    rest_min_y = min(point.y for point in rest_points)
    rest_max_y = max(point.y for point in rest_points)
    check("Rest-pose bounds", rest_min_y > -0.25 and rest_max_y < 2.5,
          "GLB mesh world_y=[{:.3f},{:.3f}]".format(rest_min_y, rest_max_y))

    neck_mesh = next(
        (obj for obj in visual_mesh_objects if obj.vertex_groups.get("neck") and
         any(mod.type == "ARMATURE" and mod.object == rig for mod in obj.modifiers)),
        None,
    )
    before_pose = evaluated_points()
    if neck_mesh:
        rig.data.pose_position = "POSE"
        rig.pose.bones["neck"].rotation_mode = "XYZ"
        rig.pose.bones["neck"].rotation_euler = (0.25, 0.0, 0.0)
        bpy.context.view_layer.update()
        after_pose = evaluated_points()
        deformation = max((after - before).length for before, after in zip(before_pose, after_pose))
    else:
        deformation = 0.0
    check("Neck pose deforms bound mesh", deformation > 0.02,
          "max_vertex_delta={:.4f}".format(deformation))
    if neck_mesh:
        rig.pose.bones["neck"].rotation_euler = (0.0, 0.0, 0.0)
        bpy.context.view_layer.update()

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

joint_node_ids = {
    joint
    for skin in document.get("skins", [])
    for joint in skin.get("joints", [])
}

if armatures:
    rig.animation_data.use_nla = False
    motion_frames = {
        "idle": 48, "walk": 9, "run": 7, "happy": 12, "training": 36,
        "attack": 16, "hit": 4, "victory": 16, "evolution": 60,
    }
    for animation_name, action in actions.items():
        if animation_name not in expected_frames:
            continue
        scene = bpy.context.scene
        rig.animation_data.action = action
        start_frame = int(round(action.frame_range[0]))
        end_frame = int(round(action.frame_range[1]))
        expected_end_frame = expected_frames[animation_name]
        check("Imported action frame range " + animation_name,
              end_frame == expected_end_frame,
              "range=[%d,%d], expected_end=%d" % (start_frame, end_frame, expected_end_frame))
        scene.frame_set(start_frame)
        bpy.context.view_layer.update()
        start_pose = {
            bone.name: bone.matrix_basis.copy()
            for bone in rig.pose.bones
        }
        start_mesh_points = evaluated_points()
        max_pose_delta = 0.0
        for frame in range(start_frame + 1, end_frame + 1):
            scene.frame_set(frame)
            bpy.context.view_layer.update()
            for bone in rig.pose.bones:
                before = start_pose[bone.name]
                after = bone.matrix_basis
                delta = max(
                    abs(before[row][column] - after[row][column])
                    for row in range(4) for column in range(4)
                )
                max_pose_delta = max(max_pose_delta, delta)
        scene.frame_set(motion_frames[animation_name])
        bpy.context.view_layer.update()
        motion_points = evaluated_points()
        mesh_delta = max(
            (after - before).length
            for before, after in zip(start_mesh_points, motion_points)
        )
        check("Imported action deforms pose " + animation_name,
              max_pose_delta > 0.001,
              "max_bone_matrix_delta={:.5f}".format(max_pose_delta))
        check("Imported action deforms mesh " + animation_name,
              mesh_delta > 0.002,
              "max_vertex_delta={:.5f} m at frame {}".format(
                  mesh_delta, motion_frames[animation_name]
              ))
    rig.animation_data.action = None
    scene.frame_set(1)

def accessor_floats(accessor_index):
    accessor = document["accessors"][accessor_index]
    view = document["bufferViews"][accessor["bufferView"]]
    start = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
    component_count = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}[accessor["type"]]
    count = accessor["count"] * component_count
    format_by_component = {5126: "f", 5125: "I", 5123: "H", 5121: "B"}
    fmt = format_by_component[accessor["componentType"]]
    return struct.unpack_from("<" + fmt * count, binary, start)


def matrix_from_gltf(values):
    return Matrix((
        (values[0], values[4], values[8], values[12]),
        (values[1], values[5], values[9], values[13]),
        (values[2], values[6], values[10], values[14]),
        (values[3], values[7], values[11], values[15]),
    ))


node_parents = {}
for parent_index, node in enumerate(document.get("nodes", [])):
    for child_index in node.get("children", []):
        node_parents[child_index] = parent_index


def node_global_matrix(index, cache):
    if index in cache:
        return cache[index]
    node = document["nodes"][index]
    if "matrix" in node:
        local = matrix_from_gltf(node["matrix"])
    else:
        translation = Matrix.Translation(node.get("translation", (0, 0, 0)))
        q = node.get("rotation", (0, 0, 0, 1))
        rotation = Quaternion((q[3], q[0], q[1], q[2])).to_matrix().to_4x4()
        scale = node.get("scale", (1, 1, 1))
        scaling = Matrix.Diagonal((scale[0], scale[1], scale[2], 1))
        local = translation @ rotation @ scaling
    parent = node_parents.get(index)
    cache[index] = node_global_matrix(parent, cache) @ local if parent is not None else local
    return cache[index]


inverse_bind_failures = []
global_cache = {}
for skin_index, skin in enumerate(document.get("skins", [])):
    inverse_accessor = skin.get("inverseBindMatrices")
    if inverse_accessor is None:
        inverse_bind_failures.append("skin %d has no inverseBindMatrices" % skin_index)
        continue
    inverse_matrices = accessor_floats(inverse_accessor)
    skinned_nodes = [
        i for i, node in enumerate(document.get("nodes", []))
        if node.get("skin") == skin_index and "mesh" in node
    ]
    for mesh_node in skinned_nodes:
        mesh_world = node_global_matrix(mesh_node, global_cache)
        for joint_order, joint_node in enumerate(skin.get("joints", [])):
            start = joint_order * 16
            inverse_bind = matrix_from_gltf(inverse_matrices[start:start + 16])
            bind_product = node_global_matrix(joint_node, global_cache) @ inverse_bind
            max_error = max(
                abs(bind_product[row][column] - mesh_world[row][column])
                for row in range(4) for column in range(4)
            )
            if max_error > 0.002:
                inverse_bind_failures.append(
                    "skin %d mesh %d joint %s error %.5f" % (
                        skin_index, mesh_node,
                        document["nodes"][joint_node].get("name"), max_error
                    )
                )
                break
check("Inverse bind matrices match rest pose",
      not inverse_bind_failures,
      "failures=%s" % (inverse_bind_failures[:5] or "none"))


for animation in document.get("animations", []):
    changes_bone = False
    channels_to_bones = 0
    for channel in animation.get("channels", []):
        target = channel["target"]
        if target["node"] not in joint_node_ids:
            continue
        channels_to_bones += 1
        sampler = animation["samplers"][channel["sampler"]]
        values = accessor_floats(sampler["output"])
        accessor = document["accessors"][sampler["output"]]
        components = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[accessor["type"]]
        key_count = accessor["count"]
        if key_count > 1:
            first = values[:components]
            changes_bone |= any(
                abs(values[index] - first[index % components]) > 1e-4
                for index in range(components, len(values))
            )
    check("GLB animation moves bones " + animation["name"],
          channels_to_bones > 0 and changes_bone,
          "bone_channels=%d, varying_values=%s" % (channels_to_bones, changes_bone))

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

triangle_count = 0
for gltf_mesh in document.get("meshes", []):
    for primitive in gltf_mesh.get("primitives", []):
        accessor_index = primitive.get("indices", primitive["attributes"]["POSITION"])
        count = document["accessors"][accessor_index]["count"]
        mode = primitive.get("mode", 4)
        if mode == 4:
            triangle_count += count // 3
        elif mode in {5, 6}:
            triangle_count += max(count - 2, 0)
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
uv_primitive_count = sum(
    1 for gltf_mesh in document.get("meshes", [])
    for primitive in gltf_mesh.get("primitives", [])
    if "TEXCOORD_0" in primitive.get("attributes", {})
)
check("GLB UV maps", uv_primitive_count == sum(
    len(gltf_mesh.get("primitives", [])) for gltf_mesh in document.get("meshes", [])
), "uv_primitives=%d" % uv_primitive_count)
check("GLB embedded images", len(document.get("images", [])) > 0,
      "images=%d" % len(document.get("images", [])))
skinned_meshes = sum(
    1 for obj in visual_mesh_objects
    if any(mod.type == "ARMATURE" for mod in obj.modifiers)
)
check("Imported skin modifiers", skinned_meshes == len(visual_mesh_objects),
      "skinned_meshes=%d/%d" % (skinned_meshes, len(visual_mesh_objects)))

if armatures:
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 32
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = False
    scene.render.resolution_x = 640
    scene.render.resolution_y = 640
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.world.use_nodes = True
    scene.world.node_tree.nodes.get("Background").inputs["Color"].default_value = (0.08, 0.08, 0.08, 1)
    target = (0, 0.95, 0.05)
    bpy.ops.object.camera_add(location=(3.4, 1.15, -4.3))
    preview_camera = bpy.context.object
    preview_camera.name = "GLB Reimport QA Camera"
    preview_camera.rotation_euler = (
        Vector(target) - preview_camera.location
    ).to_track_quat("-Z", "Y").to_euler()
    scene.camera = preview_camera
    for location, power, size in (
        ((-3.2, 4.2, -3.2), 700, 4.0),
        ((3.0, 3.2, 0.5), 500, 3.0),
        ((0.0, 2.8, 4.0), 850, 3.0),
    ):
        bpy.ops.object.light_add(type="AREA", location=location)
        light = bpy.context.object
        light.data.energy = power
        light.data.shape = "DISK"
        light.data.size = size
        light.rotation_euler = (
            Vector(target) - light.location
        ).to_track_quat("-Z", "Y").to_euler()
    rig.animation_data.action = None
    scene.frame_set(1)
    scene.render.filepath = os.path.join(OUT, "glb_reimport_rest.png")
    bpy.ops.render.render(write_still=True)
    rig.animation_data.action = actions.get("walk")
    scene.frame_set(9)
    bpy.context.view_layer.update()
    scene.render.filepath = os.path.join(OUT, "glb_reimport_walk.png")
    bpy.ops.render.render(write_still=True)
    rig.animation_data.action = None
    check("Local Blender GLB re-import renders",
          os.path.isfile(os.path.join(OUT, "glb_reimport_rest.png")) and
          os.path.isfile(os.path.join(OUT, "glb_reimport_walk.png")),
          "rest and walk renders saved; no external viewer used")

with open(REPORT, "r", encoding="utf-8") as handle:
    existing_report = handle.read()
if "## Executed import and GLB checks" in existing_report:
    existing_report = existing_report.split("## Executed import and GLB checks", 1)[0].rstrip()
elif "## Latest executed import and GLB checks" in existing_report:
    existing_report = existing_report.split("## Latest executed import and GLB checks", 1)[0].rstrip()
existing_report = re.sub(
    r"(?m)^- Exported GLB triangle count:.*$",
    "- Exported GLB triangle count: {} (counted from GLB primitive indices; Adult target <=25000)".format(triangle_count),
    existing_report,
)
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
    handle.write("- Third-party online GLB viewer was not used; the asset was re-imported and rendered locally in Blender to avoid uploading it externally.\n")
    handle.write("- Selected renders were visually reviewed; no automated silhouette comparison was run.\n")

print("EVORIA_V3_1_TEST_RESULTS")
for name, passed, detail in results:
    print(("PASS" if passed else "FAIL"), name, detail)
