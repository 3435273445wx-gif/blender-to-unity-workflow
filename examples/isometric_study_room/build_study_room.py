"""
Isometric 等距视角温馨小书房 (Cozy Isometric Study Room)
适配版本: Blender 5.2.2 LTS (Cycles OPTIX GPU)
功能: 自动生成完整 3D 场景、程序化材质、冷暖层次布光，保存 .blend 文件并渲染主图与书桌特写。
"""

import math
import os
import random
import bpy
import bmesh
from mathutils import Vector, Euler, Matrix

# 固定随机种子，确保书本配色、排列、木板色差等可复现
random.seed(42)

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
BLEND_PATH = os.path.join(OUTPUT_DIR, "isometric_study_room.blend")
RENDER_MAIN_PATH = os.path.join(OUTPUT_DIR, "render_main.png")
RENDER_CLOSEUP_PATH = os.path.join(OUTPUT_DIR, "render_closeup.png")


# ==============================================================================
# 1. 基础场景清理与集合管理
# ==============================================================================

def clear_scene():
    """清空默认场景中的所有物体与残留数据块"""
    bpy.ops.wm.read_factory_settings(use_empty=True)


def get_or_create_collection(name, parent=None):
    """获取或创建指定名称的集合，方便在 Blender 大纲视图中分类管理"""
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    col = bpy.data.collections.new(name)
    if parent is None:
        bpy.context.scene.collection.children.link(col)
    else:
        parent.children.link(col)
    return col


def link_obj(obj, col):
    """将物体链接到指定集合（并移除其他集合中的重复链接）"""
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)
    return obj


# ==============================================================================
# 2. 几何建模辅助函数（带倒角与平滑着色，提升硬表面高光质感）
# ==============================================================================

def set_smooth(obj, smooth=True):
    """设置网格平滑或平直着色"""
    if obj.type != 'MESH' or not obj.data.polygons:
        return
    obj.data.polygons.foreach_set("use_smooth", [smooth] * len(obj.data.polygons))
    obj.data.update()


def add_bevel(obj, width=0.008, segments=2, angle_limit=math.radians(30)):
    """为物体添加倒角修改器，让边缘能捕捉柔和的高光"""
    mod = obj.modifiers.new(name="Bevel", type='BEVEL')
    mod.width = width
    mod.segments = segments
    mod.limit_method = 'ANGLE'
    mod.angle_limit = angle_limit
    mod.use_clamp_overlap = True
    return mod


def create_box(name, size, center, col, mat=None, bevel=0.006, segments=2, rotation=(0, 0, 0)):
    """按精确尺寸 (sx, sy, sz) 与中心点 (cx, cy, cz) 创建长方体"""
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    obj.location = Vector(center)
    obj.rotation_euler = Euler(rotation, 'XYZ')
    link_obj(obj, col)

    if mat is not None:
        obj.data.materials.append(mat)
    if bevel > 0:
        add_bevel(obj, width=bevel, segments=segments)
        set_smooth(obj, True)
    return obj


def create_box_bounds(name, x0, x1, y0, y1, z0, z1, col, mat=None, bevel=0.006, segments=2):
    """按精确边界区间 [x0, x1] x [y0, y1] x [z0, z1] 创建长方体，杜绝穿模"""
    size = (x1 - x0, y1 - y0, z1 - z0)
    center = ((x0 + x1) * 0.5, (y0 + y1) * 0.5, (z0 + z1) * 0.5)
    return create_box(name, size, center, col, mat=mat, bevel=bevel, segments=segments)


def create_cylinder(name, radius, depth, center, col, mat=None, vertices=32,
                    rotation=(0, 0, 0), bevel=0.0, radius2=None):
    """创建圆柱或圆台"""
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm = bmesh.new()
    r2 = radius if radius2 is None else radius2
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=vertices,
        radius1=radius,
        radius2=r2,
        depth=depth,
    )
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    obj.location = Vector(center)
    obj.rotation_euler = Euler(rotation, 'XYZ')
    link_obj(obj, col)
    if mat is not None:
        obj.data.materials.append(mat)
    if bevel > 0:
        add_bevel(obj, width=bevel, segments=2)
    set_smooth(obj, True)
    return obj


def create_sphere(name, radius, center, col, mat=None, scale=(1, 1, 1), segments=32, rings=16):
    """创建球体/椭球体"""
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segments, v_segments=rings, radius=radius)
    bmesh.ops.scale(bm, vec=Vector(scale), verts=bm.verts)
    bm.to_mesh(mesh)
    bm.free()

    obj = bpy.data.objects.new(name, mesh)
    obj.location = Vector(center)
    link_obj(obj, col)
    if mat is not None:
        obj.data.materials.append(mat)
    set_smooth(obj, True)
    return obj


def create_tube(name, p1, p2, radius, col, mat=None, vertices=20):
    """在空间两点 p1 -> p2 之间创建一根圆柱管/支架"""
    v1 = Vector(p1)
    v2 = Vector(p2)
    diff = v2 - v1
    length = diff.length
    if length < 1e-6:
        return None
    mid = (v1 + v2) * 0.5
    quat = diff.normalized().to_track_quat('Z', 'Y')
    obj = create_cylinder(name, radius, length, mid, col, mat=mat, vertices=vertices)
    obj.rotation_euler = quat.to_euler('XYZ')
    return obj


# ==============================================================================
# 3. 程序化材质库（Shader Nodes）
# ==============================================================================

