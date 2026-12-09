#!/usr/bin/env python3
"""
Blender-to-Unity AI Agent Skill 一键安装器（跨平台，零外部依赖）
支持一键安装到 Antigravity、Claude Code、Cursor、Codex 或指定项目的 .agents/skills/。

常用用法:
  python install.py                          # 自动安装到当前机器的 Antigravity 全局技能目录
  python install.py --target all             # 自动探测本机已有的全部 AI Agent 目录并同步安装
  python install.py --target claude          # 安装到 Claude Code (~/.claude/skills/)
  python install.py --target cursor          # 安装到 Cursor (~/.cursor/skills/)
  python install.py --project ./MyUnityGame  # 安装为当前游戏项目的团队共享 Skill (.agents/skills/)
  python install.py --dry-run                # 仅预览安装目标路径，不写入磁盘
  python install.py --uninstall              # 卸载已安装的 Skill
"""

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

SKILL_NAME = "blender-to-unity"
REPO_ROOT = Path(__file__).resolve().parent
SKILL_SRC = REPO_ROOT / "skill" / SKILL_NAME

HOME = Path.home()
AGENT_TARGETS = {
    "antigravity": (HOME / ".gemini" / "config", HOME / ".gemini" / "config" / "skills" / SKILL_NAME),
    "claude": (HOME / ".claude", HOME / ".claude" / "skills" / SKILL_NAME),
    "cursor": (HOME / ".cursor", HOME / ".cursor" / "skills" / SKILL_NAME),
    "codex": (HOME / ".codex", HOME / ".codex" / "skills" / SKILL_NAME),
}


def resolve_targets(args):
    """根据命令行参数解析需要安装/卸载的目标路径列表"""
    if args.project:
        proj_dest = Path(args.project).resolve() / ".agents" / "skills" / SKILL_NAME
        return [("project", proj_dest)]

    if args.target == "all":
        matched = []
        for name, (root_dir, dest_dir) in AGENT_TARGETS.items():
            if root_dir.exists():
                matched.append((name, dest_dir))
        if not matched:
            matched.append(("antigravity", AGENT_TARGETS["antigravity"][1]))
        return matched

    return [(args.target, AGENT_TARGETS[args.target][1])]


def copy_skill(src: Path, dst: Path, dry_run: bool):
    if dry_run:
        print(f"  [DRY-RUN] 将复制 {src} -> {dst}")
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    print(f"  [OK] 已安装至: {dst}")


def remove_skill(dst: Path, dry_run: bool):
    if not dst.exists():
        print(f"  [SKIP] 未找到已安装的目录: {dst}")
        return
    if dry_run:
        print(f"  [DRY-RUN] 将删除 {dst}")
        return
    shutil.rmtree(dst)
    print(f"  [OK] 已卸载: {dst}")


def main():
    parser = argparse.ArgumentParser(description="One-click installer for the blender-to-unity AI Agent Skill")
    parser.add_argument(
        "--target",
        choices=["antigravity", "claude", "cursor", "codex", "all"],
        default="antigravity",
        help="目标 AI Agent 平台（默认: antigravity）",
    )
    parser.add_argument("--project", default="", help="安装到指定项目目录的 .agents/skills/blender-to-unity/")
    parser.add_argument("--uninstall", action="store_true", help="从目标目录卸载该 Skill")
    parser.add_argument("--dry-run", action="store_true", help="仅预览操作，不修改文件")
    parser.add_argument("--doctor", action="store_true", help="安装完成后自动执行一次 Blender/Unity 环境自检")
    args = parser.parse_args()

    if not SKILL_SRC.is_dir():
        print(f"[ERROR] 未找到 Skill 源目录: {SKILL_SRC}", file=sys.stderr)
        return 1

    targets = resolve_targets(args)
    action_label = "卸载" if args.uninstall else "安装"
    print(f"=== Blender-to-Unity Skill {action_label} ===")

    last_installed = None
    for name, dest in targets:
        print(f"目标 [{name}]:")
        if args.uninstall:
            remove_skill(dest, args.dry_run)
        else:
            copy_skill(SKILL_SRC, dest, args.dry_run)
            last_installed = dest

    if not args.uninstall and not args.dry_run and last_installed is not None:
        runner = last_installed / "scripts" / "run_pipeline.py"
        if args.doctor:
            print("\n=== 运行环境自检 (--doctor) ===")
            subprocess.run([sys.executable, str(runner), "--doctor"])
        else:
            print(f"\n安装完成！建议运行以下命令检测本机 Blender 与 Unity 版本:\n  python \"{runner}\" --doctor")

    return 0


if __name__ == "__main__":
    sys.exit(main())
