#!/usr/bin/env python3
"""
跨平台 Blender -> Unity 自动化流水线总入口（零外部依赖，仅用 Python 3 标准库）
支持系统: Windows / macOS / Linux
支持搭配: Blender 3.6 LTS / 4.x / 5.x  x  Unity 2021.3 / 2022.3 / Unity 6 (6000.x)

常用用法:
  1. 环境自检（自动发现本机全部 Blender/Unity 版本并给出推荐搭配）:
     python run_pipeline.py --doctor

  2. 按配置文件一键运行:
     python run_pipeline.py --config pipeline.config.json

  3. 命令行直接指定参数导出并同步到 Unity 项目:
     python run_pipeline.py --blend scene.blend --out UnityProj/Assets/Art/Models/Scene \
       --mode collections --unity-project UnityProj --install-unity-tools
"""

import argparse
import glob
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parent.parent
EXPORT_PY = Path(__file__).resolve().parent / "blender_export_unity.py"
RESOURCES_DIR = SKILL_ROOT / "resources"


def detect_blenders():
    """跨平台扫描本机已安装的所有 Blender 可执行文件"""
    found = []
    seen = set()

    def add(p):
        if not p:
            return
        rp = str(Path(p).resolve()) if Path(p).exists() else str(p)
        if Path(rp).is_file() and rp.lower() not in seen:
            seen.add(rp.lower())
            found.append(rp)

    add(os.environ.get("BLENDER_EXE"))
    add(shutil.which("blender"))

    sys_name = platform.system()
    if sys_name == "Windows":
        patterns = [
            r"C:\Program Files\Blender Foundation\Blender*\blender.exe",
            r"C:\Program Files (x86)\Steam\steamapps\common\Blender\blender.exe",
            r"D:\blender.exe",
            r"D:\Blender*\blender.exe",
            r"D:\Program Files\Blender Foundation\Blender*\blender.exe",
            r"E:\Blender*\blender.exe",
        ]
        for pat in patterns:
            for m in sorted(glob.glob(pat), reverse=True):
                add(m)
    elif sys_name == "Darwin":
        patterns = [
            "/Applications/Blender.app/Contents/MacOS/Blender",
            "/Applications/Blender*.app/Contents/MacOS/Blender",
            str(Path.home() / "Applications/Blender*.app/Contents/MacOS/Blender"),
        ]
        for pat in patterns:
            for m in sorted(glob.glob(pat), reverse=True):
                add(m)
    else:
        for cand in ("/usr/bin/blender", "/usr/local/bin/blender", "/snap/bin/blender"):
            add(cand)
        for m in sorted(glob.glob(str(Path.home() / "blender*/blender")), reverse=True):
            add(m)

    return found


def detect_unities():
    """跨平台扫描本机通过 Unity Hub 或自定义路径安装的所有 Unity Editor"""
    found = []
    seen = set()

    def add(p):
        if not p:
            return
        rp = str(Path(p).resolve()) if Path(p).exists() else str(p)
        if Path(rp).is_file() and rp.lower() not in seen:
            seen.add(rp.lower())
            found.append(rp)

    add(os.environ.get("UNITY_EXE"))
    add(shutil.which("Unity"))

    sys_name = platform.system()
    if sys_name == "Windows":
        # 优先读取 Unity Hub 的自定义编辑器安装路径
        sec_path = Path(os.environ.get("APPDATA", "")) / "UnityHub" / "secondaryInstallPath.json"
        hub_roots = [r"C:\Program Files\Unity\Hub\Editor"]
        if sec_path.is_file():
            try:
                raw = json.loads(sec_path.read_text(encoding="utf-8"))
                if isinstance(raw, str) and raw:
                    hub_roots.append(raw)
            except Exception:
                pass
        for root in hub_roots:
            for m in sorted(glob.glob(os.path.join(root, "*", "Editor", "Unity.exe")), reverse=True):
                add(m)
        for m in sorted(glob.glob(r"D:\*\Editor\Unity.exe"), reverse=True):
            add(m)
    elif sys_name == "Darwin":
        for m in sorted(glob.glob("/Applications/Unity/Hub/Editor/*/Unity.app/Contents/MacOS/Unity"), reverse=True):
            add(m)
    else:
        for pat in (
            str(Path.home() / "Unity/Hub/Editor/*/Editor/Unity"),
            "/opt/unity/Editor/Unity",
        ):
            for m in sorted(glob.glob(pat), reverse=True):
                add(m)

    return found