def _new_principled(name):
    """新建材质并返回 (mat, nodes, links, bsdf)，兼容 Blender 3.6/4.x/5.x 与中英文界面"""
    mat = bpy.data.materials.new(name=name)
    if bpy.app.version < (5, 0, 0):
        mat.use_nodes = True
    nt = mat.node_tree
    nodes = nt.nodes
    links = nt.links
    bsdf = next((n for n in nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if bsdf is None:
        nodes.clear()
        out = nodes.new("ShaderNodeOutputMaterial")
        bsdf = nodes.new("ShaderNodeBsdfPrincipled")
        links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat, nodes, links, bsdf


# Blender 4.0+/5.x 与 Blender 3.6 之间的 Principled BSDF 端口名称兼容映射
_BSDF_INPUT_ALIASES = {
    "Coat Weight": ("Coat Weight", "Clearcoat"),
    "Transmission Weight": ("Transmission Weight", "Transmission"),
    "Subsurface Weight": ("Subsurface Weight", "Subsurface"),
    "Sheen Weight": ("Sheen Weight", "Sheen"),
    "Emission Color": ("Emission Color", "Emission"),
}


def set_input(node, name, value):
    """安全设置节点输入端口值，自动兼容 Blender 3.6 与 4.x/5.x 端口重命名"""
    candidates = _BSDF_INPUT_ALIASES.get(name, (name,))
    for cname in candidates:
        inp = node.inputs.get(cname)
        if inp is not None:
            inp.default_value = value
            return


def make_simple_mat(name, color, roughness=0.45, metallic=0.0, coat=0.0,
                    emission_color=None, emission_strength=0.0,
                    transmission=0.0, ior=1.45, subsurface=0.0):
    """创建干净的 Principled 材质"""
    mat, nodes, links, bsdf = _new_principled(name)
    set_input(bsdf, "Base Color", (*color[:3], 1.0))
    set_input(bsdf, "Roughness", roughness)
    set_input(bsdf, "Metallic", metallic)
    set_input(bsdf, "Coat Weight", coat)
    set_input(bsdf, "Transmission Weight", transmission)
    set_input(bsdf, "IOR", ior)
    set_input(bsdf, "Subsurface Weight", subsurface)
    if emission_color is not None and emission_strength > 0:
        set_input(bsdf, "Emission Color", (*emission_color[:3], 1.0))
        set_input(bsdf, "Emission Strength", emission_strength)
    return mat


def make_wood_mat(name, color_light, color_dark, scale=5.0, ring_stretch=(4.5, 0.55, 4.5),
                  roughness=0.38, bump_strength=0.05, coat=0.08):
    """程序化实木木纹材质（顺着木板长度自然拉伸，带细腻木纹纤维和微凹凸）"""
    mat, nodes, links, bsdf = _new_principled(name)

    tex_coord = nodes.new("ShaderNodeTexCoord")
    mapping = nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = ring_stretch

    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = 9.0
    noise.inputs["Roughness"].default_value = 0.58
    noise.inputs["Distortion"].default_value = 1.2

    wave = nodes.new("ShaderNodeTexWave")
    wave.wave_type = 'BANDS'
    wave.bands_direction = 'X'
    wave.inputs["Scale"].default_value = 2.6
    wave.inputs["Distortion"].default_value = 4.2
    wave.inputs["Detail"].default_value = 4.5

    mix_fac = nodes.new("ShaderNodeMix")
    mix_fac.data_type = 'FLOAT'
    mix_fac.inputs["Factor"].default_value = 0.48

    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.20
    ramp.color_ramp.elements[0].color = (*color_dark, 1.0)
    ramp.color_ramp.elements[1].position = 0.80
    ramp.color_ramp.elements[1].color = (*color_light, 1.0)

    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = 0.004

    links.new(tex_coord.outputs["Object"], mapping.inputs["Vector"])
    links.new(mapping.outputs["Vector"], noise.inputs["Vector"])
    links.new(mapping.outputs["Vector"], wave.inputs["Vector"])
    links.new(noise.outputs["Fac"], mix_fac.inputs["A"])
    links.new(wave.outputs["Fac"], mix_fac.inputs["B"])
    links.new(mix_fac.outputs["Result"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    links.new(mix_fac.outputs["Result"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    set_input(bsdf, "Roughness", roughness)
    set_input(bsdf, "Coat Weight", coat)
    return mat


def make_plaster_mat(name, base_color, roughness=0.78, bump_strength=0.03):
    """柔和奶油灰泥墙面材质（带微颗粒手感，不塑料）"""
    mat, nodes, links, bsdf = _new_principled(name)
    tex_coord = nodes.new("ShaderNodeTexCoord")
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 35.0
    noise.inputs["Detail"].default_value = 8.0
    noise.inputs["Roughness"].default_value = 0.65

    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = 0.004

    links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    set_input(bsdf, "Base Color", (*base_color, 1.0))
    set_input(bsdf, "Roughness", roughness)
    return mat


def make_fabric_mat(name, base_color, scale=110.0, roughness=0.88, bump_strength=0.14):
    """柔软布艺/地毯织物材质（带光泽边缘 Sheen 与细腻编织凹凸）"""
    mat, nodes, links, bsdf = _new_principled(name)
    tex_coord = nodes.new("ShaderNodeTexCoord")

    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = 10.0
    noise.inputs["Roughness"].default_value = 0.75

    # 轻微颜色起伏让布艺更有绒感
    ramp = nodes.new("ShaderNodeValToRGB")
    dark = tuple(max(0.0, c * 0.84) for c in base_color)
    light = tuple(min(1.0, c * 1.06) for c in base_color)
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = (*dark, 1.0)
    ramp.color_ramp.elements[1].position = 0.78
    ramp.color_ramp.elements[1].color = (*light, 1.0)

    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = 0.004

    links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    set_input(bsdf, "Roughness", roughness)
    set_input(bsdf, "Sheen Weight", 0.45)
    set_input(bsdf, "Sheen Roughness", 0.55)
    return mat


def make_monitor_screen_mat():
    """直接生成高分辨率深色 IDE + 温馨 3D 视口 UI 像素纹理并打包进 .blend"""
    w, h = 640, 360
    img = bpy.data.images.new("Monitor_UI_Tex", width=w, height=h, alpha=False)
    # 预填深炭蓝背景 (#141923)
    buf = [0.025, 0.032, 0.052, 1.0] * (w * h)

    def fill_rect(x0, y0, x1, y1, col):
        x0, x1 = max(0, int(x0)), min(w, int(x1))
        y0, y1 = max(0, int(y0)), min(h, int(y1))
        r, g, b = col
        for yy in range(y0, y1):
            row_off = yy * w * 4
            for xx in range(x0, x1):
                i = row_off + xx * 4
                buf[i] = r
                buf[i + 1] = g
                buf[i + 2] = b

    def fill_circle(cx, cy, rad, col):
        r, g, b = col
        r2 = rad * rad
        for yy in range(max(0, int(cy - rad)), min(h, int(cy + rad + 1))):
            row_off = yy * w * 4
            dy2 = (yy - cy) * (yy - cy)
            for xx in range(max(0, int(cx - rad)), min(w, int(cx + rad + 1))):
                if (xx - cx) * (xx - cx) + dy2 <= r2:
                    i = row_off + xx * 4
                    buf[i] = r
                    buf[i + 1] = g
                    buf[i + 2] = b

    # 顶部标题栏 (y in [336, 360])
    fill_rect(0, 336, w, h, (0.045, 0.055, 0.080))
    fill_circle(18, 348, 5, (0.85, 0.25, 0.22))
    fill_circle(34, 348, 5, (0.90, 0.65, 0.18))
    fill_circle(50, 348, 5, (0.24, 0.72, 0.36))
    # 顶部标签页
    fill_rect(82, 338, 178, 356, (0.075, 0.095, 0.135))
    fill_rect(184, 338, 272, 356, (0.038, 0.048, 0.072))

    # 左侧文件树边栏 (x in [0, 118])
    fill_rect(0, 26, 118, 336, (0.018, 0.024, 0.038))
    fill_rect(118, 26, 120, 336, (0.07, 0.09, 0.12))
    for k in range(13):
        yy = 310 - k * 20
        indent = 16 if k in (0, 5, 9) else 28
        bar_len = 52 + ((k * 19) % 30)
        c = (0.88, 0.60, 0.28) if k == 2 else (0.24, 0.30, 0.42)
        fill_rect(indent, yy, min(108, indent + bar_len), yy + 6, c)

    # 中央代码编辑区 (x in [120, 412])：柔和的暖色与青色语法高亮代码行
    code_colors = [
        (0.92, 0.56, 0.28),  # 暖橙关键字
        (0.36, 0.72, 0.82),  # 青蓝函数
        (0.76, 0.82, 0.88),  # 浅白变量
        (0.54, 0.78, 0.46),  # 浅绿字符串
        (0.74, 0.48, 0.82),  # 淡紫装饰器
    ]
    for line in range(18):
        yy = 312 - line * 15
        if line in (4, 11):
            continue
        indent = 138 + ((line % 4) * 14)
        cur_x = indent
        for seg in range(3 + (line % 3)):
            seg_w = 18 + ((line * 13 + seg * 23) % 44)
            if cur_x + seg_w > 398:
                break
            c = code_colors[(line + seg * 2) % len(code_colors)]
            fill_rect(cur_x, yy, cur_x + seg_w, yy + 5, c)
            cur_x += seg_w + 8

    # 右侧温馨预览卡片（模拟 3D 渲染预览 + 色板统计，x in [424, 622]）
    fill_rect(424, 146, 622, 322, (0.055, 0.075, 0.115))
    # 预览卡里的暖阳与剪影山丘
    fill_rect(434, 156, 612, 312, (0.09, 0.13, 0.21))
    fill_circle(555, 266, 26, (0.96, 0.62, 0.26))
    fill_rect(434, 156, 612, 206, (0.14, 0.22, 0.25))
    fill_rect(434, 156, 535, 224, (0.19, 0.29, 0.30))

    # 右下方参数条卡片
    fill_rect(424, 42, 622, 134, (0.042, 0.054, 0.082))
    for s_i, (ratio, col_s) in enumerate([
        (0.78, (0.92, 0.56, 0.24)),
        (0.55, (0.34, 0.72, 0.78)),
        (0.86, (0.48, 0.76, 0.46)),
    ]):
        by = 108 - s_i * 26
        fill_rect(440, by, 606, by + 8, (0.09, 0.11, 0.16))
        fill_rect(440, by, 440 + int(166 * ratio), by + 8, col_s)

    # 底部状态栏
    fill_rect(0, 0, w, 26, (0.065, 0.11, 0.16))
    fill_rect(14, 9, 84, 17, (0.92, 0.58, 0.26))
    fill_rect(540, 9, 622, 17, (0.36, 0.72, 0.80))

    img.pixels.foreach_set(buf)
    img.pack()

    mat, nodes, links, bsdf = _new_principled("Monitor_Screen_UI")
    tex_coord = nodes.new("ShaderNodeTexCoord")
    tex_img = nodes.new("ShaderNodeTexImage")
    tex_img.image = img
    tex_img.extension = 'CLIP'

    # 屏幕盒子沿 X (宽) 和 Z (高) 展开，面向 -Y，将 Generated (X, Z) 映射到 UV (U, V)
    sep = nodes.new("ShaderNodeSeparateXYZ")
    comb = nodes.new("ShaderNodeCombineXYZ")
    links.new(tex_coord.outputs["Generated"], sep.inputs["Vector"])
    links.new(sep.outputs["X"], comb.inputs["X"])
    links.new(sep.outputs["Z"], comb.inputs["Y"])
    links.new(comb.outputs["Vector"], tex_img.inputs["Vector"])

    links.new(tex_img.outputs["Color"], bsdf.inputs["Base Color"])
    links.new(tex_img.outputs["Color"], bsdf.inputs["Emission Color"])
    set_input(bsdf, "Roughness", 0.14)
    set_input(bsdf, "Coat Weight", 0.25)
    set_input(bsdf, "Emission Strength", 1.85)
    return mat


def build_materials():
    """构建整套协调的莫兰迪暖色系材质词典"""
    mats = {}
    # 建筑材质
    mats["wall"] = make_plaster_mat("Wall_Cream", (0.86, 0.81, 0.74), roughness=0.80, bump_strength=0.025)
    mats["wall_cut"] = make_simple_mat("Wall_CutEdge", (0.20, 0.18, 0.17), roughness=0.65)
    mats["plinth"] = make_simple_mat("Diorama_Plinth", (0.16, 0.14, 0.13), roughness=0.55)
    mats["trim"] = make_simple_mat("Trim_OffWhite", (0.92, 0.89, 0.83), roughness=0.45)

    # 木材系列（浅橡木地板顺着 Y 延伸、桌面顺着 X 延伸、胡桃木大家具）
    mats["floor_a"] = make_wood_mat("Floor_Oak_A", (0.48, 0.31, 0.17), (0.31, 0.19, 0.10), scale=4.5, ring_stretch=(5.0, 0.50, 5.0), roughness=0.34)
    mats["floor_b"] = make_wood_mat("Floor_Oak_B", (0.42, 0.26, 0.14), (0.26, 0.15, 0.08), scale=5.0, ring_stretch=(5.0, 0.50, 5.0), roughness=0.38)
    mats["floor_c"] = make_wood_mat("Floor_Oak_C", (0.53, 0.35, 0.20), (0.35, 0.21, 0.11), scale=4.2, ring_stretch=(5.0, 0.50, 5.0), roughness=0.36)
    mats["walnut"] = make_wood_mat("Wood_Walnut", (0.24, 0.13, 0.075), (0.12, 0.06, 0.032), scale=5.5, ring_stretch=(4.0, 0.65, 4.0), roughness=0.32, coat=0.14)
    mats["oak_warm"] = make_wood_mat("Wood_OakWarm", (0.48, 0.30, 0.16), (0.31, 0.18, 0.09), scale=5.0, ring_stretch=(0.55, 4.2, 4.2), roughness=0.36, coat=0.10)

    # 金属与玻璃
    mats["brass"] = make_simple_mat("Metal_Brass", (0.82, 0.62, 0.28), roughness=0.26, metallic=0.92)
    mats["dark_metal"] = make_simple_mat("Metal_Dark", (0.10, 0.10, 0.11), roughness=0.35, metallic=0.85)
    mats["silver"] = make_simple_mat("Metal_Silver", (0.76, 0.77, 0.79), roughness=0.24, metallic=0.90)
    mats["glass"] = make_simple_mat("Glass_Clear", (0.94, 0.98, 1.0), roughness=0.04, transmission=0.92, ior=1.48)

    # 布艺与软装
    mats["rug_main"] = make_fabric_mat("Rug_Cream", (0.82, 0.77, 0.69), scale=120.0, roughness=0.92, bump_strength=0.18)
    mats["rug_border"] = make_fabric_mat("Rug_Camel", (0.64, 0.50, 0.38), scale=120.0, roughness=0.92, bump_strength=0.18)
    mats["sofa"] = make_fabric_mat("Sofa_Oatmeal", (0.78, 0.72, 0.64), scale=140.0, roughness=0.88, bump_strength=0.14)
    mats["pillow"] = make_fabric_mat("Pillow_Terracotta", (0.74, 0.31, 0.19), scale=130.0, roughness=0.86, bump_strength=0.12)
    mats["chair_leather"] = make_simple_mat("Chair_CaramelLeather", (0.48, 0.23, 0.11), roughness=0.40, coat=0.12)
    mats["desk_mat"] = make_fabric_mat("DeskMat_Slate", (0.16, 0.19, 0.22), scale=180.0, roughness=0.90, bump_strength=0.08)
    mats["curtain"] = make_fabric_mat("Curtain_Sheer", (0.92, 0.89, 0.84), scale=100.0, roughness=0.82, bump_strength=0.06)

    # 灯具与发光材质
    mats["lamp_shade_green"] = make_simple_mat("Lamp_VintageGreen", (0.12, 0.30, 0.22), roughness=0.28, coat=0.25)
    mats["lamp_shade_fabric"] = make_simple_mat(
        "Lamp_WarmFabricShade", (0.96, 0.88, 0.72), roughness=0.72,
        emission_color=(1.0, 0.74, 0.42), emission_strength=2.6, subsurface=0.4
    )
    mats["lamp_mushroom_glass"] = make_simple_mat(
        "Lamp_MushroomGlass", (0.98, 0.90, 0.78), roughness=0.18,
        emission_color=(1.0, 0.70, 0.36), emission_strength=3.2, coat=0.35
    )
    mats["bulb_glow"] = make_simple_mat(
        "Bulb_WarmGlow", (1.0, 0.92, 0.78), roughness=0.1,
        emission_color=(1.0, 0.76, 0.42), emission_strength=16.0
    )
    mats["led_strip"] = make_simple_mat(
        "LED_WarmStrip", (1.0, 0.82, 0.55), roughness=0.2,
        emission_color=(1.0, 0.70, 0.35), emission_strength=5.5
    )

    # 电子产品与文具
    mats["screen_ui"] = make_monitor_screen_mat()
    mats["key_light"] = make_simple_mat("Keycap_Cream", (0.88, 0.85, 0.79), roughness=0.42)
    mats["key_dark"] = make_simple_mat("Keycap_Charcoal", (0.22, 0.24, 0.27), roughness=0.42)
    mats["key_accent"] = make_simple_mat("Keycap_Orange", (0.85, 0.34, 0.16), roughness=0.38)
    mats["paper"] = make_simple_mat("Paper_WarmWhite", (0.93, 0.90, 0.83), roughness=0.78)
    mats["ceramic_cream"] = make_simple_mat("Ceramic_Cream", (0.89, 0.85, 0.78), roughness=0.22, coat=0.3)
    mats["ceramic_terracotta"] = make_simple_mat("Ceramic_Terracotta", (0.68, 0.34, 0.22), roughness=0.62)
    mats["coffee"] = make_simple_mat("Coffee_Liquid", (0.09, 0.04, 0.02), roughness=0.06, coat=0.5)

    # 植物与土壤
    mats["soil"] = make_simple_mat("Plant_Soil", (0.14, 0.09, 0.06), roughness=0.95)
    mats["stem"] = make_simple_mat("Plant_Stem", (0.22, 0.30, 0.14), roughness=0.65)
    mats["leaf_a"] = make_simple_mat("Leaf_DeepGreen", (0.12, 0.34, 0.15), roughness=0.36, subsurface=0.25, coat=0.12)
    mats["leaf_b"] = make_simple_mat("Leaf_FreshGreen", (0.18, 0.44, 0.19), roughness=0.38, subsurface=0.28, coat=0.10)

    # 书籍沉稳复古多色库（压低明度，消除发粉感）
    book_colors = [
        ("Book_Terracotta", (0.52, 0.17, 0.11)),
        ("Book_Forest", (0.09, 0.20, 0.14)),
        ("Book_Navy", (0.08, 0.14, 0.25)),
        ("Book_Mustard", (0.62, 0.41, 0.11)),
        ("Book_Cream", (0.72, 0.66, 0.56)),
        ("Book_Burgundy", (0.34, 0.08, 0.10)),
        ("Book_Sage", (0.24, 0.34, 0.25)),
        ("Book_Slate", (0.18, 0.21, 0.26)),
    ]
    mats["books"] = [make_simple_mat(n, c, roughness=0.58) for n, c in book_colors]

    # 装饰画色块材质
    mats["art_bg1"] = make_simple_mat("Art_Bg1", (0.91, 0.87, 0.80), roughness=0.75)
    mats["art_sun"] = make_simple_mat("Art_Sun", (0.84, 0.38, 0.22), roughness=0.70)
    mats["art_hill1"] = make_simple_mat("Art_Hill1", (0.20, 0.33, 0.29), roughness=0.72)
    mats["art_hill2"] = make_simple_mat("Art_Hill2", (0.72, 0.53, 0.31), roughness=0.72)
    mats["art_bg2"] = make_simple_mat("Art_Bg2", (0.16, 0.23, 0.30), roughness=0.75)
    mats["art_moon"] = make_simple_mat("Art_Moon", (0.94, 0.85, 0.65), roughness=0.65)

    return mats


# ==============================================================================
# 4. 建筑结构：剖面底座、实木条地板、L型墙体、大窗户、木格栅与飘逸窗帘
# ==============================================================================

def build_architecture(mats):
    col = get_or_create_collection("01_Architecture")

    # 房间净尺寸: X in [0, 3.4], Y in [0, 3.4], Z in [0, 2.75]
    W, D, H = 3.40, 3.40, 2.75
    wall_t = 0.18
    floor_t = 0.20

    # 4.1 剖面厚底座（深色收边底座，强化 Isometric Diorama 微缩模型质感）
    create_box_bounds(
        "Diorama_Base", -wall_t, W + 0.02, -0.02, D + wall_t, -floor_t, -0.015,
        col, mat=mats["plinth"], bevel=0.008
    )

    # 4.2 真实几何拼木地板（带错缝与微倒角，光线扫过极其真实）
    plank_w = 0.17
    plank_h = 0.015
    floor_mats = [mats["floor_a"], mats["floor_b"], mats["floor_c"]]
    num_cols = int(round(W / plank_w))
    for i in range(num_cols):
        x0 = i * plank_w + 0.0015
        x1 = min(W, (i + 1) * plank_w) - 0.0015
        # 交错接缝
        y_cursor = -((i % 3) * 0.42)
        seg_idx = 0
        while y_cursor < D:
            p_len = 1.15
            y0 = max(0.0, y_cursor) + 0.0015
            y1 = min(D, y_cursor + p_len) - 0.0015
            if y1 - y0 > 0.05:
                m = floor_mats[(i * 7 + seg_idx * 3) % len(floor_mats)]
                create_box_bounds(
                    f"FloorPlank_{i}_{seg_idx}", x0, x1, y0, y1, -plank_h, 0.0,
                    col, mat=m, bevel=0.0025, segments=1
                )
            y_cursor += p_len
            seg_idx += 1

    # 4.3 左后墙 (X in [-wall_t, 0], Y in [0, D + wall_t], Z in [0, H])
    create_box_bounds("Wall_Left", -wall_t, 0.0, 0.0, D + wall_t, 0.0, H, col, mat=mats["wall"], bevel=0.004)
    # 左墙顶部切面收边条（深色微缩模型截面感）
    create_box_bounds("Wall_Left_TopCap", -wall_t, 0.0, 0.0, D + wall_t, H, H + 0.012, col, mat=mats["wall_cut"], bevel=0.002)

    # 4.4 右后墙 (Y in [D, D + wall_t]) —— 用 4 块墙体围出大窗户开口，零布尔破面
    win_x0, win_x1 = 0.88, 2.48
    win_z0, win_z1 = 1.02, 2.38
    create_box_bounds("Wall_Back_LeftSeg", 0.0, win_x0, D, D + wall_t, 0.0, H, col, mat=mats["wall"], bevel=0.004)
    create_box_bounds("Wall_Back_RightSeg", win_x1, W, D, D + wall_t, 0.0, H, col, mat=mats["wall"], bevel=0.004)
    create_box_bounds("Wall_Back_UnderWin", win_x0, win_x1, D, D + wall_t, 0.0, win_z0, col, mat=mats["wall"], bevel=0.004)
    create_box_bounds("Wall_Back_OverWin", win_x0, win_x1, D, D + wall_t, win_z1, H, col, mat=mats["wall"], bevel=0.004)
    create_box_bounds("Wall_Back_TopCap", 0.0, W, D, D + wall_t, H, H + 0.012, col, mat=mats["wall_cut"], bevel=0.002)

    # 4.5 踢脚线 (Baseboards) 与顶部极简石膏线
    create_box_bounds("Baseboard_Left", 0.0, 0.018, 0.0, D, 0.0, 0.095, col, mat=mats["trim"], bevel=0.003)
    create_box_bounds("Baseboard_Back", 0.0, W, D - 0.018, D, 0.0, 0.095, col, mat=mats["trim"], bevel=0.003)

    # 4.6 左墙前半段温暖胡桃木竖条格栅（阅读角背景墙，内藏暖光灯带）
    slat_y_start, slat_y_end = 0.18, 1.32
    # 格栅后方深色吸音背板
    create_box_bounds("WoodSlats_Backing", 0.0, 0.012, slat_y_start, slat_y_end, 0.095, 2.48, col, mat=mats["plinth"], bevel=0.001)
    y_pos = slat_y_start + 0.02
    idx = 0
    while y_pos + 0.032 <= slat_y_end - 0.01:
        create_box_bounds(
            f"WoodSlat_{idx}", 0.012, 0.040, y_pos, y_pos + 0.030, 0.095, 2.48,
            col, mat=mats["oak_warm"], bevel=0.003, segments=1
        )
        y_pos += 0.056
        idx += 1
    # 格栅右侧隐藏垂直暖色 LED 灯带
    create_box_bounds("WoodSlats_LED", 0.006, 0.016, slat_y_end - 0.012, slat_y_end, 0.15, 2.42, col, mat=mats["led_strip"], bevel=0.0)

    # 4.7 大窗户：外框、窗台板、十字细窗棂、微反光玻璃
    frame_t = 0.045
    # 四边窗框
    create_box_bounds("Win_Frame_L", win_x0, win_x0 + frame_t, D + 0.01, D + wall_t - 0.01, win_z0, win_z1, col, mat=mats["walnut"], bevel=0.003)
    create_box_bounds("Win_Frame_R", win_x1 - frame_t, win_x1, D + 0.01, D + wall_t - 0.01, win_z0, win_z1, col, mat=mats["walnut"], bevel=0.003)
    create_box_bounds("Win_Frame_T", win_x0, win_x1, D + 0.01, D + wall_t - 0.01, win_z1 - frame_t, win_z1, col, mat=mats["walnut"], bevel=0.003)
    create_box_bounds("Win_Frame_B", win_x0, win_x1, D + 0.01, D + wall_t - 0.01, win_z0, win_z0 + frame_t, col, mat=mats["walnut"], bevel=0.003)
    # 窗台板（向室内微微探出）
    create_box_bounds("Win_Sill", win_x0 - 0.05, win_x1 + 0.05, D - 0.06, D + wall_t + 0.02, win_z0 - 0.025, win_z0 + 0.015, col, mat=mats["oak_warm"], bevel=0.005)
    # 细窗棂（竖中柱 + 上横格）
    mid_x = (win_x0 + win_x1) * 0.5
    create_box_bounds("Win_Mullion_V", mid_x - 0.018, mid_x + 0.018, D + 0.05, D + 0.12, win_z0 + frame_t, win_z1 - frame_t, col, mat=mats["walnut"], bevel=0.002)
    create_box_bounds("Win_Mullion_H", win_x0 + frame_t, win_x1 - frame_t, D + 0.06, D + 0.11, win_z0 + 0.85, win_z0 + 0.88, col, mat=mats["walnut"], bevel=0.002)
    # 窗玻璃（极薄一片）
    create_box_bounds("Win_Glass", win_x0 + frame_t, win_x1 - frame_t, D + 0.085, D + 0.092, win_z0 + frame_t, win_z1 - frame_t, col, mat=mats["glass"], bevel=0.0)

    # 4.8 黄铜窗帘杆与左右两侧柔和波浪窗帘
    rod_z = win_z1 + 0.10
    rod_y = D - 0.065
    create_tube("Curtain_Rod", (win_x0 - 0.24, rod_y, rod_z), (win_x1 + 0.24, rod_y, rod_z), 0.011, col, mat=mats["brass"])
    create_sphere("Curtain_Finial_L", 0.022, (win_x0 - 0.25, rod_y, rod_z), col, mat=mats["brass"])
    create_sphere("Curtain_Finial_R", 0.022, (win_x1 + 0.25, rod_y, rod_z), col, mat=mats["brass"])
    # 两个支架
    create_tube("Curtain_Bracket_L", (win_x0 - 0.14, D, rod_z), (win_x0 - 0.14, rod_y, rod_z), 0.008, col, mat=mats["brass"])
    create_tube("Curtain_Bracket_R", (win_x1 + 0.14, D, rod_z), (win_x1 + 0.14, rod_y, rod_z), 0.008, col, mat=mats["brass"])

    # 生成两侧波浪折痕窗帘网格
    def build_curtain_panel(name, x_start, x_end, z_top, z_bot):
        mesh = bpy.data.meshes.new(name + "_Mesh")
        bm = bmesh.new()
        nx, nz = 24, 18
        grid = []
        for iz in range(nz + 1):
            row = []
            tz = iz / nz
            z = z_top + (z_bot - z_top) * tz
            for ix in range(nx + 1):
                tx = ix / nx
                x = x_start + (x_end - x_start) * tx
                # 顶部窄折痕，底部微微舒展飘逸
                amp = 0.028 + 0.016 * tz
                y = rod_y + math.sin(tx * math.pi * 6.0) * amp
                v = bm.verts.new((x, y, z))
                row.append(v)
            grid.append(row)
        for iz in range(nz):
            for ix in range(nx):
                bm.faces.new((grid[iz][ix], grid[iz][ix + 1], grid[iz + 1][ix + 1], grid[iz + 1][ix]))
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(name, mesh)
        link_obj(obj, col)
        obj.data.materials.append(mats["curtain"])
        mod = obj.modifiers.new("Solidify", 'SOLIDIFY')
        mod.thickness = 0.008
        set_smooth(obj, True)
        return obj

    build_curtain_panel("Curtain_Left", win_x0 - 0.20, win_x0 + 0.14, rod_z - 0.01, 0.80)
    build_curtain_panel("Curtain_Right", win_x1 - 0.14, win_x1 + 0.22, rod_z - 0.01, 0.80)

    # 窗台上的两盆小多肉与一摞小书
    build_mini_succulent("Win_Succulent_1", (1.12, D + 0.03, win_z0 + 0.015), col, mats)
    build_mini_succulent("Win_Succulent_2", (2.26, D + 0.03, win_z0 + 0.015), col, mats, scale=0.82)


# ==============================================================================
# 5. 书桌、电脑外设、台灯、小音箱与桌面杂物
# ==============================================================================

def build_desk_area(mats):
    col = get_or_create_collection("02_Desk_And_Workspace")

    # 书桌位置: X in [0.84, 2.56] (宽1.72m), Y in [2.56, 3.34] (深0.78m), 桌面顶 Z = 0.75
    dx0, dx1 = 0.84, 2.56
    dy0, dy1 = 2.56, 3.34
    top_z = 0.75
    top_t = 0.042

    # 5.1 实木大桌面
    create_box_bounds("Desk_Top", dx0, dx1, dy0, dy1, top_z - top_t, top_z, col, mat=mats["oak_warm"], bevel=0.008)

    # 5.2 右侧三层抽屉柜 (X in [2.08, 2.50], Y in [2.60, 3.30], Z in [0.02, top_z - top_t])
    cx0, cx1 = 2.08, 2.50
    cy0, cy1 = 2.60, 3.30
    create_box_bounds("Desk_DrawerCabinet", cx0, cx1, cy0, cy1, 0.04, top_z - top_t, col, mat=mats["walnut"], bevel=0.006)
    # 柜底 4 个小矮脚
    for fx in (cx0 + 0.05, cx1 - 0.05):
        for fy in (cy0 + 0.05, cy1 - 0.05):
            create_cylinder(f"Cab_Foot_{fx:.2f}_{fy:.2f}", 0.018, 0.04, (fx, fy, 0.02), col, mat=mats["dark_metal"])
    # 三个抽屉面板与黄铜拉手（朝向 -Y 方向）
    drawer_z_ranges = [(0.07, 0.27), (0.285, 0.485), (0.50, 0.685)]
    for i, (z0, z1) in enumerate(drawer_z_ranges):
        create_box_bounds(
            f"Desk_DrawerFront_{i}", cx0 + 0.015, cx1 - 0.015, cy0 - 0.018, cy0 + 0.002, z0, z1,
            col, mat=mats["oak_warm"], bevel=0.004
        )
        # 细黄铜拉手条
        mz = (z0 + z1) * 0.5 + 0.02
        mx = (cx0 + cx1) * 0.5
        create_box(f"Desk_DrawerHandle_{i}", (0.11, 0.016, 0.010), (mx, cy0 - 0.028, mz), col, mat=mats["brass"], bevel=0.002)

    # 5.3 左侧北欧风斜撑 A 字实木桌腿
    lx = dx0 + 0.08
    create_tube("Desk_Leg_FL", (lx - 0.02, dy0 + 0.06, 0.0), (lx + 0.03, dy0 + 0.14, top_z - top_t), 0.024, col, mat=mats["walnut"])
    create_tube("Desk_Leg_BL", (lx - 0.02, dy1 - 0.06, 0.0), (lx + 0.03, dy1 - 0.14, top_z - top_t), 0.024, col, mat=mats["walnut"])
    # 左侧连接横档
    create_tube("Desk_Leg_BraceL", (lx, dy0 + 0.09, 0.22), (lx, dy1 - 0.09, 0.22), 0.016, col, mat=mats["walnut"])
    # 桌面下方隐藏加强横梁
    create_box_bounds("Desk_Apron", lx + 0.02, cx0, dy1 - 0.14, dy1 - 0.10, top_z - top_t - 0.07, top_z - top_t, col, mat=mats["walnut"], bevel=0.003)

    # 5.4 毛毡大桌垫
    create_box_bounds("Desk_Mat", 1.18, 2.04, 2.61, 3.04, top_z, top_z + 0.005, col, mat=mats["desk_mat"], bevel=0.002, segments=1)

    # 5.5 极简 27 寸宽屏显示器（带铝合金支架与暖光 UI 屏幕）
    mon_x, mon_y = 1.60, 3.16
    # 底座与立柱
    create_box("Monitor_Base", (0.24, 0.16, 0.010), (mon_x, mon_y, top_z + 0.005), col, mat=mats["silver"], bevel=0.003)
    create_box("Monitor_Stand", (0.048, 0.018, 0.24), (mon_x, mon_y + 0.045, top_z + 0.125), col, mat=mats["silver"], bevel=0.003, rotation=(math.radians(-8), 0, 0))
    # 显示器机身外框（宽 0.64m，高 0.37m）
    mon_cz = top_z + 0.34
    create_box("Monitor_Body", (0.64, 0.026, 0.37), (mon_x, mon_y - 0.01, mon_cz), col, mat=mats["dark_metal"], bevel=0.006)
    # 发光屏幕面板（面向 -Y）
    create_box("Monitor_Screen", (0.612, 0.004, 0.342), (mon_x, mon_y - 0.0235, mon_cz), col, mat=mats["screen_ui"], bevel=0.0)
    # 底部极细银色下巴边
    create_box("Monitor_Chin", (0.635, 0.006, 0.012), (mon_x, mon_y - 0.023, mon_cz - 0.178), col, mat=mats["silver"], bevel=0.001)
    # 显示器上方挂一盏屏幕挂灯（Monitor Light Bar，非常有现代极简书房感！）
    create_cylinder("Monitor_LightBar", 0.010, 0.36, (mon_x, mon_y - 0.032, mon_cz + 0.192), col, mat=mats["dark_metal"], rotation=(0, math.pi / 2, 0))
    create_box("Monitor_LightBar_LED", (0.32, 0.008, 0.004), (mon_x, mon_y - 0.032, mon_cz + 0.181), col, mat=mats["led_strip"], bevel=0.0)

    # 5.6 75% 机械键盘（独立键帽阵列！）
    kb_x, kb_y = 1.54, 2.80
    kb_z = top_z + 0.005
    kb_rot = (math.radians(5), 0, math.radians(1.5))
    create_box("Keyboard_Case", (0.33, 0.135, 0.018), (kb_x, kb_y, kb_z + 0.010), col, mat=mats["dark_metal"], bevel=0.004, rotation=kb_rot)
    # 生成 5 行 x 14 列独立键帽
    rows, cols = 5, 14
    for r in range(rows):
        for c in range(cols):
            # 空格行中间合并
            if r == 0 and 4 <= c <= 8:
                if c != 6:
                    continue
                kw = 0.105
            else:
                kw = 0.018
            local_x = -0.140 + c * 0.0215
            local_y = -0.048 + r * 0.023
            local_z = 0.018 + r * 0.0018
            # 配色：ESC 与 Enter 用橘色点缀，外圈功能键深灰，主字母区奶白
            if (r == 4 and c == 0) or (r == 2 and c == 13):
                km = mats["key_accent"]
            elif c == 0 or c == 13 or r == 0:
                km = mats["key_dark"]
            else:
                km = mats["key_light"]
            create_box(
                f"Key_{r}_{c}", (kw, 0.018, 0.010),
                (kb_x + local_x, kb_y + local_y, kb_z + local_z),
                col, mat=km, bevel=0.002, segments=1, rotation=kb_rot
            )

    # 5.7 无线人体工学鼠标（圆润贴手，滚轮精准内嵌在前端居中）
    create_sphere("Mouse_Body", 0.052, (1.88, 2.79, kb_z + 0.014), col, mat=mats["key_dark"], scale=(0.64, 1.18, 0.46))
    create_cylinder("Mouse_Wheel", 0.0055, 0.011, (1.88, 2.820, kb_z + 0.030), col, mat=mats["brass"], rotation=(0, math.pi / 2, 0))
    create_box("Mouse_Seam", (0.002, 0.032, 0.004), (1.88, 2.826, kb_z + 0.031), col, mat=mats["dark_metal"], bevel=0.0)

    # 5.8 一对胡桃木桌面监听小音箱
    for side, sx, yaw in (("L", 1.16, -0.22), ("R", 2.04, 0.22)):
        sy = 3.16
        sz = top_z + 0.095
        create_box(f"Speaker_Box_{side}", (0.115, 0.13, 0.19), (sx, sy, sz), col, mat=mats["walnut"], bevel=0.006, rotation=(0, 0, yaw))
        # 前面板喇叭单元（沿局域 -Y 方向偏移）
        fwd = Vector((math.sin(yaw), -math.cos(yaw), 0))
        woo_pos = Vector((sx, sy, sz - 0.032)) + fwd * 0.066
        twt_pos = Vector((sx, sy, sz + 0.048)) + fwd * 0.066
        create_cylinder(f"Speaker_Woofer_{side}", 0.038, 0.008, woo_pos, col, mat=mats["dark_metal"], rotation=(math.pi / 2, 0, yaw))
        create_cylinder(f"Speaker_WooferRing_{side}", 0.041, 0.004, woo_pos - fwd * 0.002, col, mat=mats["brass"], rotation=(math.pi / 2, 0, yaw))
        create_cylinder(f"Speaker_Tweeter_{side}", 0.018, 0.008, twt_pos, col, mat=mats["dark_metal"], rotation=(math.pi / 2, 0, yaw))

    # 5.9 经典复古绿+黄铜建筑师摇臂台灯（桌面左后角，舒展折臂 + 镂空灯罩露暖灯泡）
    lamp_base = Vector((0.95, 3.18, top_z))
    create_cylinder("DeskLamp_Base", 0.082, 0.022, lamp_base + Vector((0, 0, 0.011)), col, mat=mats["lamp_shade_green"], bevel=0.004)
    create_cylinder("DeskLamp_Stem", 0.013, 0.04, lamp_base + Vector((0, 0, 0.04)), col, mat=mats["brass"])
    p_joint1 = lamp_base + Vector((0, 0, 0.055))
    p_joint2 = lamp_base + Vector((-0.09, 0.05, 0.30))
    p_joint3 = lamp_base + Vector((0.12, -0.15, 0.45))
    create_tube("DeskLamp_Arm1", p_joint1, p_joint2, 0.0085, col, mat=mats["brass"])
    create_tube("DeskLamp_Arm2", p_joint2, p_joint3, 0.0075, col, mat=mats["brass"])
    create_sphere("DeskLamp_Joint2", 0.016, p_joint2, col, mat=mats["dark_metal"])
    create_sphere("DeskLamp_Joint3", 0.014, p_joint3, col, mat=mats["dark_metal"])
    # 复古镂空锥形灯罩（开口朝向书桌笔记本与键盘方向）
    shade_dir = (Vector((1.38, 2.82, top_z)) - p_joint3).normalized()
    shade_quat = (-shade_dir).to_track_quat('Z', 'Y')
    shade_center = p_joint3 + shade_dir * 0.062
    # 创建开口空心灯罩（不封底部，并用 Solidify 赋予真实金属壁厚）
    s_mesh = bpy.data.meshes.new("DeskLamp_Shade_Mesh")
    s_bm = bmesh.new()
    bmesh.ops.create_cone(
        s_bm, cap_ends=False, cap_tris=False, segments=36,
        radius1=0.088, radius2=0.026, depth=0.125
    )
    s_bm.to_mesh(s_mesh)
    s_bm.free()
    shade = bpy.data.objects.new("DeskLamp_Shade", s_mesh)
    shade.location = shade_center
    shade.rotation_euler = shade_quat.to_euler('XYZ')
    link_obj(shade, col)
    shade.data.materials.append(mats["lamp_shade_green"])
    s_mod = shade.modifiers.new("Solidify", 'SOLIDIFY')
    s_mod.thickness = 0.004
    set_smooth(shade, True)
    # 顶部黄铜灯帽
    create_sphere("DeskLamp_Cap", 0.027, p_joint3 + shade_dir * 0.005, col, mat=mats["brass"])
    # 灯泡自发光球（藏在灯罩开口内侧，隐约可见暖光）
    bulb_pos = p_joint3 + shade_dir * 0.072
    create_sphere("DeskLamp_Bulb", 0.026, bulb_pos, col, mat=mats["bulb_glow"])

    # 5.10 陶瓷咖啡杯 + 木杯垫 + 摊开的笔记本 + 钢笔 + 小笔筒
    # 木杯垫与咖啡杯
    cup_pos = Vector((2.20, 2.82, top_z))
    create_cylinder("Coaster", 0.052, 0.006, cup_pos + Vector((0, 0, 0.003)), col, mat=mats["walnut"], bevel=0.002)
    create_cylinder("Coffee_Mug", 0.040, 0.092, cup_pos + Vector((0, 0, 0.052)), col, mat=mats["ceramic_cream"], bevel=0.004)
    create_cylinder("Coffee_Liquid", 0.034, 0.006, cup_pos + Vector((0, 0, 0.088)), col, mat=mats["coffee"])
    # 杯把（小圆环）
    bpy.ops.mesh.primitive_torus_add(
        major_radius=0.024, minor_radius=0.006,
        location=(cup_pos.x + 0.042, cup_pos.y, cup_pos.z + 0.054),
        rotation=(math.pi / 2, 0, 0)
    )
    handle = bpy.context.active_object
    handle.name = "Coffee_MugHandle"
    link_obj(handle, col)
    handle.data.materials.append(mats["ceramic_cream"])
    set_smooth(handle, True)

    # 摊开的笔记本 + 金属笔（书桌左侧前方）
    nb_x, nb_y = 1.01, 2.78
    nb_yaw = math.radians(-14)
    create_box("Notebook_Cover", (0.21, 0.155, 0.008), (nb_x, nb_y, top_z + 0.004), col, mat=mats["books"][0], bevel=0.002, rotation=(0, 0, nb_yaw))
    create_box("Notebook_PageL", (0.096, 0.145, 0.009), (nb_x - 0.048, nb_y + 0.012, top_z + 0.011), col, mat=mats["paper"], bevel=0.002, rotation=(0, math.radians(-3), nb_yaw))
    create_box("Notebook_PageR", (0.096, 0.145, 0.009), (nb_x + 0.048, nb_y - 0.012, top_z + 0.011), col, mat=mats["paper"], bevel=0.002, rotation=(0, math.radians(3), nb_yaw))
    create_cylinder("Desk_Pen", 0.0045, 0.145, (nb_x + 0.06, nb_y - 0.04, top_z + 0.019), col, mat=mats["brass"], rotation=(math.pi / 2, 0, math.radians(32)))

    # 笔筒 + 几支斜插铅笔（书桌右后角）
    pen_cup = Vector((2.38, 3.16, top_z))
    create_cylinder("PenHolder", 0.038, 0.098, pen_cup + Vector((0, 0, 0.049)), col, mat=mats["ceramic_terracotta"], bevel=0.004)
    pencil_specs = [
        ((0.012, 0.008), (0.025, 0.020), mats["brass"]),
        ((-0.010, 0.012), (-0.022, 0.015), mats["books"][1]),
        ((0.004, -0.014), (0.012, -0.028), mats["books"][3]),
        ((-0.012, -0.006), (-0.028, -0.012), mats["key_dark"]),
    ]
    for idx_p, (off_b, off_t, pm) in enumerate(pencil_specs):
        create_tube(
            f"Pencil_{idx_p}",
            (pen_cup.x + off_b[0], pen_cup.y + off_b[1], top_z + 0.02),
            (pen_cup.x + off_t[0], pen_cup.y + off_t[1], top_z + 0.155),
            0.0042, col, mat=pm
        )

    return bulb_pos, shade_dir


# ==============================================================================
# 6. 焦糖皮质书房转椅
# ==============================================================================

def build_desk_chair(mats):
    col = get_or_create_collection("03_Desk_Chair")

    # 放在书桌正前方偏左一点，带自然转向角度，避免死板
    pivot = Vector((1.58, 2.12, 0.0))
    yaw = math.radians(16)
    rot_mat = Matrix.Rotation(yaw, 4, 'Z')

    def to_world(local_pt):
        return pivot + (rot_mat @ Vector(local_pt))

    # 五星脚 + 5 个小滑轮
    hub_z = 0.105
    create_cylinder("Chair_GasLift", 0.026, 0.31, to_world((0, 0, 0.25)), col, mat=mats["dark_metal"])
    for k in range(5):
        ang = yaw + k * (2.0 * math.pi / 5.0)
        p1 = pivot + Vector((0, 0, hub_z))
        p2 = pivot + Vector((math.cos(ang) * 0.27, math.sin(ang) * 0.27, 0.055))
        create_tube(f"Chair_StarLeg_{k}", p1, p2, 0.014, col, mat=mats["dark_metal"])
        # 小滑轮
        wheel_pos = pivot + Vector((math.cos(ang) * 0.27, math.sin(ang) * 0.27, 0.024))
        create_cylinder(f"Chair_Wheel_{k}", 0.024, 0.022, wheel_pos, col, mat=mats["dark_metal"], rotation=(math.pi / 2, 0, ang))

    # 软包坐垫（圆润厚实）
    seat_z = 0.44
    create_box("Chair_Seat", (0.48, 0.46, 0.085), to_world((0, 0, seat_z)), col, mat=mats["chair_leather"], bevel=0.032, segments=4, rotation=(0, 0, yaw))
    # 弧形贴合靠背（面向 +Y 书桌方向，所以靠背在局部 -Y）
    create_box("Chair_Back", (0.45, 0.085, 0.40), to_world((0, -0.21, seat_z + 0.24)), col, mat=mats["chair_leather"], bevel=0.032, segments=4, rotation=(math.radians(-10), 0, yaw))
    # 左右侧包裹短扶手（胡桃木+皮革顶）
    for side, sx in (("L", -0.245), ("R", 0.245)):
        create_box(f"Chair_Arm_{side}", (0.045, 0.34, 0.035), to_world((sx, -0.03, seat_z + 0.17)), col, mat=mats["walnut"], bevel=0.012, rotation=(0, 0, yaw))
        create_tube(f"Chair_ArmPostF_{side}", to_world((sx, 0.09, seat_z)), to_world((sx, 0.09, seat_z + 0.165)), 0.011, col, mat=mats["dark_metal"])
        create_tube(f"Chair_ArmPostB_{side}", to_world((sx, -0.15, seat_z)), to_world((sx, -0.15, seat_z + 0.165)), 0.011, col, mat=mats["dark_metal"])


# ==============================================================================
# 7. 大型胡桃木落地书架 + 丰富书籍 + 摆件 + 内置暖光灯带
# ==============================================================================

def build_bookshelf(mats):
    col = get_or_create_collection("04_Bookshelf")

    # 靠左后墙 X in [0.02, 0.40], Y in [1.46, 2.94], Z in [0.0, 2.16]
    x0, x1 = 0.02, 0.40
    y0, y1 = 1.46, 2.94
    h = 2.16
    bt = 0.028  # 木板厚度

    # 外框：背板、左右侧板、顶板、底板
    create_box_bounds("Shelf_Back", x0, x0 + 0.018, y0, y1, 0.04, h, col, mat=mats["walnut"], bevel=0.002)
    create_box_bounds("Shelf_SideL", x0, x1, y0, y0 + bt, 0.0, h, col, mat=mats["walnut"], bevel=0.004)
    create_box_bounds("Shelf_SideR", x0, x1, y1 - bt, y1, 0.0, h, col, mat=mats["walnut"], bevel=0.004)
    create_box_bounds("Shelf_Top", x0, x1, y0, y1, h - bt, h, col, mat=mats["walnut"], bevel=0.005)
    create_box_bounds("Shelf_Bottom", x0, x1, y0, y1, 0.04, 0.04 + bt, col, mat=mats["walnut"], bevel=0.004)
    # 踢脚底座
    create_box_bounds("Shelf_Plinth", x0 + 0.02, x1 - 0.03, y0 + 0.02, y1 - 0.02, 0.0, 0.04, col, mat=mats["plinth"], bevel=0.002)

    # 中间竖隔板（把书架分成左右两列，更有设计感）
    ymid = (y0 + y1) * 0.5
    create_box_bounds("Shelf_CenterDiv", x0 + 0.018, x1 - 0.01, ymid - 0.012, ymid + 0.012, 0.04 + bt, h - bt, col, mat=mats["walnut"], bevel=0.003)

    # 5 层水平隔板
    shelf_zs = [0.56, 0.96, 1.36, 1.76]
    for i, sz in enumerate(shelf_zs):
        create_box_bounds(f"Shelf_Board_{i}", x0 + 0.018, x1 - 0.004, y0 + bt, y1 - bt, sz - 0.022, sz, col, mat=mats["oak_warm"], bevel=0.003)
        # 在上面 3 层格子的顶板内侧埋入极细暖色 LED 灯带
        if i >= 1:
            create_box_bounds(
                f"Shelf_LED_{i}", x0 + 0.05, x0 + 0.065, y0 + bt + 0.05, y1 - bt - 0.05,
                sz - 0.026, sz - 0.022, col, mat=mats["led_strip"], bevel=0.0
            )

    # 底层双开门储物柜门板 (Z in [0.07, 0.535]) + 黄铜圆拉手
    door_gaps = [(y0 + bt + 0.006, ymid - 0.015), (ymid + 0.015, y1 - bt - 0.006)]
    for i, (dy_a, dy_b) in enumerate(door_gaps):
        create_box_bounds(f"Shelf_Door_{i}", x1 - 0.012, x1 + 0.010, dy_a, dy_b, 0.072, 0.536, col, mat=mats["oak_warm"], bevel=0.004)
        knob_y = dy_b - 0.05 if i == 0 else dy_a + 0.05
        create_sphere(f"Shelf_Knob_{i}", 0.014, (x1 + 0.022, knob_y, 0.44), col, mat=mats["brass"])

    # 自动填充书籍的辅助函数（靠书架内侧排布，面向 +X）
    def fill_books_row(prefix, z_base, y_start, y_end, count, tilt_last=False):
        cur_y = y_start
        for k in range(count):
            b_thick = random.uniform(0.024, 0.044)
            b_height = random.uniform(0.19, 0.28)
            b_depth = random.uniform(0.17, 0.23)
            if cur_y + b_thick > y_end - 0.04:
                break
            bm_mat = random.choice(mats["books"])
            tilt = math.radians(16) if (tilt_last and k == count - 1) else 0.0
            cy = cur_y + b_thick * 0.5 + (0.04 if tilt > 0 else 0.0)
            cx = x1 - 0.035 - b_depth * 0.5
            cz = z_base + b_height * 0.5
            create_box(
                f"{prefix}_Book_{k}", (b_depth, b_thick, b_height),
                (cx, cy, cz), col, mat=bm_mat, bevel=0.003, segments=1,
                rotation=(tilt, 0, 0)
            )
            cur_y += b_thick + 0.003

    # 填充各层书本与精选摆件（虚实结合，不塞死）
    # 第 1 开放层 (z = 0.56)
    fill_books_row("S1L", 0.56, y0 + 0.06, ymid - 0.14, 11, tilt_last=True)
    # 右格放两本平叠精装书 + 陶瓷花瓶
    for s_idx, (bw, bd, bh) in enumerate([(0.24, 0.28, 0.032), (0.21, 0.24, 0.028)]):
        create_box(f"S1R_FlatBook_{s_idx}", (bw, bd, bh), (0.24, ymid + 0.22, 0.56 + 0.016 + s_idx * 0.030), col, mat=mats["books"][s_idx + 2], bevel=0.003)
    create_sphere("S1R_Vase", 0.068, (0.24, y1 - 0.22, 0.56 + 0.085), col, mat=mats["ceramic_cream"], scale=(1.0, 1.0, 1.35))
    create_cylinder("S1R_VaseNeck", 0.028, 0.06, (0.24, y1 - 0.22, 0.56 + 0.19), col, mat=mats["ceramic_cream"])

    # 第 2 开放层 (z = 0.96)
    # 左格放一个小地球仪雕塑 + 几本书
    create_cylinder("Globe_Base", 0.048, 0.015, (0.24, y0 + 0.20, 0.96 + 0.008), col, mat=mats["brass"])
    create_cylinder("Globe_Stem", 0.008, 0.08, (0.24, y0 + 0.20, 0.96 + 0.05), col, mat=mats["brass"])
    create_sphere("Globe_Ball", 0.082, (0.24, y0 + 0.20, 0.96 + 0.155), col, mat=mats["books"][2])
    fill_books_row("S2L", 0.96, y0 + 0.36, ymid - 0.05, 8, tilt_last=False)
    # 右格满排彩色书
    fill_books_row("S2R", 0.96, ymid + 0.05, y1 - 0.12, 14, tilt_last=True)

    # 第 3 开放层 (z = 1.36)
    fill_books_row("S3L", 1.36, y0 + 0.06, ymid - 0.12, 13, tilt_last=True)
    # 右格放一个温暖藤编/浅色收纳盒 + 复古小相机模型
    create_box("S3R_StorageBox", (0.26, 0.26, 0.18), (0.23, y1 - 0.22, 1.36 + 0.09), col, mat=mats["rug_border"], bevel=0.012)
    # 迷你复古相机摆件
    cam_pos = Vector((0.25, ymid + 0.19, 1.36 + 0.042))
    create_box("MiniCam_Body", (0.055, 0.115, 0.075), cam_pos, col, mat=mats["dark_metal"], bevel=0.005)
    create_box("MiniCam_Top", (0.057, 0.117, 0.022), cam_pos + Vector((0, 0, 0.032)), col, mat=mats["silver"], bevel=0.003)
    create_cylinder("MiniCam_Lens", 0.026, 0.042, cam_pos + Vector((0.038, 0, -0.004)), col, mat=mats["dark_metal"], rotation=(0, math.pi / 2, 0))
    create_cylinder("MiniCam_Ring", 0.027, 0.008, cam_pos + Vector((0.052, 0, -0.004)), col, mat=mats["brass"], rotation=(0, math.pi / 2, 0))

    # 第 4 开放层 (z = 1.76)
    # 左格放垂吊小绿植 + 几本书
    build_mini_succulent("Shelf_Plant_Top", (0.24, y0 + 0.20, 1.76), col, mats, scale=1.15)
    fill_books_row("S4L", 1.76, y0 + 0.36, ymid - 0.06, 7, tilt_last=False)
    fill_books_row("S4R", 1.76, ymid + 0.06, y1 - 0.18, 11, tilt_last=True)

    # 书架顶面点缀：一盆优雅小绿植 + 一个圆润陶土摆件
    build_mini_succulent("Shelf_RoofPlant", (0.22, y1 - 0.26, h), col, mats, scale=1.25)
    create_sphere("Shelf_RoofVase", 0.085, (0.22, y0 + 0.30, h + 0.10), col, mat=mats["ceramic_terracotta"], scale=(1.0, 1.0, 1.25))


# ==============================================================================
# 8. 墙面装饰：挂画、极简挂钟、窗侧悬浮架
# ==============================================================================

def build_wall_decor(mats):
    col = get_or_create_collection("05_Wall_Decor")

    # 8.1 左墙格栅上方/旁边的两幅错落几何装裱画（面向 +X，挂在木格栅偏中上方 X = 0.045）
    # 画 1：暖阳山峦抽象画
    def build_art_frame(name, x_face, cy, cz, w, h, bg_mat, style="sun"):
        ft = 0.018  # 边框厚度
        fd = 0.024  # 边框深度
        # 四边框
        create_box(f"{name}_FrameT", (fd, w, ft), (x_face, cy, cz + h * 0.5 - ft * 0.5), col, mat=mats["walnut"], bevel=0.002)
        create_box(f"{name}_FrameB", (fd, w, ft), (x_face, cy, cz - h * 0.5 + ft * 0.5), col, mat=mats["walnut"], bevel=0.002)
        create_box(f"{name}_FrameL", (fd, ft, h), (x_face, cy - w * 0.5 + ft * 0.5, cz), col, mat=mats["walnut"], bevel=0.002)
        create_box(f"{name}_FrameR", (fd, ft, h), (x_face, cy + w * 0.5 - ft * 0.5, cz), col, mat=mats["walnut"], bevel=0.002)
        # 卡纸画芯
        create_box(f"{name}_Canvas", (0.006, w - ft * 2, h - ft * 2), (x_face - 0.004, cy, cz), col, mat=bg_mat, bevel=0.0)
        if style == "sun":
            # 抽象暖日 + 双色几何色块
            create_cylinder(f"{name}_Sun", min(w, h) * 0.18, 0.004, (x_face, cy + 0.04, cz + 0.06), col, mat=mats["art_sun"], rotation=(0, math.pi / 2, 0))
            create_box(f"{name}_Hill1", (0.005, w * 0.62, h * 0.30), (x_face + 0.001, cy - 0.05, cz - h * 0.22), col, mat=mats["art_hill1"], bevel=0.001)
            create_box(f"{name}_Hill2", (0.005, w * 0.45, h * 0.22), (x_face + 0.002, cy + 0.08, cz - h * 0.28), col, mat=mats["art_hill2"], bevel=0.001)
        else:
            # 抽象夜月 + 几何拱门
            create_cylinder(f"{name}_Moon", min(w, h) * 0.17, 0.004, (x_face, cy - 0.03, cz + 0.07), col, mat=mats["art_moon"], rotation=(0, math.pi / 2, 0))
            create_box(f"{name}_Arch", (0.005, w * 0.48, h * 0.36), (x_face + 0.001, cy + 0.02, cz - h * 0.16), col, mat=mats["art_sun"], bevel=0.001)

    build_art_frame("ArtFrame_1", 0.055, 0.52, 1.62, 0.42, 0.54, mats["art_bg1"], style="sun")
    build_art_frame("ArtFrame_2", 0.055, 1.00, 1.72, 0.34, 0.44, mats["art_bg2"], style="moon")

    # 8.2 右后墙窗户左侧：极简圆形木质挂钟 (X = 0.45, Y = 3.38, Z = 1.92)
    clk_pos = Vector((0.46, 3.385, 1.92))
    create_cylinder("WallClock_Frame", 0.165, 0.032, clk_pos, col, mat=mats["walnut"], rotation=(math.pi / 2, 0, 0), bevel=0.005)
    create_cylinder("WallClock_Face", 0.145, 0.008, clk_pos + Vector((0, -0.015, 0)), col, mat=mats["paper"], rotation=(math.pi / 2, 0, 0))
    # 12 个黄铜刻度点
    for h_i in range(12):
        a = h_i * (math.pi / 6.0)
        tx = clk_pos.x + math.sin(a) * 0.118
        tz = clk_pos.z + math.cos(a) * 0.118
        sz = 0.008 if h_i % 3 == 0 else 0.0045
        create_sphere(f"Clock_Tick_{h_i}", sz, (tx, clk_pos.y - 0.020, tz), col, mat=mats["brass"])
    # 时针（指向 10 点）与分针（指向 2 点，经典的微笑指针构图）
    create_tube("Clock_HourHand", clk_pos + Vector((0, -0.023, 0)), clk_pos + Vector((-0.068, -0.023, 0.042)), 0.005, col, mat=mats["dark_metal"])
    create_tube("Clock_MinHand", clk_pos + Vector((0, -0.025, 0)), clk_pos + Vector((0.088, -0.025, 0.055)), 0.0035, col, mat=mats["dark_metal"])
    create_sphere("Clock_CenterPin", 0.009, clk_pos + Vector((0, -0.026, 0)), col, mat=mats["brass"])

    # 8.3 右后墙窗户右侧：两层悬浮壁挂木架 (X in [2.64, 3.24], Y in [3.18, 3.40])
    for idx_f, fz in enumerate((1.58, 2.02)):
        create_box_bounds(f"FloatShelf_{idx_f}", 2.64, 3.24, 3.18, 3.40, fz, fz + 0.032, col, mat=mats["oak_warm"], bevel=0.004)
    # 上层放一盆小绿植 + 小摆件；下层放两本竖放小书 + 小陶瓷碗
    build_mini_succulent("FloatShelf_Plant", (2.82, 3.29, 2.052), col, mats, scale=0.95)
    create_sphere("FloatShelf_Orb", 0.055, (3.08, 3.29, 2.052 + 0.055), col, mat=mats["ceramic_cream"])
    for b_i in range(4):
        create_box(f"FloatShelf_Book_{b_i}", (0.032, 0.15, 0.19 + (b_i % 2) * 0.03), (2.74 + b_i * 0.036, 3.28, 1.612 + 0.10), col, mat=mats["books"][b_i + 1], bevel=0.003)
    create_cylinder("FloatShelf_Bowl", 0.062, 0.055, (3.06, 3.28, 1.612 + 0.028), col, mat=mats["ceramic_terracotta"], radius2=0.075, bevel=0.004)


# ==============================================================================
# 9. 舒适阅读角：单人软包沙发 + 抱枕 + 小圆边几 + 蘑菇灯 + 落地灯 + 温暖地毯
# ==============================================================================

def build_reading_nook_and_rug(mats):
    col = get_or_create_collection("06_Reading_Nook_And_Rug")

    # 9.1 温暖双层包边编织大地毯（铺在房间中央偏前景）
    create_box_bounds("Rug_Border", 0.72, 2.74, 0.48, 2.38, 0.0, 0.011, col, mat=mats["rug_border"], bevel=0.008, segments=3)
    create_box_bounds("Rug_Inner", 0.80, 2.66, 0.56, 2.30, 0.002, 0.014, col, mat=mats["rug_main"], bevel=0.006, segments=2)

    # 9.2 蓬松舒适单人沙发（左前侧，斜朝向房间中心）
    s_pos = Vector((0.76, 0.72, 0.0))
    s_yaw = math.radians(-42)
    s_rot = Matrix.Rotation(s_yaw, 4, 'Z')

    def sw(pt):
        return s_pos + (s_rot @ Vector(pt))

    # 4 条实木斜锥短脚
    for fx in (-0.30, 0.30):
        for fy in (-0.28, 0.28):
            create_tube(
                f"Sofa_Leg_{fx:.2f}_{fy:.2f}",
                sw((fx * 1.08, fy * 1.08, 0.0)),
                sw((fx, fy, 0.16)),
                0.020, col, mat=mats["walnut"]
            )
    # 沙发底座框
    create_box("Sofa_BaseFrame", (0.76, 0.72, 0.11), sw((0, 0, 0.20)), col, mat=mats["sofa"], bevel=0.032, segments=4, rotation=(0, 0, s_yaw))
    # 蓬松主坐垫
    create_box("Sofa_Cushion", (0.60, 0.62, 0.15), sw((0, 0.03, 0.32)), col, mat=mats["sofa"], bevel=0.055, segments=5, rotation=(0, 0, s_yaw))
    # 宽厚靠背（位于局部 -Y）
    create_box("Sofa_Backrest", (0.72, 0.19, 0.48), sw((0, -0.27, 0.52)), col, mat=mats["sofa"], bevel=0.065, segments=5, rotation=(math.radians(-10), 0, s_yaw))
    # 左右圆润软包扶手
    for side, sx in (("L", -0.34), ("R", 0.34)):
        create_box(f"Sofa_Arm_{side}", (0.14, 0.68, 0.30), sw((sx, -0.02, 0.40)), col, mat=mats["sofa"], bevel=0.052, segments=4, rotation=(0, 0, s_yaw))
    # 陶土橘色蓬松抱枕（斜靠在沙发靠背角落，色彩点睛！）
    create_box(
        "Sofa_Pillow", (0.32, 0.12, 0.30), sw((-0.11, -0.10, 0.49)),
        col, mat=mats["pillow"], bevel=0.048, segments=4,
        rotation=(math.radians(-18), math.radians(10), s_yaw + math.radians(18))
    )

    # 9.3 三脚小圆边几 + 复古蘑菇玻璃夜灯（沙发右侧偏后，不挡视线）
    tb_pos = Vector((0.36, 1.24, 0.0))
    tb_h = 0.48
    create_cylinder("SideTable_Top", 0.21, 0.024, tb_pos + Vector((0, 0, tb_h - 0.012)), col, mat=mats["oak_warm"], bevel=0.006)
    for k in range(3):
        a = k * (2.0 * math.pi / 3.0) + 0.4
        create_tube(
            f"SideTable_Leg_{k}",
            tb_pos + Vector((math.cos(a) * 0.15, math.sin(a) * 0.15, 0.0)),
            tb_pos + Vector((math.cos(a) * 0.09, math.sin(a) * 0.09, tb_h - 0.02)),
            0.014, col, mat=mats["walnut"]
        )
    # 边几上的合上精装书
    create_box("SideTable_Book", (0.16, 0.21, 0.026), tb_pos + Vector((0.06, -0.05, tb_h + 0.013)), col, mat=mats["books"][1], bevel=0.003, rotation=(0, 0, 0.35))
    # 治愈系乳白蘑菇玻璃小夜灯
    mush_base = tb_pos + Vector((-0.05, 0.05, tb_h))
    create_cylinder("MushroomLamp_Stem", 0.042, 0.11, mush_base + Vector((0, 0, 0.055)), col, mat=mats["lamp_mushroom_glass"], radius2=0.030)
    create_sphere("MushroomLamp_Cap", 0.092, mush_base + Vector((0, 0, 0.132)), col, mat=mats["lamp_mushroom_glass"], scale=(1.0, 1.0, 0.62))
    mushroom_light_pos = mush_base + Vector((0, 0, 0.11))

    # 9.4 优雅黄铜落地灯（左前角沙发后方 X = 0.24, Y = 0.24）
    fl_pos = Vector((0.24, 0.24, 0.0))
    create_cylinder("FloorLamp_Base", 0.135, 0.022, fl_pos + Vector((0, 0, 0.011)), col, mat=mats["brass"], bevel=0.005)
    create_cylinder("FloorLamp_Pole", 0.012, 1.46, fl_pos + Vector((0, 0, 0.74)), col, mat=mats["brass"])
    # 暖米色布艺圆柱灯罩（微微透光）
    shade_z = 1.48
    create_cylinder("FloorLamp_Shade", 0.165, 0.28, fl_pos + Vector((0, 0, shade_z)), col, mat=mats["lamp_shade_fabric"], radius2=0.135)
    floor_lamp_light_pos = fl_pos + Vector((0, 0, shade_z - 0.02))

    # 9.5 沙发前方的圆形小矮脚凳（Ottoman，低矮不遮挡视线，增加生活感）
    create_cylinder("Ottoman_Body", 0.21, 0.22, (1.42, 0.92, 0.17), col, mat=mats["rug_border"], bevel=0.045)
    for k in range(4):
        a = k * (math.pi / 2.0) + 0.4
        create_cylinder(f"Ottoman_Foot_{k}", 0.016, 0.07, (1.42 + math.cos(a) * 0.13, 0.92 + math.sin(a) * 0.13, 0.035), col, mat=mats["walnut"])

    return mushroom_light_pos, floor_lamp_light_pos


# ==============================================================================
# 10. 室内绿植与右后角大型琴叶榕/观叶盆栽 + 矮黑胶唱机边柜
# ==============================================================================

def build_mini_succulent(name, base_pos, col, mats, scale=1.0):
    """制作一盆精致小多肉/桌面小绿植"""
    bx, by, bz = base_pos
    pot_h = 0.085 * scale
    pot_r = 0.052 * scale
    create_cylinder(f"{name}_Pot", pot_r * 0.80, pot_h, (bx, by, bz + pot_h * 0.5), col, mat=mats["ceramic_cream"], radius2=pot_r, bevel=0.003)
    create_cylinder(f"{name}_Soil", pot_r * 0.88, 0.012 * scale, (bx, by, bz + pot_h - 0.008 * scale), col, mat=mats["soil"])
    # 两圈错落肥厚叶片
    for ring, (n_leaves, tilt, r_off, z_off, l_sz) in enumerate([
        (7, 0.65, 0.022 * scale, 0.018 * scale, 0.036 * scale),
        (5, 0.30, 0.010 * scale, 0.032 * scale, 0.028 * scale),
    ]):
        for k in range(n_leaves):
            ang = k * (2.0 * math.pi / n_leaves) + ring * 0.5
            lx = bx + math.cos(ang) * r_off
            ly = by + math.sin(ang) * r_off
            lz = bz + pot_h + z_off
            leaf = create_sphere(
                f"{name}_Leaf_{ring}_{k}", l_sz, (lx, ly, lz), col,
                mat=mats["leaf_b"] if ring == 1 else mats["leaf_a"],
                scale=(0.55, 1.0, 0.35), segments=14, rings=10
            )
            leaf.rotation_euler = Euler((tilt, 0, ang - math.pi / 2), 'XYZ')


def build_large_potted_plant(mats):
    """右后角大型观叶盆栽（琴叶榕风格：陶土花盆 + 多枝分叉 + 弧面翠绿大叶）"""
    col = get_or_create_collection("07_Plants_And_Vinyl")

    px, py = 2.96, 2.94
    # 温暖陶土花盆（带凸缘口）
    create_cylinder("BigPlant_Pot", 0.16, 0.34, (px, py, 0.17), col, mat=mats["ceramic_terracotta"], radius2=0.21, bevel=0.008)
    create_cylinder("BigPlant_Rim", 0.225, 0.038, (px, py, 0.34), col, mat=mats["ceramic_terracotta"], bevel=0.008)
    create_cylinder("BigPlant_Soil", 0.195, 0.02, (px, py, 0.31), col, mat=mats["soil"])

    # 3 根自然弯曲的主枝干 + 18 片错落舒展的大叶片
    stems = [
        ((0.0, 0.0, 0.31), (0.04, -0.05, 0.72), (0.08, -0.09, 1.12)),
        ((-0.03, 0.02, 0.31), (-0.11, 0.06, 0.68), (-0.17, 0.10, 0.98)),
        ((0.03, 0.03, 0.31), (0.12, 0.07, 0.62), (0.18, 0.09, 0.88)),
    ]
    for s_i, (p0, p1, p2) in enumerate(stems):
        w0 = Vector((px + p0[0], py + p0[1], p0[2]))
        w1 = Vector((px + p1[0], py + p1[1], p1[2]))
        w2 = Vector((px + p2[0], py + p2[1], p2[2]))
        create_tube(f"BigPlant_Stem_{s_i}_A", w0, w1, 0.015, col, mat=mats["stem"])
        create_tube(f"BigPlant_Stem_{s_i}_B", w1, w2, 0.011, col, mat=mats["stem"])

        # 沿每根枝干中上部生长 6 片大叶
        for l_i in range(6):
            t = 0.25 + (l_i / 5.0) * 0.75
            anchor = w1.lerp(w2, t)
            ang = s_i * 2.1 + l_i * 1.45
            out_dir = Vector((math.cos(ang), math.sin(ang), 0.18)).normalized()
            leaf_center = anchor + out_dir * 0.13
            create_tube(f"BigPlant_Petiole_{s_i}_{l_i}", anchor, anchor + out_dir * 0.07, 0.0045, col, mat=mats["stem"])

            l_scale = random.uniform(0.11, 0.155)
            leaf = create_sphere(
                f"BigPlant_Leaf_{s_i}_{l_i}", l_scale, leaf_center, col,
                mat=mats["leaf_a"] if (l_i % 2 == 0) else mats["leaf_b"],
                scale=(0.68, 1.25, 0.09), segments=16, rings=10
            )
            # 让叶片略微下垂舒展
            leaf.rotation_euler = Euler((math.radians(22 + (l_i % 3) * 8), math.radians(-8), ang - math.pi / 2), 'XYZ')

    # 前景右侧低矮精致的胡桃木黑胶唱片边柜（矮小通透，面向 -X，不挡主视野！）
    vx0, vx1 = 2.74, 3.24
    vy0, vy1 = 1.15, 2.12
    vh = 0.56
    create_box_bounds("Vinyl_Top", vx0, vx1, vy0, vy1, vh - 0.026, vh, col, mat=mats["oak_warm"], bevel=0.005)
    create_box_bounds("Vinyl_Bottom", vx0, vx1, vy0, vy1, 0.14, 0.166, col, mat=mats["oak_warm"], bevel=0.004)
    create_box_bounds("Vinyl_SideA", vx0, vx1, vy0, vy0 + 0.026, 0.14, vh, col, mat=mats["walnut"], bevel=0.004)
    create_box_bounds("Vinyl_SideB", vx0, vx1, vy1 - 0.026, vy1, 0.14, vh, col, mat=mats["walnut"], bevel=0.004)
    create_box_bounds("Vinyl_MidDiv", vx0, vx1, 1.62, 1.645, 0.166, vh - 0.026, col, mat=mats["walnut"], bevel=0.003)
    # 4 条实木腿
    for fx in (vx0 + 0.05, vx1 - 0.05):
        for fy in (vy0 + 0.05, vy1 - 0.05):
            create_cylinder(f"Vinyl_Leg_{fx:.2f}_{fy:.2f}", 0.016, 0.14, (fx, fy, 0.07), col, mat=mats["walnut"])

    # 格子里竖插一排黑胶唱片封套
    for r_i in range(11):
        ry = vy0 + 0.06 + r_i * 0.032
        create_box(f"Vinyl_Sleeve_{r_i}", (0.32, 0.012, 0.32), (2.99, ry, 0.166 + 0.16), col, mat=mats["books"][r_i % len(mats["books"])], bevel=0.001, segments=1)
    # 另一格放两叠杂志 + 藤编小篮
    create_box("Vinyl_Basket", (0.34, 0.34, 0.24), (2.99, 1.88, 0.166 + 0.12), col, mat=mats["rug_border"], bevel=0.015)

    # 柜顶放一台极简复古黑胶唱机（带黑胶唱片与金属唱臂）
    tt_x, tt_y = 2.98, 1.64
    create_box("Turntable_Base", (0.36, 0.44, 0.048), (tt_x, tt_y, vh + 0.024), col, mat=mats["walnut"], bevel=0.006)
    create_cylinder("Turntable_Platter", 0.155, 0.012, (tt_x, tt_y - 0.03, vh + 0.054), col, mat=mats["dark_metal"])
    create_cylinder("Turntable_Label", 0.048, 0.013, (tt_x, tt_y - 0.03, vh + 0.0545), col, mat=mats["key_accent"])
    create_cylinder("Turntable_Spindle", 0.004, 0.022, (tt_x, tt_y - 0.03, vh + 0.062), col, mat=mats["silver"])
    # 金属唱臂
    create_cylinder("Turntable_ArmBase", 0.024, 0.026, (tt_x + 0.11, tt_y + 0.14, vh + 0.058), col, mat=mats["brass"])
    create_tube("Turntable_Tonearm", (tt_x + 0.11, tt_y + 0.14, vh + 0.070), (tt_x + 0.04, tt_y - 0.04, vh + 0.068), 0.004, col, mat=mats["brass"])


# ==============================================================================
# 11. 冷暖层次布光 + 正交 Isometric 主摄像机 & 书桌特写摄像机
# ==============================================================================

def add_light(name, light_type, location, energy, color, col, rotation=(0, 0, 0),
              size=0.5, size_y=None, spot_size=1.0, spot_blend=0.5, radius=0.05):
    """快捷创建灯光并放入集合"""
    ldata = bpy.data.lights.new(name=name + "_Data", type=light_type)
    ldata.energy = energy
    ldata.color = color
    if light_type == 'AREA':
        ldata.shape = 'RECTANGLE' if size_y is not None else 'SQUARE'
        ldata.size = size
        if size_y is not None:
            ldata.size_y = size_y
    elif light_type == 'POINT':
        ldata.shadow_soft_size = radius
    elif light_type == 'SPOT':
        ldata.shadow_soft_size = radius
        ldata.spot_size = spot_size
        ldata.spot_blend = spot_blend

    lobj = bpy.data.objects.new(name, ldata)
    lobj.location = Vector(location)
    lobj.rotation_euler = Euler(rotation, 'XYZ')
    link_obj(lobj, col)
    return lobj


def aim_object_at(obj, target_pt):
    """让灯光或摄像机的 -Z 轴精确瞄准指定三维点"""
    direction = Vector(target_pt) - obj.location
    rot_quat = direction.to_track_quat('-Z', 'Y')
    obj.rotation_euler = rot_quat.to_euler()


def build_lighting_and_cameras(desk_bulb_pos, desk_shade_dir, mushroom_pos, floor_lamp_pos):
    col = get_or_create_collection("08_Lighting_And_Cameras")

    # 11.1 深暮夜蓝世界背景（兼容 Blender 3.6/4.x/5.x）
    world = bpy.data.worlds.new("CozyStudio_World")
    bpy.context.scene.world = world
    if bpy.app.version < (5, 0, 0):
        world.use_nodes = True
    w_nodes = world.node_tree.nodes
    bg = next((n for n in w_nodes if n.type == 'BACKGROUND'), None)
    if bg:
        bg.inputs["Color"].default_value = (0.028, 0.036, 0.058, 1.0)
        bg.inputs["Strength"].default_value = 0.22

    # 11.2 窗外冷蓝月光（小尺寸定向面光，斜穿透窗户在桌面和地板投出迷人的窗棂冷色光影！）
    win_light = add_light(
        "Light_WindowMoonlight", 'AREA',
        location=(2.05, 4.95, 2.85),
        energy=360.0,
        color=(0.45, 0.68, 1.0),
        col=col, size=0.55, size_y=0.55
    )
    aim_object_at(win_light, (1.42, 1.75, 0.35))

    # 11.3 书桌建筑师台灯主暖光（浓郁暖金聚光洒满桌面、笔记本与桌垫左侧）
    desk_spot = add_light(
        "Light_DeskLampSpot", 'SPOT',
        location=desk_bulb_pos + desk_shade_dir * 0.03,
        energy=135.0,
        color=(1.0, 0.68, 0.32),
        col=col, radius=0.035,
        spot_size=math.radians(88), spot_blend=0.50
    )
    aim_object_at(desk_spot, (1.42, 2.80, 0.75))

    # 11.4 显示器屏幕挂灯向下补光（温柔暖白光照亮机械键盘键帽与鼠标细节）
    bar_light = add_light(
        "Light_MonitorBar", 'AREA',
        location=(1.60, 3.12, 1.24),
        energy=22.0,
        color=(1.0, 0.84, 0.62),
        col=col, size=0.34, size_y=0.04
    )
    aim_object_at(bar_light, (1.60, 2.82, 0.75))

    # 11.5 阅读角落地灯暖光（饱满温暖琥珀光，点亮沙发、抱枕、木格栅和画框）
    add_light(
        "Light_FloorLamp", 'POINT',
        location=floor_lamp_pos,
        energy=98.0,
        color=(1.0, 0.66, 0.30),
        col=col, radius=0.14
    )

    # 11.6 小圆几蘑菇夜灯微光（温柔点亮沙发边角与边几）
    add_light(
        "Light_MushroomLamp", 'POINT',
        location=mushroom_pos + Vector((0, 0, 0.02)),
        energy=28.0,
        color=(1.0, 0.64, 0.28),
        col=col, radius=0.06
    )

    # 11.7 书架柔和暖色层板补光（让复古书脊与小相机摆件层次分明）
    shelf_fill = add_light(
        "Light_ShelfWarmGlow", 'AREA',
        location=(0.66, 2.20, 1.45),
        energy=26.0,
        color=(1.0, 0.72, 0.38),
        col=col, size=1.25, size_y=1.15
    )
    aim_object_at(shelf_fill, (0.12, 2.20, 1.25))

    # 11.8 整体极轻柔棚拍轮廓补光（压低强度保留冷暖对比，同时保证暗部通透不死黑）
    key_fill = add_light(
        "Light_SoftStudioFill", 'AREA',
        location=(5.6, -2.8, 5.4),
        energy=95.0,
        color=(0.76, 0.82, 0.94),
        col=col, size=4.6, size_y=4.6
    )
    aim_object_at(key_fill, (1.65, 1.75, 1.0))

    # 11.9 主摄像机：经典正交 Isometric 等距视角
    cam_data = bpy.data.cameras.new("Cam_Isometric_Main_Data")
    cam_data.type = 'ORTHO'
    cam_data.ortho_scale = 5.45
    cam_data.clip_start = 0.1
    cam_data.clip_end = 100.0
    cam_main = bpy.data.objects.new("Cam_Isometric_Main", cam_data)
    target = Vector((1.66, 1.78, 1.12))
    cam_main.location = target + Vector((7.5, -7.5, 6.12))
    aim_object_at(cam_main, target)
    link_obj(cam_main, col)

    # 11.10 特写摄像机：1:1 构图完整框住书桌、台灯、机械键盘、鼠标、屏幕与咖啡杯
    cam2_data = bpy.data.cameras.new("Cam_Desk_Closeup_Data")
    cam2_data.type = 'PERSP'
    cam2_data.lens = 35.0
    cam2_data.dof.use_dof = True
    cam2_data.dof.focus_distance = 1.66
    cam2_data.dof.aperture_fstop = 4.5
    cam_close = bpy.data.objects.new("Cam_Desk_Closeup", cam2_data)
    cam_close.location = Vector((2.68, 1.56, 1.48))
    aim_object_at(cam_close, Vector((1.62, 2.94, 0.94)))
    link_obj(cam_close, col)

    bpy.context.scene.camera = cam_main
    return cam_main, cam_close


# ==============================================================================
# 12. 渲染引擎配置（Cycles OPTIX GPU + AgX 电影级色调映射）
# ==============================================================================

def configure_render():
    """跨平台自动选择 Cycles 加速后端 (OPTIX/CUDA/METAL/HIP/ONEAPI/CPU) 与色彩管理 (AgX/Filmic)"""
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'

    selected_backend = 'CPU'
    try:
        prefs = bpy.context.preferences.addons['cycles'].preferences
        for backend in ('OPTIX', 'CUDA', 'METAL', 'HIP', 'ONEAPI'):
            try:
                prefs.compute_device_type = backend
                prefs.get_devices()
                gpu_devs = [d for d in prefs.devices if d.type == backend]
                if gpu_devs:
                    for d in prefs.devices:
                        d.use = (d.type == backend)
                    selected_backend = backend
                    break
            except Exception:
                continue
        scene.cycles.device = 'GPU' if selected_backend != 'CPU' else 'CPU'
        print(f"CYCLES_DEVICE: {scene.cycles.device} ({selected_backend})")
    except Exception as e:
        print("GPU setup fallback to CPU:", e)
        scene.cycles.device = 'CPU'

    # 高质量去噪与采样设置（CPU 模式自动适度降低采样兼顾速度）
    scene.cycles.samples = 160 if selected_backend != 'CPU' else 64
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.015
    scene.cycles.use_denoising = True
    if selected_backend == 'OPTIX':
        try:
            scene.cycles.denoiser = 'OPTIX'
        except Exception:
            pass
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 6

    # 色彩管理：Blender 4.0+/5.x 优先 AgX，Blender 3.6 自动平滑回落 Filmic
    for vt, look in (("AgX", "AgX - Medium High Contrast"), ("Filmic", "Medium High Contrast")):
        try:
            scene.view_settings.view_transform = vt
            scene.view_settings.look = look
            break
        except Exception:
            continue
    scene.view_settings.exposure = 0.25

    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'


# ==============================================================================
# 13. 主执行流程
# ==============================================================================

def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    clear_scene()
    mats = build_materials()

    # 构建所有模块
    build_architecture(mats)
    desk_bulb_pos, desk_shade_dir = build_desk_area(mats)
    build_desk_chair(mats)
    build_bookshelf(mats)
    build_wall_decor(mats)
    mushroom_pos, floor_lamp_pos = build_reading_nook_and_rug(mats)
    build_large_potted_plant(mats)
    cam_main, cam_close = build_lighting_and_cameras(desk_bulb_pos, desk_shade_dir, mushroom_pos, floor_lamp_pos)
    configure_render()

    # 保存完整 .blend 工程文件
    bpy.ops.wm.save_as_mainfile(filepath=BLEND_PATH)
    print("SAVED_BLEND:", BLEND_PATH)

    # 渲染 1: 主视角 Isometric 正方构图 (1440 x 1440)
    scene = bpy.context.scene
    scene.camera = cam_main
    scene.render.resolution_x = 1440
    scene.render.resolution_y = 1440
    scene.render.resolution_percentage = 100
    scene.render.filepath = RENDER_MAIN_PATH
    bpy.ops.render.render(write_still=True)
    print("RENDERED_MAIN:", RENDER_MAIN_PATH)

    # 渲染 2: 书桌近景特写（1:1 统一比例 1440 x 1440，方便与主图并排展示）
    scene.camera = cam_close
    scene.render.resolution_x = 1440
    scene.render.resolution_y = 1440
    scene.cycles.samples = 144
    scene.render.filepath = RENDER_CLOSEUP_PATH
    bpy.ops.render.render(write_still=True)
    print("RENDERED_CLOSEUP:", RENDER_CLOSEUP_PATH)


if __name__ == "__main__":
    main()
