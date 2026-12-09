"""
Blender -> Unity 自动化导出与游戏资产质检脚本（全版本通用版）
兼容范围: Blender 3.6 LTS / 4.x / 5.x (中英文界面均适用)  x  Unity 2021 / 2022 / Unity 6+

核心功能:
1. 支持 --format {fbx, glb, both} 与 --mode {single, collections} 灵活导出。
2. 自动修正 Blender (Z-Up) -> Unity (Y-Up) 坐标系与缩放（烘焙空间变换，导入 Unity 旋转归零）。
3. 自动按节点类型 (BSDF_PRINCIPLED) 兼容中英文 Blender 界面，并将程序化节点代表色写回 Base Color，
   防止未烘焙程序化材质导入 Unity 后变白模；同时解包所有有效图像纹理至 Textures/。
4. 动态探测导出器支持的参数（避免 Blender 3.6/4.x/5.x 细微 API 差异导致报错）。
5. 输出结构化 asset_report.json 质检报告，支持自动探测 GPU 后端渲染快速预览图。
"""

import argparse
import json
import os
import sys
import bpy
from mathutils import Vector


def parse_args():
    """解析 '--' 之后的自定义命令行参数"""
    argv = sys.argv
    if "--" in argv:
        argv = argv[argv.index("--") + 1:]
    else:
        argv = []

    parser = argparse.ArgumentParser(description="Export Blender scene to Unity-ready FBX/GLB")
    parser.add_argument("--input", required=True, help="输入的 .blend 文件路径")
    parser.add_argument("--output-dir", required=True, help="导出目录（可直接指向 Unity Assets/Art/Models/...）")
    parser.add_argument("--mode", choices=["single", "collections"], default="collections",
                        help="single: 整场景导出为 1 个资产; collections: 按一级 Collection 拆分为多个模块")
    parser.add_argument("--format", choices=["fbx", "glb", "both"], default="fbx",
                        help="导出格式: fbx (默认), glb (适合 glTFast/Web), both (双格式)")
    parser.add_argument("--name", default="", help="single 模式下的导出文件名（不含扩展名）")
    parser.add_argument("--export-glb", action="store_true", help="向下兼容开关：同时导出 .glb")
    parser.add_argument("--preview", action="store_true", help="渲染一张 960x960 快速预览图 preview.png")
    parser.add_argument("--skip-collections", default="08_Lighting_And_Cameras,Lighting,Cameras",
                        help="逗号分隔的跳过集合名称")
    parser.add_argument("--tri-budget", type=int, default=25000,
                        help="单个导出模块三角面预警阈值（超过将在报告中给出 warning）")
    return parser.parse_args(argv)


def sanitize_filename(name):
    """将集合或对象名转为跨平台安全文件名"""
    safe = "".join(c if (c.isalnum() or c in "-_") else "_" for c in name.strip())
    return safe.strip("_") or "Asset"


def get_material_node_tree(mat):
    """兼容 Blender 3.6 / 4.x / 5.x 安全获取材质节点树，避免 5.x DeprecationWarning"""
    if bpy.app.version < (5, 0, 0):
        if not getattr(mat, "use_nodes", False):
            return None
    return getattr(mat, "node_tree", None)


def find_principled_bsdf(node_tree):
    """按节点类型而非名称查找 Principled BSDF，完整兼容中文/英文等任意语言界面"""
    if node_tree is None:
        return None
    for node in node_tree.nodes:
        if node.type == 'BSDF_PRINCIPLED':
            return node
    return None


def extract_packed_textures(tex_dir):
    """提取所有有效图像到 Textures/ 目录（不修改原始 .blend），返回提取列表"""
    os.makedirs(tex_dir, exist_ok=True)
    saved = []
    for img in bpy.data.images:
        if img.source != 'FILE' and img.packed_file is None and not img.has_data:
            continue
        if img.name in ("Render Result", "Viewer Node"):
            continue
        if img.size[0] == 0 or img.size[1] == 0:
            continue
        base_name = sanitize_filename(os.path.splitext(img.name)[0]) + ".png"
        out_path = os.path.join(tex_dir, base_name)
        try:
            img.filepath_raw = out_path
            img.file_format = 'PNG'
            img.save()
            saved.append(base_name)
        except Exception as e:
            print(f"[WARN] Failed to save texture {img.name}: {e}")
    return saved