def get_blender_version(exe_path):
    """查询 Blender 版本号字符串"""
    try:
        out = subprocess.check_output([exe_path, "--version"], text=True, stderr=subprocess.STDOUT, timeout=15)
        first = out.strip().splitlines()[0] if out.strip() else "Unknown"
        return first
    except Exception as e:
        return f"Unavailable ({e})"


def infer_unity_version(exe_path):
    """从 Unity Editor 路径中解析版本号（如 2022.3.45f1 或 6000.0.28f1）"""
    m = re.search(r"((?:20\d{2}|60\d{2})\.\d+\.\d+[a-z0-9]*)", exe_path, re.IGNORECASE)
    return m.group(1) if m else "Unknown"


def detect_unity_project_info(project_path):
    """读取 Unity 项目版本与当前渲染管线（Built-in / URP / HDRP）"""
    p = Path(project_path)
    info = {"unity_version": "Unknown", "render_pipeline": "Built-in", "has_pipeline_pkg": False}
    ver_file = p / "ProjectSettings" / "ProjectVersion.txt"
    if ver_file.is_file():
        m = re.search(r"m_EditorVersion:\s*(\S+)", ver_file.read_text(encoding="utf-8", errors="ignore"))
        if m:
            info["unity_version"] = m.group(1)

    manifest = p / "Packages" / "manifest.json"
    if manifest.is_file():
        try:
            deps = json.loads(manifest.read_text(encoding="utf-8")).get("dependencies", {})
            if "com.unity.render-pipelines.universal" in deps:
                info["render_pipeline"] = "URP"
            elif "com.unity.render-pipelines.high-definition" in deps:
                info["render_pipeline"] = "HDRP"
            if "com.unity.pipeline" in deps:
                info["has_pipeline_pkg"] = True
        except Exception:
            pass
    return info


def run_doctor(unity_project=None):
    """打印完整跨版本环境自检报告"""
    print("=" * 64)
    print("Blender -> Unity Workflow Environment Doctor")
    print("=" * 64)
    print(f"OS            : {platform.system()} {platform.release()} ({platform.machine()})")
    print(f"Python        : {platform.python_version()}")

    blenders = detect_blenders()
    print(f"\n[Blender] 检测到 {len(blenders)} 个安装:")
    if not blenders:
        print("  - 未找到 blender。请安装 Blender 3.6+/4.x/5.x 并设置 BLENDER_EXE 或加入 PATH。")
    for b in blenders:
        ver = get_blender_version(b)
        print(f"  - {ver}\n    路径: {b}")

    unities = detect_unities()
    print(f"\n[Unity Editor] 检测到 {len(unities)} 个安装:")
    if not unities:
        print("  - 未找到 Unity Editor。若需命令行批处理同步，请设置 UNITY_EXE。")
    for u in unities:
        ver = infer_unity_version(u)
        mode_hint = "支持 unity-cli / com.unity.pipeline + Batchmode" if ver.startswith("60") else "支持 AssetPostprocessor + Batchmode"
        print(f"  - Unity {ver} ({mode_hint})\n    路径: {u}")

    unity_cli = shutil.which("unity")
    print(f"\n[Unity CLI]   : {unity_cli or '未安装（Unity 2021/2022 无需此工具；Unity 6+ 可选安装）'}")

    if unity_project:
        pinfo = detect_unity_project_info(unity_project)
        print(f"\n[目标 Unity 项目] {unity_project}")
        print(f"  - 项目 Unity 版本 : {pinfo['unity_version']}")
        print(f"  - 渲染管线        : {pinfo['render_pipeline']}")
        print(f"  - com.unity.pipeline: {'已安装' if pinfo['has_pipeline_pkg'] else '未安装'}")

    print("\n[推荐工作模式]")
    if blenders and unities:
        top_u = infer_unity_version(unities[0])
        if top_u.startswith("60") and unity_cli:
            print("  -> 完整双引擎实时模式：Blender 自动导出 + Unity 6 unity-cli/pipeline 实时驱动")
        else:
            print("  -> 通用兼容模式：Blender 自动导出 FBX/GLB + Unity AssetPostprocessor 自动装配 / Batchmode 校验")
    elif blenders:
        print("  -> 离线资产包模式：Blender 自动生成 Unity-ready FBX/GLB 与质检报告，随时拖入任意 Unity 项目")
    else:
        print("  -> 请先安装 Blender 并通过 BLENDER_EXE 或 --blender-exe 指定路径")
    print("=" * 64)


