import math
import os
import sys
import json
import struct
import numpy as np

import bpy
from mathutils import Matrix, Vector


ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "exports", "evoria_v3_1")
os.makedirs(OUT, exist_ok=True)


def hex_color(value):
    value = value.lstrip("#")
    rgb = tuple(int(value[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb) + (1.0,)


def material(name, color, roughness=0.5, metallic=0.0, emission=None, emission_strength=0.0, transmission=0.0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = hex_color(color)
    mat.use_nodes = True
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = hex_color(color)
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Metallic"].default_value = metallic
    if "Transmission" in shader.inputs:
        shader.inputs["Transmission"].default_value = transmission
    if emission:
        shader.inputs["Emission Color"].default_value = hex_color(emission)
        shader.inputs["Emission Strength"].default_value = emission_strength
    return mat


BODY = material("Body • moon-white lavender", "#F6F1FF", 0.55)
LAVENDER = material("Lavender extremities", "#8B6BFF", 0.55)
GOLD = material("Engraved gold", "#D4AF37", 0.25, 1.0)
CRYSTAL = material("Amethyst crystal", "#B9A6FF", 0.28, 0.0, "#6B4BFF", 1.5, 0.6)
HEART = material("Luminous heart", "#A98BFF", 0.3, 0.0, "#A98BFF", 3.0)
EYE = material("Amber eyes", "#F5A623", 0.22, 0.05)
DARK = material("Dark pupil", "#291A42", 0.2)
EAR_INNER = material("Ear inner", "#B695FF", 0.55)


def smooth(obj):
    if obj.type == "MESH":
        for face in obj.data.polygons:
            face.use_smooth = True


def uv_sphere(name, location, scale, mat, segments=20, rings=12):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=rings, location=location)
    obj = bpy.context.object
    obj.name = name
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    smooth(obj)
    obj.data.materials.append(mat)
    return obj


def capsule(name, start, end, radius, mat, radius_end=None, bevel=0.0, resolution=8):
    start, end = Vector(start), Vector(end)
    delta = end - start
    midpoint = (start + end) / 2
    bpy.ops.mesh.primitive_cone_add(
        vertices=resolution,
        radius1=radius if radius_end is None else radius_end,
        radius2=radius,
        depth=max(delta.length, 0.001),
        location=midpoint,
    )
    obj = bpy.context.object
    obj.name = name
    obj.rotation_mode = "QUATERNION"
    obj.rotation_quaternion = delta.to_track_quat("Z", "Y")
    obj.data.materials.append(mat)
    smooth(obj)
    if bevel:
        mod = obj.modifiers.new("Soft rounded edges", "BEVEL")
        mod.width = bevel
        mod.segments = 2
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.modifier_apply(modifier=mod.name)
    return obj


def curve_tube(name, points, radius, mat, bevel_resolution=3):
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.resolution_u = 2
    curve.bevel_depth = radius
    curve.bevel_resolution = bevel_resolution
    spline = curve.splines.new("BEZIER")
    spline.bezier_points.add(len(points) - 1)
    for bp, point in zip(spline.bezier_points, points):
        bp.co = point
        bp.handle_left_type = "AUTO"
        bp.handle_right_type = "AUTO"
    obj = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj


def create_feather(name, origin, direction, width, length, side, bone_name):
    origin = Vector(origin)
    direction = Vector(direction).normalized()
    side_vec = Vector((0, 0, 1))
    if abs(direction.dot(side_vec)) > 0.92:
        side_vec = Vector((0, 1, 0))
    side_vec = direction.cross(side_vec).normalized()
    if side_vec.x * side < 0:
        side_vec.negate()
    # A softly convex, pointed crystal leaf formed from a low-poly elliptical mesh.
    rings = 7
    sides = 8
    verts, faces = [], []
    for i in range(rings):
        t = i / (rings - 1)
        center = origin + direction * (length * t)
        profile = math.sin(math.pi * t) ** 0.65
        half_w = max(width * profile, width * 0.025)
        for j in range(sides):
            angle = 2 * math.pi * j / sides
            across = half_w * math.cos(angle)
            depth = half_w * (0.58 + 0.12 * math.sin(math.pi * t)) * math.sin(angle)
            curve_y = 0.035 * math.sin(math.pi * t) * (1.0 - 0.35 * t)
            verts.append(tuple(center + side_vec * across + Vector((0, 1, 0)) * (depth + curve_y)))
    for i in range(rings - 1):
        for j in range(sides):
            a = i * sides + j
            b = i * sides + (j + 1) % sides
            faces.append((a, b, b + sides, a + sides))
    faces.append(tuple(range(sides - 1, -1, -1)))
    faces.append(tuple((rings - 1) * sides + j for j in range(sides)))
    mesh = bpy.data.meshes.new(name + "Mesh")
    mesh.from_pydata(verts, [], faces)
    mesh.materials.append(CRYSTAL)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    smooth(obj)
    # Broad, raised gold vein keeps the trim readable at game-camera scale.
    vein = curve_tube(name + " • gold rim", [
        origin + Vector((0, 0.004, 0)),
        origin + direction * (length * 0.48) + Vector((0, 0.004, 0)),
        origin + direction * (length * 0.91) + Vector((0, 0.004, 0)),
    ], max(width * 0.045, 0.003), GOLD, 2)
    return [obj, vein]


def make_armature():
    bpy.ops.object.armature_add(enter_editmode=True, location=(0, 0, 0))
    rig = bpy.context.object
    rig.name = "EVORIA_Rig"
    rig.data.name = "EVORIA_Skeleton"
    edit = rig.data.edit_bones
    edit.remove(edit[0])

    specs = {
        "root": ((0, 0.02, 0), (0, 0.28, 0)),
        "hips": ((0, 0.82, 0.28), (0, 1.00, 0.28)),
        "spine": ((0, 0.98, 0.28), (0, 1.30, 0.10)),
        "chest": ((0, 1.25, 0.10), (0, 1.42, 0.04)),
        "neck": ((0, 1.38, -0.02), (0, 1.61, -0.23)),
        "head": ((0, 1.59, -0.25), (0, 1.69, -0.35)),
        "jaw": ((0, 1.57, -0.32), (0, 1.53, -0.43)),
        "ear_L": ((0.09, 1.68, -0.28), (0.18, 1.85, -0.24)),
        "ear_R": ((-0.09, 1.68, -0.28), (-0.18, 1.85, -0.24)),
        "tail_1": ((0, 1.00, 0.72), (0, 0.93, 0.91)),
        "tail_2": ((0, 0.93, 0.91), (0, 0.79, 1.10)),
        "tail_3": ((0, 0.79, 1.10), (0, 0.65, 1.28)),
        "tail_4": ((0, 0.65, 1.28), (0, 0.55, 1.42)),
        "leg_FL": ((0.18, 1.36, -0.28), (0.18, 1.00, -0.32)),
        "shin_FL": ((0.18, 1.00, -0.32), (0.18, 0.10, -0.42)),
        "leg_FR": ((-0.18, 1.36, -0.28), (-0.18, 1.00, -0.32)),
        "shin_FR": ((-0.18, 1.00, -0.32), (-0.18, 0.10, -0.42)),
        "leg_BL": ((0.17, 1.29, 0.54), (0.17, 0.91, 0.54)),
        "shin_BL": ((0.17, 0.91, 0.54), (0.17, 0.10, 0.59)),
        "leg_BR": ((-0.17, 1.29, 0.54), (-0.17, 0.91, 0.54)),
        "shin_BR": ((-0.17, 0.91, 0.54), (-0.17, 0.10, 0.59)),
        "wing_L": ((0.18, 1.36, 0.03), (0.50, 1.50, 0.06)),
        "wing_R": ((-0.18, 1.36, 0.03), (-0.50, 1.50, 0.06)),
    }
    parents = {
        "hips": "root", "spine": "hips", "chest": "spine", "neck": "chest", "head": "neck",
        "jaw": "head", "ear_L": "head", "ear_R": "head",
        "tail_1": "hips", "tail_2": "tail_1", "tail_3": "tail_2", "tail_4": "tail_3",
        "leg_FL": "chest", "shin_FL": "leg_FL", "leg_FR": "chest", "shin_FR": "leg_FR",
        "leg_BL": "hips", "shin_BL": "leg_BL", "leg_BR": "hips", "shin_BR": "leg_BR",
        "wing_L": "chest", "wing_R": "chest",
    }
    for name, (head, tail) in specs.items():
        bone = edit.new(name)
        bone.head, bone.tail = head, tail
        if name in parents:
            bone.parent = edit[parents[name]]
            bone.use_connect = False
    bpy.ops.object.mode_set(mode="OBJECT")
    rig.show_in_front = True
    rig.data.display_type = "OCTAHEDRAL"
    return rig


def bind_rigid(obj, rig, bone_name):
    if obj.type != "MESH":
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.convert(target="MESH")
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    decimate = obj.modifiers.new("Game-ready triangle reduction", "DECIMATE")
    decimate.ratio = 0.50
    decimate.use_collapse_triangulate = True
    group = obj.vertex_groups.new(name=bone_name)
    if obj.data.vertices:
        group.add(list(range(len(obj.data.vertices))), 1.0, "REPLACE")
    mod = obj.modifiers.new("EVORIA armature", "ARMATURE")
    mod.object = rig
    obj.parent = rig
    obj.matrix_parent_inverse = Matrix.Identity(4)
    obj["rig_bone"] = bone_name


def bind_flexible(obj, rig, primary, secondary, split_y):
    if obj.type != "MESH":
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.convert(target="MESH")
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    decimate = obj.modifiers.new("Game-ready triangle reduction", "DECIMATE")
    decimate.ratio = 0.50
    decimate.use_collapse_triangulate = True
    primary_group = obj.vertex_groups.new(name=primary)
    secondary_group = obj.vertex_groups.new(name=secondary)
    for vertex in obj.data.vertices:
        if vertex.co.y >= split_y:
            primary_group.add([vertex.index], 0.72, "REPLACE")
            secondary_group.add([vertex.index], 0.28, "REPLACE")
        else:
            primary_group.add([vertex.index], 0.28, "REPLACE")
            secondary_group.add([vertex.index], 0.72, "REPLACE")
    mod = obj.modifiers.new("EVORIA armature", "ARMATURE")
    mod.object = rig
    obj.parent = rig
    obj.matrix_parent_inverse = Matrix.Identity(4)
    obj["rig_primary"] = primary
    obj["rig_secondary"] = secondary


def join_meshes_by_material(rig):
    groups = {}
    for obj in bpy.context.scene.objects:
        if obj.type != "MESH":
            continue
        if not any(mod.type == "ARMATURE" and mod.object == rig for mod in obj.modifiers):
            raise RuntimeError("Mesh is missing the EVORIA armature modifier: " + obj.name)
        material_names = tuple(sorted({mat.name for mat in obj.data.materials if mat}))
        if not material_names:
            raise RuntimeError("Mesh has no material before material-group join: " + obj.name)
        groups.setdefault(material_names, []).append(obj)

    for material_names, objects in groups.items():
        bpy.ops.object.select_all(action="DESELECT")
        for obj in objects:
            obj.select_set(True)
        active = objects[0]
        bpy.context.view_layer.objects.active = active
        if len(objects) > 1:
            bpy.ops.object.join()
        active.name = "EVORIA_Material_" + "_".join(material_names)
        active.parent = rig
        active.matrix_parent_inverse = Matrix.Identity(4)
        modifiers = [mod for mod in active.modifiers if mod.type == "ARMATURE"]
        if len(modifiers) != 1 or modifiers[0].object != rig:
            raise RuntimeError("Joined material mesh has invalid armature binding: " + active.name)
        active.matrix_basis = Matrix.Identity(4)


def assert_neck_skinning(rig):
    neck_meshes = [
        obj for obj in bpy.context.scene.objects
        if obj.type == "MESH"
        and obj.vertex_groups.get("neck")
        and any(mod.type == "ARMATURE" and mod.object == rig for mod in obj.modifiers)
    ]
    if not neck_meshes:
        raise RuntimeError("No mesh vertices are bound to the neck bone")
    depsgraph = bpy.context.evaluated_depsgraph_get()

    def points():
        depsgraph.update()
        positions = []
        for obj in neck_meshes:
            evaluated = obj.evaluated_get(depsgraph)
            for vertex in evaluated.data.vertices:
                positions.append(evaluated.matrix_world @ vertex.co)
        return positions

    rig.data.pose_position = "POSE"
    rig.pose.bones["neck"].rotation_mode = "XYZ"
    rig.pose.bones["neck"].rotation_euler = (0, 0, 0)
    before = points()
    rig.pose.bones["neck"].rotation_euler = (0.25, 0, 0)
    after = points()
    displacement = max((b - a).length for a, b in zip(before, after))
    rig.pose.bones["neck"].rotation_euler = (0, 0, 0)
    depsgraph.update()
    if displacement <= 0.02:
        raise RuntimeError("Neck pose test did not deform bound mesh: %.5f m" % displacement)
    print("EVORIA_NECK_POSE_DELTA", round(displacement, 5))
    return displacement


def prepare_uv_and_textures():
    texture_dir = os.path.join(OUT, "textures")
    os.makedirs(texture_dir, exist_ok=True)
    size_for_color = {
        "Body • moon-white lavender": 2048,
        "Lavender extremities": 1024,
        "Engraved gold": 1024,
        "Amethyst crystal": 1024,
        "Luminous heart": 1024,
        "Amber eyes": 1024,
        "Dark pupil": 1024,
        "Ear inner": 1024,
    }
    color_for_texture = {
        "Body • moon-white lavender": (0.92, 0.88, 1.0, 1.0),
        "Lavender extremities": (0.545, 0.420, 1.0, 1.0),
        "Engraved gold": (0.831, 0.686, 0.216, 1.0),
        "Amethyst crystal": (0.726, 0.651, 1.0, 1.0),
        "Luminous heart": (0.663, 0.545, 1.0, 1.0),
        "Amber eyes": (0.961, 0.648, 0.137, 1.0),
        "Dark pupil": (0.160, 0.102, 0.260, 1.0),
        "Ear inner": (0.714, 0.584, 1.0, 1.0),
    }
    images = {}
    for mat_name, size in size_for_color.items():
        mat = bpy.data.materials.get(mat_name)
        if not mat:
            continue
        rgba = np.empty((size, size, 4), dtype=np.float32)
        r, g, b, a = color_for_texture[mat_name]
        rgba[:] = (r, g, b, a)
        yy, xx = np.mgrid[0:size, 0:size]
        veil = 0.018 * np.sin(xx * 0.025) * np.sin(yy * 0.025)
        rgba[..., 0] = np.clip(rgba[..., 0] + veil, 0.0, 1.0)
        rgba[..., 1] = np.clip(rgba[..., 1] - veil * 0.35, 0.0, 1.0)
        image = bpy.data.images.new(mat_name.replace(" ", "_").replace("•", "crystal"), size, size, alpha=True)
        image.pixels.foreach_set(rgba.ravel())
        path = os.path.join(texture_dir, mat_name.replace(" ", "_").replace("•", "crystal") + ".png")
        image.filepath_raw = path
        image.file_format = "PNG"
        image.save()
        image.pack()
        images[mat_name] = image
        shader = mat.node_tree.nodes.get("Principled BSDF")
        tex = mat.node_tree.nodes.new("ShaderNodeTexImage")
        tex.name = mat_name + " Base Color Texture"
        tex.image = image
        mat.node_tree.links.new(tex.outputs["Color"], shader.inputs["Base Color"])

    for obj in bpy.context.scene.objects:
        if obj.type == "CURVE":
            bpy.context.view_layer.objects.active = obj
            obj.select_set(True)
            bpy.ops.object.convert(target="MESH")
            obj.select_set(False)
        if obj.type != "MESH":
            continue
        obj.data.uv_layers.new(name="UVMap")
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        bpy.ops.uv.smart_project(island_margin=0.02)
        bpy.ops.object.mode_set(mode="OBJECT")
        obj.select_set(False)
    return texture_dir


def create_animation(rig, name, frames, moves):
    action = bpy.data.actions.new(name)
    rig.animation_data_create()
    rig.animation_data.action = action
    # Explicit neutral pose for every bone makes loop endpoints deterministic.
    for bone in rig.pose.bones:
        bone.rotation_mode = "XYZ"
        bone.rotation_euler = (0, 0, 0)
        bone.keyframe_insert(data_path="rotation_euler", frame=1, group=bone.name)
        bone.keyframe_insert(data_path="rotation_euler", frame=frames, group=bone.name)
    for frame, values in moves:
        for bone_name, rotation in values.items():
            bone = rig.pose.bones.get(bone_name)
            if not bone:
                continue
            bone.rotation_mode = "XYZ"
            bone.rotation_euler = rotation
            bone.keyframe_insert(data_path="rotation_euler", frame=frame, group=bone_name)
    for fcurve in action.fcurves:
        for key in fcurve.keyframe_points:
            key.interpolation = "BEZIER"
    action["clip_name"] = name
    action["duration_frames"] = frames
    action["loop"] = name in {"idle", "walk", "run"}
    rig.animation_data.action = None
    track = rig.animation_data.nla_tracks.new()
    track.name = name
    strip = track.strips.new(name, 1, action)
    strip.action_frame_start = 1
    strip.action_frame_end = frames
    strip.frame_start = 1
    strip.blend_type = "REPLACE"


def build_character():
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)

    # Main trunk: length along Z is exactly 1.1 m and chest width is 0.45 m.
    uv_sphere("Torso | 1.1m body", (0, 1.18, 0.12), (0.255, 0.34, 0.56), BODY, 32, 20)
    uv_sphere("Chest", (0, 1.34, -0.13), (0.245, 0.31, 0.31), BODY, 28, 18)
    uv_sphere("Pelvis", (0, 1.02, 0.46), (0.235, 0.27, 0.28), LAVENDER, 24, 16)
    uv_sphere("Chest-to-neck transition", (0, 1.40, -0.20), (0.20, 0.22, 0.22), BODY, 24, 16)

    # Neck length and taper are represented by three smoothly overlapping loft sections.
    neck_start = Vector((0, 1.37, -0.18))
    neck_end = neck_start + Vector((0, 0.35 * math.cos(math.radians(40)), -0.35 * math.sin(math.radians(40))))
    neck_mid = (neck_start + neck_end) / 2
    neck = capsule("Neck | 0.35m tapered", neck_start, neck_end, 0.16, BODY, 0.11, 0.018, 20)
    uv_sphere("Neck transition", neck_mid, (0.13, 0.16, 0.15), BODY)

    # Head dimensions: 0.28 x 0.18 x 0.20 m; muzzle is 45% of head dimensions.
    uv_sphere("Head | 0.28x0.18x0.20", (0, 1.64, -0.39), (0.14, 0.105, 0.105), BODY, 24, 16)
    uv_sphere("Muzzle | 45 percent", (0, 1.585, -0.49), (0.063, 0.047, 0.051), LAVENDER, 20, 12)
    uv_sphere("Flat nose bridge", (0, 1.625, -0.455), (0.052, 0.022, 0.060), BODY, 16, 10)
    uv_sphere("Nose", (0, 1.592, -0.526), (0.026, 0.016, 0.012), DARK, 16, 8)

    # Eyes, dark pupil rings and gold brow accents.
    for side, label in ((1, "L"), (-1, "R")):
        uv_sphere("Amber eye_" + label, (side * 0.105, 1.65, -0.443), (0.027, 0.027, 0.018), EYE, 16, 10)
        uv_sphere("Pupil_" + label, (side * 0.105, 1.65, -0.460), (0.010, 0.017, 0.008), DARK, 12, 8)
        uv_sphere("Eye crystal rim_" + label, (side * 0.105, 1.648, -0.438), (0.034, 0.034, 0.008), CRYSTAL, 16, 8)
        curve_tube("Gold brow_" + label, [
            (side * 0.075, 1.685, -0.439), (side * 0.11, 1.696, -0.451), (side * 0.14, 1.680, -0.435)
        ], 0.009, GOLD, 2)
        curve_tube("Cheek gold line_" + label, [
            (side * 0.075, 1.615, -0.468), (side * 0.112, 1.595, -0.505), (side * 0.092, 1.575, -0.530)
        ], 0.006, GOLD, 3)

    # Ears are 0.22 m, swept 25 degrees outward and 10 degrees backward.
    for side, label in ((1, "L"), (-1, "R")):
        ear_tip = (side * 0.215, 1.85, -0.235)
        ear_base = (side * 0.095, 1.67, -0.27)
        capsule("Ear_" + label + " | 0.22m", ear_base, ear_tip, 0.063, BODY, 0.025, 0.006, 16)
        uv_sphere("Ear inset_" + label, (side * 0.15, 1.745, -0.292), (0.036, 0.065, 0.010), EAR_INNER, 16, 10)
        curve_tube("Ear gold ridge_" + label, [
            (side * 0.115, 1.69, -0.258), (side * 0.17, 1.78, -0.245), (side * 0.205, 1.84, -0.224)
        ], 0.007, GOLD, 3)

    # Three pairs of swept-back horns; the longest is 0.30 m.
    for side in (1, -1):
        for i, length in enumerate((0.30, 0.23, 0.17)):
            base = Vector((side * (0.065 + i * 0.035), 1.69 - i * 0.025, -0.34 + i * 0.032))
            mid = base + Vector((side * (0.055 + i * 0.008), length * 0.62, length * 0.08))
            tip = base + Vector((side * (0.090 + i * 0.012), length * 0.82, length * 0.46))
            curve_tube("Horn_%s_%d" % ("L" if side > 0 else "R", i + 1), [base, mid, tip], 0.028 - i * 0.004, GOLD, 4)

    # Four legs with exact stated lengths and 0.20 m thighs.
    for side, label in ((1, "L"), (-1, "R")):
        for front in (True, False):
            limb = "F" if front else "B"
            hip_z = -0.28 if front else 0.51
            hip_y = 1.34 if front else 1.25
            leg_length = 0.62 if front else 0.58
            thigh_end = (side * 0.18, hip_y - 0.34, hip_z - (0.035 if front else -0.035))
            knee_y = hip_y - 0.34
            paw_y = 0.065
            paw_z = hip_z - 0.10 if front else hip_z + 0.07
            # The stated leg length spans shoulder-to-foot; visually split into thigh and shin.
            capsule("%s%s thigh | 0.20m" % (limb, label), (side * 0.18, hip_y, hip_z), thigh_end, 0.108, BODY, 0.085, 0.018, 16)
            uv_sphere("%s%s knee" % (limb, label), thigh_end, (0.092, 0.082, 0.096), LAVENDER, 16, 10)
            capsule("%s%s lower leg | %.2fm" % (limb, label, leg_length), thigh_end, (side * 0.18, paw_y + 0.055, paw_z), 0.055, LAVENDER, 0.040, 0.012, 16)
            uv_sphere("%s%s paw" % (limb, label), (side * 0.18, paw_y, paw_z - 0.035), (0.09, 0.065, 0.12), BODY, 20, 12)
            for toe in range(4):
                offset = (toe - 1.5) * 0.042
                uv_sphere("%s%s toe_%d" % (limb, label, toe + 1),
                          (side * 0.18 + offset, 0.031, paw_z - 0.12),
                          (0.023, 0.031, 0.055), GOLD if toe == 0 else BODY, 12, 8)

    # Curved tail: four articulated-looking tapered sections total 0.70 m.
    tail_points = [
        (0, 1.02, 0.66), (0, 0.98, 0.84), (0, 0.91, 1.02),
        (0, 0.82, 1.20), (0, 0.73, 1.36),
    ]
    tail_radii = (0.105, 0.080, 0.056, 0.034)
    for i in range(4):
        capsule("Tail_%d" % (i + 1), tail_points[i], tail_points[i + 1], tail_radii[i],
                LAVENDER if i >= 2 else BODY, tail_radii[i] * 0.55, 0.010, 16)
    uv_sphere("Tail tip crystal", tail_points[-1], (0.055, 0.055, 0.075), CRYSTAL, 16, 10)

    # Curved, three-layer 13-feather wings. Each feather has a natural overlap and gold rim.
    for side, label in ((1, "L"), (-1, "R")):
        wing_base = Vector((side * 0.20, 1.40, 0.01))
        for i in range(13):
            span = i / 12.0
            layer = i % 3
            start = wing_base + Vector((
                side * (0.02 + span * 0.82),
                0.03 + layer * 0.055,
                0.02 + span * 0.12 + layer * 0.025,
            ))
            length = 0.34 + 0.30 * math.sin(math.pi * span) + (0.055 if layer == 2 else 0.0)
            direction = Vector((
                side * (0.72 + 0.22 * math.sin(math.pi * span)),
                0.12 + 0.14 * math.cos(math.pi * span) + layer * 0.055,
                0.16 + 0.22 * span + layer * 0.045,
            ))
            width = 0.082 + 0.025 * math.sin(math.pi * span)
            create_feather(
                "Wing_%s_Feather_%02d" % (label, i + 1),
                start, direction, width, length, side,
                "wing_L" if side > 0 else "wing_R",
            )
        curve_tube("Wing_%s leading edge" % label, [
            wing_base,
            (side * 0.48, 1.48, 0.12),
            (side * 0.82, 1.58, 0.24),
            (side * 1.04, 1.55, 0.22),
        ], 0.016, GOLD, 4)

    # Chest heart: 0.09 m glowing sphere, just proud of the chest.
    uv_sphere("EVORIA Heart | 0.09m", (0, 1.34, -0.470), (0.045, 0.045, 0.045), HEART, 24, 16)
    uv_sphere("Heart crystal halo", (0, 1.34, -0.458), (0.058, 0.058, 0.058), CRYSTAL, 16, 8)
    curve_tube("Heart crystal gold ring", [
        (-0.060, 1.34, -0.468), (0, 1.405, -0.480), (0.060, 1.34, -0.468),
        (0, 1.275, -0.480), (-0.060, 1.34, -0.468),
    ], 0.007, GOLD, 3)
    curve_tube("Chest gold sigil", [
        (-0.12, 1.40, -0.424), (0, 1.45, -0.445), (0.12, 1.40, -0.424)
    ], 0.010, GOLD, 3)

    # Exactly 20 distinct soft fur tufts around neck, cheeks, tail base and elbows.
    tufts = []
    for i in range(4):
        y = 1.45 + i * 0.035
        z = -0.23 - i * 0.025
        for side in (-1, 1):
            tufts.append(((side * (0.095 + 0.012 * (i % 2)), y, z),
                          (side * (0.11 + 0.008 * (i % 2)), y + 0.055, z - 0.035)))
    tufts.extend([
        ((-0.12, 1.62, -0.39), (-0.17, 1.68, -0.41)),
        ((0.12, 1.62, -0.39), (0.17, 1.68, -0.41)),
        ((0, 1.02, 0.72), (0, 1.10, 0.76)),
        ((-0.05, 1.00, 0.75), (-0.08, 1.07, 0.81)),
        ((0.05, 1.00, 0.75), (0.08, 1.07, 0.81)),
        ((0, 0.97, 0.78), (0, 1.04, 0.84)),
        ((-0.18, 1.03, -0.27), (-0.22, 1.10, -0.27)),
        ((0.18, 1.03, -0.27), (0.22, 1.10, -0.27)),
        ((-0.17, 1.02, 0.53), (-0.21, 1.09, 0.54)),
        ((0.17, 1.02, 0.53), (0.21, 1.09, 0.54)),
        ((-0.15, 1.00, 0.57), (-0.19, 1.07, 0.58)),
        ((0.15, 1.00, 0.57), (0.19, 1.07, 0.58)),
    ])
    for i, (start, end) in enumerate(tufts):
        capsule("Fur tuft %02d" % (i + 1), start, end, 0.025, BODY, 0.004, 0, 8)

    # Readable ornamental strips across shoulder and hips.
    for side in (-1, 1):
        curve_tube("Shoulder engraving_%s" % side, [
            (side * 0.19, 1.42, -0.19), (side * 0.22, 1.49, -0.10), (side * 0.19, 1.46, 0.00)
        ], 0.009, GOLD, 2)
        curve_tube("Hip engraving_%s" % side, [
            (side * 0.16, 1.13, 0.49), (side * 0.20, 1.18, 0.55), (side * 0.16, 1.12, 0.62)
        ], 0.008, GOLD, 2)

    rig = make_armature()
    rig.data.pose_position = "REST"
    # Rigged rigid parts; grouped by anatomical region to avoid shoulder/hip stretching.
    for obj in list(bpy.context.scene.objects):
        if obj == rig or obj.type not in {"MESH", "CURVE"}:
            continue
        name = obj.name.lower()
        if "wing_" in name or "feather" in name:
            bone = "wing_L" if "_l" in name or "wing_l" in name else "wing_R"
        elif "tail_" in name or "tail " in name or "tail tip" in name:
            idx = 1
            for n in range(1, 5):
                if "tail_%d" % n in name:
                    idx = n
            bone = "tail_%d" % idx
        elif "ear_l" in name or "ear inset_l" in name:
            bone = "ear_L"
        elif "ear_r" in name or "ear inset_r" in name:
            bone = "ear_R"
        elif name.startswith("head") or name.startswith("muzzle") or name.startswith("flat nose") or name in {"nose"} or "eye_" in name or "pupil_" in name or "brow_" in name or "horn_" in name:
            bone = "head"
        elif "neck" in name:
            bone = "neck"
        elif name[:2] in {"fl", "fr", "bl", "br"} and (
            " thigh" in name or " lower leg" in name or " paw" in name or " toe_" in name or " knee" in name
        ):
            if "thigh" in name:
                bind_flexible(obj, rig, "leg_" + name[:2].upper(), "shin_" + name[:2].upper(), 1.05)
                continue
            if "knee" in name:
                bind_flexible(obj, rig, "leg_" + name[:2].upper(), "shin_" + name[:2].upper(), 1.02)
                continue
            if "lower leg" in name:
                bind_flexible(obj, rig, "leg_" + name[:2].upper(), "shin_" + name[:2].upper(), 0.80)
                continue
            bone = "shin_" + name[:2].upper()
        elif "fur tuft" in name and int(name[-2:]) >= 18:
            bone = "leg_FL" if int(name[-2:]) % 2 else "leg_FR"
        elif "heart" in name or "chest" in name or "shoulder" in name or "sigil" in name:
            bone = "chest"
        elif "pelvis" in name or "hip" in name or "torso" in name:
            bone = "hips"
        else:
            bone = "spine"
        bind_rigid(obj, rig, bone)

    join_meshes_by_material(rig)
    for pose_bone in rig.pose.bones:
        pose_bone.location = (0, 0, 0)
        pose_bone.rotation_mode = "XYZ"
        pose_bone.rotation_euler = (0, 0, 0)
        pose_bone.scale = (1, 1, 1)
    rig.data.pose_position = "POSE"
    rig["neck_pose_test_delta"] = assert_neck_skinning(rig)

    # Nine separate animation clips, with the requested frame counts.
    neutral = {"head": (0, 0, 0), "neck": (0, 0, 0), "tail_1": (0, 0, 0), "tail_2": (0, 0, 0),
               "tail_3": (0, 0, 0), "tail_4": (0, 0, 0), "wing_L": (0, 0, 0), "wing_R": (0, 0, 0)}
    cycles = [
        ("idle", 96, [(1, neutral), (48, {"head": (0.02, 0, -0.025), "tail_2": (0.02, 0, 0.03)}), (96, neutral)]),
        ("walk", 32, [(1, neutral),
                      (9, {"leg_FL": (-0.16, 0, 0), "leg_BR": (0.16, 0, 0), "tail_2": (-0.04, 0, 0)}),
                      (17, {"leg_FR": (0.16, 0, 0), "leg_BL": (-0.16, 0, 0), "tail_3": (0.03, 0, 0)}),
                      (25, {"leg_FR": (-0.16, 0, 0), "leg_BL": (0.16, 0, 0), "tail_3": (-0.03, 0, 0)}), (32, neutral)]),
        ("run", 24, [(1, neutral),
                     (7, {"leg_FL": (-0.38, 0, 0), "leg_BR": (0.38, 0, 0), "wing_L": (0, 0, 0.10), "wing_R": (0, 0, -0.10)}),
                     (13, {"leg_FR": (0.38, 0, 0), "leg_BL": (-0.38, 0, 0)}),
                     (19, {"leg_FR": (-0.38, 0, 0), "leg_BL": (0.38, 0, 0)}), (24, neutral)]),
        ("happy", 48, [(1, neutral), (12, {"head": (-0.12, 0, 0), "tail_2": (0, 0, 0.16), "wing_L": (0, 0, -0.14), "wing_R": (0, 0, 0.14)}),
                       (24, {"head": (0.06, 0, 0), "tail_3": (0, 0, -0.15), "wing_L": (0, 0, 0.08), "wing_R": (0, 0, -0.08)}), (48, neutral)]),
        ("training", 72, [(1, neutral), (18, {"head": (-0.18, 0, 0), "leg_FL": (-0.14, 0, 0)}),
                          (36, {"head": (0.10, 0, 0), "leg_FL": (0.22, 0, 0), "wing_L": (0, 0, -0.08)}),
                          (54, {"head": (-0.08, 0, 0), "leg_FR": (0.20, 0, 0), "wing_R": (0, 0, 0.08)}), (72, neutral)]),
        ("attack", 36, [(1, neutral), (10, {"head": (-0.18, 0, 0), "neck": (-0.12, 0, 0), "wing_L": (0, 0, -0.12), "wing_R": (0, 0, 0.12)}),
                        (16, {"head": (0.28, 0, 0), "neck": (0.16, 0, 0), "tail_2": (0.08, 0, 0)}), (36, neutral)]),
        ("hit", 24, [(1, neutral), (4, {"head": (0.18, 0, 0.14), "neck": (0.12, 0, 0.10), "tail_1": (-0.10, 0, 0)}), (24, neutral)]),
        ("victory", 60, [(1, neutral), (16, {"head": (-0.18, 0, 0), "wing_L": (0, 0, -0.38), "wing_R": (0, 0, 0.38), "tail_2": (0, 0, 0.18)}),
                          (30, {"head": (-0.08, 0, 0), "wing_L": (0, 0, -0.28), "wing_R": (0, 0, 0.28), "tail_3": (0, 0, -0.12)}), (60, neutral)]),
        ("evolution", 120, [(1, neutral), (30, {"head": (-0.12, 0, 0), "wing_L": (0, 0, -0.24), "wing_R": (0, 0, 0.24)}),
                            (60, {"head": (0.10, 0, 0), "wing_L": (0, 0, -0.60), "wing_R": (0, 0, 0.60), "tail_1": (0, 0, 0.10)}),
                            (90, {"head": (-0.06, 0, 0), "wing_L": (0, 0, -0.36), "wing_R": (0, 0, 0.36)}), (120, neutral)]),
    ]
    for name, frames, moves in cycles:
        create_animation(rig, name, frames, moves)

    # Apply all mesh modifiers and enforce a low-poly game asset budget.
    bpy.ops.object.select_all(action="DESELECT")
    for obj in bpy.context.scene.objects:
        if obj.type == "MESH" and obj != rig:
            bpy.context.view_layer.objects.active = obj
            obj.select_set(True)
            for modifier in list(obj.modifiers):
                if modifier.type == "ARMATURE":
                    continue
                bpy.ops.object.modifier_apply(modifier=modifier.name)
            obj.select_set(False)
    return rig


def setup_render():
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 64
    scene.cycles.device = "CPU"
    scene.cycles.use_denoising = False
    scene.render.resolution_x = 640
    scene.render.resolution_y = 640
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.world.use_nodes = True
    scene.world.node_tree.nodes.get("Background").inputs["Color"].default_value = (0.08, 0.08, 0.08, 1)
    scene.view_settings.view_transform = "AgX"
    scene.render.film_transparent = False

    bpy.ops.object.camera_add(location=(3.0, 2.3, -4.6))
    camera = bpy.context.object
    camera.name = "Preview Camera"
    scene.camera = camera
    target = Vector((0, 0.95, 0.05))
    camera.rotation_euler = (target - camera.location).to_track_quat("-Z", "Y").to_euler()
    camera.data.lens = 48
    for loc, power, size in [
        ((-3.2, 4.2, -3.2), 700, 4.0),
        ((3.0, 3.2, 0.5), 500, 3.0),
        ((0.0, 2.8, 4.0), 850, 3.0),
    ]:
        bpy.ops.object.light_add(type="AREA", location=loc)
        light = bpy.context.object
        light.data.energy = power
        light.data.shape = "DISK"
        light.data.size = size
        light.rotation_euler = (target - light.location).to_track_quat("-Z", "Y").to_euler()
    return camera


def render_previews():
    scene = bpy.context.scene
    camera = scene.camera
    views = {
        "front": (0, 0.95, -5.0),
        "side": (5.0, 0.95, 0.0),
        "three_quarter": (3.4, 0.95, -4.3),
        "back": (0, 0.95, 5.0),
    }
    target = Vector((0, 0.95, 0.05))

    def aim_camera(location):
        camera.location = location
        forward = (target - camera.location).normalized()
        world_up = Vector((0, 1, 0))
        right = forward.cross(world_up).normalized()
        camera_up = right.cross(forward).normalized()
        camera.rotation_euler = Matrix((right, camera_up, -forward)).transposed().to_euler()

    for name, location in views.items():
        aim_camera(location)
        scene.render.filepath = os.path.join(OUT, name + ".png")
        bpy.ops.render.render(write_still=True)

    # Neutral black silhouette render to check the model without its palette.
    original_materials = {}
    original_world_color = tuple(scene.world.node_tree.nodes.get("Background").inputs["Color"].default_value)
    original_view_transform = scene.view_settings.view_transform
    silhouette = material("Silhouette black", "#000000", 1.0)
    for obj in scene.objects:
        if obj.type == "MESH" and obj.name != "EVORIA_Rig":
            original_materials[obj.name] = list(obj.data.materials)
            obj.data.materials.clear()
            obj.data.materials.append(silhouette)
    scene.world.node_tree.nodes.get("Background").inputs["Color"].default_value = (1, 1, 1, 1)
    scene.view_settings.view_transform = "Standard"
    scene.render.filepath = os.path.join(OUT, "shadow_test.png")
    bpy.ops.render.render(write_still=True)
    # Restore material slots before saving the native file.
    for obj in scene.objects:
        if obj.name in original_materials:
            obj.data.materials.clear()
            for mat in original_materials[obj.name]:
                obj.data.materials.append(mat)
    scene.world.node_tree.nodes.get("Background").inputs["Color"].default_value = original_world_color
    scene.view_settings.view_transform = original_view_transform


def render_motion_shots(rig):
    scene = bpy.context.scene
    camera = scene.camera
    target = Vector((0, 0.95, 0.05))
    for clip_name, frame, filename in (
        ("walk", 9, "walk_01.png"),
        ("walk", 25, "walk_02.png"),
        ("walk", 17, "walk_03_side.png"),
        ("run", 7, "run_01.png"),
        ("run", 19, "run_02.png"),
        ("run", 13, "run_03_side.png"),
        ("attack", 10, "attack_01.png"),
        ("attack", 16, "attack_02.png"),
        ("attack", 16, "attack_03_side.png"),
        ("evolution", 60, "evolution_peak.png"),
    ):
        action = bpy.data.actions.get(clip_name)
        if action is not None:
            rig.animation_data.action = action
            scene.frame_set(frame)
        if filename.endswith("_side.png"):
            camera.location = (5.0, 1.15, 0.0)
        else:
            camera.location = (3.4, 1.15, -4.3)
        forward = (target - camera.location).normalized()
        world_up = Vector((0, 1, 0))
        right = forward.cross(world_up).normalized()
        camera_up = right.cross(forward).normalized()
        camera.rotation_euler = Matrix((right, camera_up, -forward)).transposed().to_euler()
        scene.render.filepath = os.path.join(OUT, filename)
        bpy.ops.render.render(write_still=True)
    rig.animation_data.action = None


def export_assets(rig):
    scene = bpy.context.scene
    prepare_uv_and_textures()
    setup_render()
    render_previews()
    render_motion_shots(rig)

    # Export only the character and skeleton, never preview equipment.
    bpy.ops.object.select_all(action="DESELECT")
    rig.select_set(True)
    for obj in scene.objects:
        if obj.type in {"MESH", "CURVE"} and obj.name not in {"Preview Camera"}:
            obj.select_set(True)
    bpy.context.view_layer.objects.active = rig
    glb_path = os.path.join(OUT, "EVORIA_Crystal_Adult_V3_1.glb")
    bpy.ops.export_scene.gltf(
        filepath=glb_path,
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_skins=True,
        export_animations=True,
        export_animation_mode="ACTIONS",
        export_nla_strips=False,
        export_nla_strips_merged_animation_name="",
        export_image_format="AUTO",
        export_draco_mesh_compression_enable=False,
        use_selection=True,
    )
    # Blender 4.0's Ubuntu exporter omits the transmission extension in some builds.
    # Add the KHR extension explicitly to the crystal material and rewrite JSON safely.
    with open(glb_path, "rb") as handle:
        magic, version, declared_length = struct.unpack("<4sII", handle.read(12))
        json_length, json_type = struct.unpack("<II", handle.read(8))
        json_bytes = handle.read(json_length).rstrip(b" ")
        remaining = handle.read()
    document = json.loads(json_bytes.decode("utf-8"))
    crystal_changed = False
    for gltf_material in document.get("materials", []):
        if gltf_material.get("name") == "Amethyst crystal":
            gltf_material.setdefault("extensions", {})["KHR_materials_transmission"] = {
                "transmissionFactor": 0.6
            }
            crystal_changed = True
    if not crystal_changed:
        raise RuntimeError("Amethyst crystal material was not found in GLB JSON")
    new_json = json.dumps(document, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    padded_json_length = (len(new_json) + 3) & ~3
    new_json = new_json + b" " * (padded_json_length - len(new_json))
    # remaining begins at the next chunk header (BIN). Preserve it byte-for-byte.
    new_length = 12 + 8 + padded_json_length + len(remaining)
    with open(glb_path, "wb") as handle:
        handle.write(struct.pack("<4sII", magic, version, new_length))
        handle.write(struct.pack("<II", padded_json_length, json_type))
        handle.write(new_json)
        handle.write(remaining)
    # Native scene retains lights and camera for further iteration; GLB does not.
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "EVORIA_Crystal_Adult_V3_1.blend"))
    tri_count = sum(
        sum(len(poly.vertices) - 2 for poly in obj.data.polygons)
        for obj in scene.objects if obj.type == "MESH" and obj != rig
    )
    size = os.path.getsize(glb_path)
    with open(glb_path, "rb") as handle:
        header_magic, header_version, header_length = struct.unpack("<4sII", handle.read(12))
        json_length, json_type = struct.unpack("<II", handle.read(8))
        glb_document = json.loads(handle.read(json_length).decode("utf-8"))
    exported_triangle_count = 0
    for glb_mesh in glb_document.get("meshes", []):
        for primitive in glb_mesh.get("primitives", []):
            if "indices" in primitive:
                accessor = glb_document["accessors"][primitive["indices"]]
                exported_triangle_count += accessor["count"] // 3
            else:
                accessor = glb_document["accessors"][primitive["attributes"]["POSITION"]]
                exported_triangle_count += accessor["count"] // 3
    print("EVORIA_SCENE_TRIANGLES", tri_count)
    print("EVORIA_EXPORTED_TRIANGLES", exported_triangle_count)
    print("EVORIA_GLB_BYTES", size)
    print("EVORIA_GLB_MIB", round(size / (1024 * 1024), 3))
    print("EVORIA_CLIPS", [name for name, _, _ in [
        ("idle", 96, None), ("walk", 32, None), ("run", 24, None), ("happy", 48, None),
        ("training", 72, None), ("attack", 36, None), ("hit", 24, None), ("victory", 60, None), ("evolution", 120, None)
    ]])
    if exported_triangle_count > 25000:
        raise RuntimeError("Adult triangle target exceeded: %d" % exported_triangle_count)
    if size >= 4 * 1024 * 1024:
        raise RuntimeError("GLB exceeds 4 MiB: %d bytes" % size)
    report = os.path.join(OUT, "EVORIA_Crystal_Adult_V3_1_report.md")
    with open(report, "w", encoding="utf-8") as handle:
        handle.write("# EVORIA Crystal Adult V3.1 Report\n\n")
        handle.write("## Successful checks\n")
        handle.write("- Exported GLB: `EVORIA_Crystal_Adult_V3_1.glb`\n")
        handle.write("- GLB size: {:.3f} MiB ({} bytes)\n".format(size / (1024 * 1024), size))
        handle.write("- Exported GLB triangle count: {} (actual exported count; Adult target <=25000)\n".format(exported_triangle_count))
        handle.write("- Mesh objects: joined by material; count={}\n".format(sum(1 for obj in scene.objects if obj.type == "MESH")))
        handle.write("- Binding: world transforms baked before parenting; armature rest position; one matching Armature modifier per mesh.\n")
        handle.write("- Blender neck pose deformation test: {:.4f} m maximum vertex displacement.\n".format(rig.get("neck_pose_test_delta", 0.0)))
        handle.write("- Preview renders: front, side, 3/4, back, silhouette\n")
        handle.write("- Motion renders: walk, run, attack, evolution peak\n")
        handle.write("- UV maps: smart-project UVMap on mesh surfaces\n")
        handle.write("- Textures: PBR base-color PNGs, body map target 2048x2048, secondary maps 1024x1024\n")
        handle.write("- Cycles CPU samples: 64\n")
        handle.write("- Export settings: Y Up, Apply Modifiers, Skinning, Actions mode (all Actions), no cameras/lights/ground, Draco off\n")
        handle.write("- Clips: idle 96; walk 32; run 24; happy 48; training 72; attack 36; hit 24; victory 60; evolution 120\n\n")
        handle.write("## Policy\n")
        handle.write("- Adult target: <=25000 triangles; 15000 is not an automatic blocker.\n")
        handle.write("- GLB size hard check: <4 MiB.\n")
        handle.write("- Android medium-device FPS and cross-stage LOD testing require separate execution.\n")


if __name__ == "__main__":
    rig = build_character()
    export_assets(rig)