def _sample_color_ramp_average(ramp_node):
    """提取 ColorRamp 节点的平均代表色，用于程序化材质在 Unity 中的基础色保真"""
    elems = ramp_node.color_ramp.elements
    if not elems:
        return None
    r = sum(e.color[0] for e in elems) / len(elems)
    g = sum(e.color[1] for e in elems) / len(elems)
    b = sum(e.color[2] for e in elems) / len(elems)
    return (r, g, b, 1.0)


def prepare_materials_for_unity():
    """
    让 Blender 程序化材质导出 FBX/GLB 时在 Unity 中也能保留协调配色：
    - 若 Base Color 连的是 TEX_IMAGE（真实贴图），保持连接以便随资产带出；
    - 若 Base Color 连的是程序化节点（如 VALTORGB / ColorRamp），把代表色写回 Base Color 并断开程序化连线。
    （此操作只在当前内存中执行，不会覆写用户的源 .blend 文件）
    """
    converted = []
    for mat in bpy.data.materials:
        nt = get_material_node_tree(mat)
        bsdf = find_principled_bsdf(nt)
        if bsdf is None:
            continue

        base_inp = bsdf.inputs.get("Base Color") or (bsdf.inputs[0] if len(bsdf.inputs) > 0 else None)
        if base_inp is None or not base_inp.is_linked:
            continue

        link = base_inp.links[0]
        from_node = link.from_node
        if from_node.type == 'TEX_IMAGE':
            continue

        rep_color = None
        if from_node.type == 'VALTORGB':
            rep_color = _sample_color_ramp_average(from_node)
        if rep_color is not None:
            nt.links.remove(link)
            base_inp.default_value = rep_color
            converted.append(mat.name)

        norm_inp = bsdf.inputs.get("Normal")
        if norm_inp is not None and norm_inp.is_linked:
            n_link = norm_inp.links[0]
            if n_link.from_node.type == 'BUMP':
                nt.links.remove(n_link)

    return converted


def measure_objects(objs):
    """统计一组网格对象应用修改器后的三角面数、包围盒尺寸及潜在问题"""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    total_tris = 0
    neg_scale_objs = []
    no_uv_objs = []
    materials = set()

    min_co = Vector((float("inf"), float("inf"), float("inf")))
    max_co = Vector((float("-inf"), float("-inf"), float("-inf")))

    for obj in objs:
        if obj.type != 'MESH':
            continue
        if obj.scale.x < 0 or obj.scale.y < 0 or obj.scale.z < 0:
            neg_scale_objs.append(obj.name)

        eval_obj = obj.evaluated_get(depsgraph)
        mesh = eval_obj.to_mesh()
        if mesh is not None:
            mesh.calc_loop_triangles()
            total_tris += len(mesh.loop_triangles)
            if not mesh.uv_layers:
                no_uv_objs.append(obj.name)
            for mat in mesh.materials:
                if mat is not None:
                    materials.add(mat.name)
            for corner in eval_obj.bound_box:
                wc = eval_obj.matrix_world @ Vector(corner)
                min_co.x = min(min_co.x, wc.x)
                min_co.y = min(min_co.y, wc.y)
                min_co.z = min(min_co.z, wc.z)
                max_co.x = max(max_co.x, wc.x)
                max_co.y = max(max_co.y, wc.y)
                max_co.z = max(max_co.z, wc.z)
            eval_obj.to_mesh_clear()

    if total_tris == 0:
        size = [0.0, 0.0, 0.0]
    else:
        size = [round(max_co.x - min_co.x, 3), round(max_co.y - min_co.y, 3), round(max_co.z - min_co.z, 3)]

    return {
        "mesh_count": len([o for o in objs if o.type == 'MESH']),
        "triangles": total_tris,
        "bounds_meters_xyz": size,
        "materials": sorted(materials),
        "negative_scale_objects": neg_scale_objs,
        "missing_uv_count": len(no_uv_objs),
    }