def load_config(config_path):
    """读取可选的 pipeline.config.json 配置"""
    if not config_path:
        return {}
    p = Path(config_path)
    if not p.is_file():
        raise FileNotFoundError(f"配置文件不存在: {config_path}")
    return json.loads(p.read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(description="Cross-platform Blender-to-Unity asset pipeline runner")
    parser.add_argument("--doctor", action="store_true", help="扫描本机 Blender/Unity 版本并输出兼容诊断")
    parser.add_argument("--config", default="", help="可选的 JSON 配置文件路径 (pipeline.config.json)")
    parser.add_argument("--blend", default="", help="输入的 .blend 文件路径")
    parser.add_argument("--out", default="", help="导出目录（可直接指向 Unity Assets/Art/Models/...）")
    parser.add_argument("--mode", choices=["single", "collections"], default=None, help="导出拆分模式")
    parser.add_argument("--name", default=None, help="single 模式导出文件名")
    parser.add_argument("--format", choices=["fbx", "glb", "both"], default=None, help="导出格式")
    parser.add_argument("--preview", action="store_true", help="附带渲染快速预览图")
    parser.add_argument("--tri-budget", type=int, default=None, help="单模块三角面预警阈值")
    parser.add_argument("--skip-collections", default=None, help="逗号分隔的跳过集合列表")
    parser.add_argument("--unity-project", default="", help="目标 Unity 项目根目录")
    parser.add_argument("--install-unity-tools", action="store_true", help="复制自动化 Editor 脚本到 Unity 项目")
    parser.add_argument("--run-unity-batch", action="store_true", help="当 Unity 未打开时执行 Batchmode 刷新与 Prefab 同步")
    parser.add_argument("--blender-exe", default="", help="手动指定 Blender 可执行文件路径")
    parser.add_argument("--unity-exe", default="", help="手动指定 Unity 可执行文件路径")
    args = parser.parse_args()

    cfg = load_config(args.config)
    unity_project = args.unity_project or cfg.get("unity_project", "")

    if args.doctor:
        run_doctor(unity_project or None)
        return 0

    blend_file = args.blend or cfg.get("blend_file", "")
    out_dir = args.out or cfg.get("output_dir", "")
    if not blend_file or not out_dir:
        parser.error("请提供 --blend 和 --out 参数，或使用 --config / --doctor。")

    mode = args.mode or cfg.get("mode", "collections")
    export_format = args.format or cfg.get("export_format", "fbx")
    tri_budget = args.tri_budget if args.tri_budget is not None else int(cfg.get("tri_budget", 25000))
    skip_collections = args.skip_collections or cfg.get("skip_collections", "08_Lighting_And_Cameras,Lighting,Cameras")
    asset_name = args.name if args.name is not None else cfg.get("asset_name", "")
    do_preview = args.preview or bool(cfg.get("preview", False))

    blender_exe = args.blender_exe or cfg.get("blender_exe", "")
    if not blender_exe:
        blenders = detect_blenders()
        if not blenders:
            raise RuntimeError("未找到 Blender 可执行文件，请通过 --blender-exe 或环境变量 BLENDER_EXE 指定。")
        blender_exe = blenders[0]

    cmd = [
        blender_exe,
        "--background",
        "--python", str(EXPORT_PY),
        "--",
        "--input", str(Path(blend_file).resolve()),
        "--output-dir", str(Path(out_dir).resolve()),
        "--mode", mode,
        "--format", export_format,
        "--tri-budget", str(tri_budget),
        "--skip-collections", skip_collections,
    ]
    if asset_name:
        cmd += ["--name", asset_name]
    if do_preview:
        cmd.append("--preview")

    print(f"[1/3] 使用 Blender ({blender_exe}) 导出资产...")
    res = subprocess.run(cmd)
    if res.returncode != 0:
        return res.returncode

    report_path = Path(out_dir) / "asset_report.json"
    if report_path.is_file():
        report = json.loads(report_path.read_text(encoding="utf-8"))
        print("[2/3] 导出质检摘要:")
        print(f"  - Blender 版本 : {report.get('blender_version')}")
        print(f"  - 状态 / 格式  : {report.get('status')} / {export_format}")
        print(f"  - 模块数 / 面数: {len(report.get('exports', []))} 个模块 | {report.get('total_triangles', 0)} tris")
        for item in report.get("exports", []):
            dims = " x ".join(str(v) for v in item.get("bounds_meters_xyz", []))
            f_label = item.get("fbx_file") or item.get("glb_file")
            print(f"  * {f_label} | {item.get('mesh_count')} meshes | {item.get('triangles')} tris | 尺寸(m): {dims}")
        if report.get("warnings"):
            print("  [WARN] 质检提示:")
            for w in report["warnings"]:
                print(f"    - {w}")

    if unity_project and (args.install_unity_tools or cfg.get("install_unity_tools", False)):
        ed_dir = Path(unity_project) / "Assets" / "Editor" / "BlenderWorkflow"
        ed_dir.mkdir(parents=True, exist_ok=True)
        for cs_name in ("UnityBlenderPostprocessor.cs", "UnityBatchImportTool.cs"):
            shutil.copy2(RESOURCES_DIR / cs_name, ed_dir / cs_name)
        print(f"[3/3] 已同步 Unity Editor 自动化脚本到: {ed_dir}")

    if unity_project and (args.run_unity_batch or cfg.get("run_unity_batch", False)):
        lock_file = Path(unity_project) / "Temp" / "UnityLockfile"
        if lock_file.exists():
            print("[INFO] Unity Editor 正在打开该项目，已跳过 Batchmode；切回 Unity 窗口即可自动热刷新。")
        else:
            unity_exe = args.unity_exe or cfg.get("unity_exe", "")
            if not unity_exe:
                unities = detect_unities()
                if not unities:
                    raise RuntimeError("未找到 Unity Editor，请通过 --unity-exe 或环境变量 UNITY_EXE 指定。")
                unity_exe = unities[0]
            log_file = Path(out_dir) / "unity_batch_import.log"
            u_cmd = [
                unity_exe, "-batchmode", "-nographics", "-quit",
                "-projectPath", str(Path(unity_project).resolve()),
                "-executeMethod", "BlenderWorkflow.BatchImportTool.SyncAndVerify",
                "-logFile", str(log_file),
            ]
            print(f"[3/3] 启动 Unity Batchmode 同步与校验 ({unity_exe})...")
            u_res = subprocess.run(u_cmd)
            if u_res.returncode != 0:
                print(f"[ERROR] Unity Batchmode 失败 (exit {u_res.returncode})，日志: {log_file}")
                return u_res.returncode
            print(f"[OK] Unity 同步校验完成！日志: {log_file}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