def export_selected_fbx(filepath):
    """按 Unity 最佳实践导出当前选中对象为 FBX（动态过滤适配 Blender 3.6/4.x/5.x）"""
    desired_kwargs = {
        "filepath": filepath,
        "use_selection": True,
        "object_types": {'MESH', 'ARMATURE', 'EMPTY'},
        "use_mesh_modifiers": True,
        "mesh_smooth_type": 'FACE',
        "use_tspace": True,
        "global_scale": 1.0,
        "apply_unit_scale": True,
        "apply_scale_options": 'FBX_SCALE_ALL',
        "axis_forward": '-Z',
        "axis_up": 'Y',
        "bake_space_transform": True,
        "add_leaf_bones": False,
        "bake_anim": False,
        "path_mode": 'COPY',
        "embed_textures": True,
    }
    valid_props = set(bpy.ops.export_scene.fbx.get_rna_type().properties.keys())
    safe_kwargs = {k: v for k, v in desired_kwargs.items() if k in valid_props}
    bpy.ops.export_scene.fbx(**safe_kwargs)


def export_selected_glb(filepath):
    """按 Unity/glTFast 标准导出当前选中对象为 GLB（动态过滤适配 Blender 3.6/4.x/5.x）"""
    desired_kwargs = {
        "filepath": filepath,
        "export_format": 'GLB',
        "use_selection": True,
        "export_apply": True,
        "export_yup": True,
        "export_cameras": False,
        "export_lights": False,
    }
    valid_props = set(bpy.ops.export_scene.gltf.get_rna_type().properties.keys())
    safe_kwargs = {k: v for k, v in desired_kwargs.items() if k in valid_props}
    bpy.ops.export_scene.gltf(**safe_kwargs)


def enable_best_cycles_device():
    """跨平台自动选择最优 Cycles 设备: OPTIX -> CUDA -> METAL -> HIP -> ONEAPI -> CPU"""
    scene = bpy.context.scene
    if scene.render.engine != 'CYCLES':
        return "NON_CYCLES"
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
                    scene.cycles.device = 'GPU'
                    return backend
            except Exception:
                continue
    except Exception:
        pass
    scene.cycles.device = 'CPU'
    return "CPU"


def render_quick_preview(out_path):
    """使用场景现有主摄像机渲染一张快速审核缩略图（全平台 GPU/CPU 自动回落）"""
    scene = bpy.context.scene
    if scene.camera is None:
        print("[INFO] No camera found for preview, skipping.")
        return False
    backend = enable_best_cycles_device()
    print(f"[INFO] Preview render backend: {backend}")
    scene.render.resolution_x = 960
    scene.render.resolution_y = 960
    scene.render.resolution_percentage = 100
    if scene.render.engine == 'CYCLES':
        scene.cycles.samples = 48 if backend != "CPU" else 24
    scene.render.filepath = out_path
    bpy.ops.render.render(write_still=True)
    return True


def select_only(objs):
    """仅选中指定列表中的可见网格/骨架对象"""
    bpy.ops.object.select_all(action='DESELECT')
    active = None
    for obj in objs:
        if obj.type in ('MESH', 'ARMATURE') and not obj.hide_viewport:
            obj.select_set(True)
            if active is None:
                active = obj
    if active is not None:
        bpy.context.view_layer.objects.active = active
    return active is not None


def collect_meshes_recursive(collection):
    """递归收集集合内所有可见 Mesh 对象"""
    objs = [o for o in collection.objects if o.type == 'MESH' and not o.hide_viewport]
    for child in collection.children:
        objs.extend(collect_meshes_recursive(child))
    return objs


def main():
    args = parse_args()
    in_path = os.path.abspath(args.input)
    out_dir = os.path.abspath(args.output_dir)
    os.makedirs(out_dir, exist_ok=True)

    # 处理 --format 与旧开关 --export-glb
    do_fbx = args.format in ("fbx", "both")
    do_glb = args.format in ("glb", "both") or args.export_glb

    bpy.ops.wm.open_mainfile(filepath=in_path)

    preview_file = None
    if args.preview:
        p_path = os.path.join(out_dir, "preview.png")
        if render_quick_preview(p_path):
            preview_file = p_path

    tex_dir = os.path.join(out_dir, "Textures")
    extracted_textures = extract_packed_textures(tex_dir)
    converted_mats = prepare_materials_for_unity()

    skip_set = {s.strip() for s in args.skip_collections.split(",") if s.strip()}
    export_groups = []

    if args.mode == "single":
        all_meshes = []
        for col in bpy.context.scene.collection.children:
            if col.name in skip_set:
                continue
            all_meshes.extend(collect_meshes_recursive(col))
        all_meshes.extend([o for o in bpy.context.scene.collection.objects if o.type == 'MESH'])
        stem = sanitize_filename(args.name or os.path.splitext(os.path.basename(in_path))[0])
        export_groups.append((stem, list(dict.fromkeys(all_meshes))))
    else:
        for col in bpy.context.scene.collection.children:
            if col.name in skip_set:
                continue
            meshes = list(dict.fromkeys(collect_meshes_recursive(col)))
            if meshes:
                export_groups.append((sanitize_filename(col.name), meshes))

    report = {
        "status": "ok",
        "source_blend": in_path,
        "output_dir": out_dir,
        "mode": args.mode,
        "format": "both" if (do_fbx and do_glb) else ("glb" if do_glb else "fbx"),
        "blender_version": bpy.app.version_string,
        "extracted_textures": extracted_textures,
        "procedural_materials_color_synced": converted_mats,
        "preview_image": preview_file,
        "total_triangles": 0,
        "warnings": [],
        "exports": [],
    }

    for group_name, meshes in export_groups:
        if not select_only(meshes):
            continue
        stats = measure_objects(meshes)

        fbx_file = None
        fbx_kb = 0.0
        if do_fbx:
            fbx_path = os.path.join(out_dir, f"{group_name}.fbx")
            export_selected_fbx(fbx_path)
            fbx_file = os.path.basename(fbx_path)
            fbx_kb = round(os.path.getsize(fbx_path) / 1024.0, 1) if os.path.exists(fbx_path) else 0.0

        glb_file = None
        glb_kb = 0.0
        if do_glb:
            glb_path = os.path.join(out_dir, f"{group_name}.glb")
            export_selected_glb(glb_path)
            glb_file = os.path.basename(glb_path)
            glb_kb = round(os.path.getsize(glb_path) / 1024.0, 1) if os.path.exists(glb_path) else 0.0

        item_warnings = []
        if stats["triangles"] > args.tri_budget:
            item_warnings.append(
                f"Tri count {stats['triangles']} exceeds budget {args.tri_budget}; consider reducing Bevel segments."
            )
        if stats["negative_scale_objects"]:
            item_warnings.append(f"Negative scale detected: {stats['negative_scale_objects']}")

        report["total_triangles"] += stats["triangles"]
        report["warnings"].extend([f"[{group_name}] {w}" for w in item_warnings])
        report["exports"].append({
            "name": group_name,
            "fbx_file": fbx_file,
            "fbx_size_kb": fbx_kb,
            "glb_file": glb_file,
            "glb_size_kb": glb_kb,
            **stats,
            "warnings": item_warnings,
        })

    if not report["exports"]:
        report["status"] = "empty"
        report["warnings"].append("No exportable meshes found.")

    report_path = os.path.join(out_dir, "asset_report.json")
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print("UNITY_EXPORT_COMPLETE:", report_path)
    print(f"TOTAL_EXPORTS: {len(report['exports'])}, TOTAL_TRIS: {report['total_triangles']}")


if __name__ == "__main__":
    main()
