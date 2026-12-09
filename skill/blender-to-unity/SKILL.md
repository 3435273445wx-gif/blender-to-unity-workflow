---
name: blender-to-unity
description: >-
  End-to-end Blender-to-Unity game asset and scene production workflow. Use when
  the user wants to model 3D game assets or environments in Blender (bpy),
  export them cleanly to Unity (FBX/GLB with Y-Up axis, scale, textures, and
  polycount checks), set up automated Unity import/prefab pipelines, or iterate
  between Blender art and Unity gameplay.
---

# Blender → Unity 游戏开发自动化工作流

本技能定义了从 **Blender 后台建模 → 游戏化质检导出 → Unity 自动导入装配 → 玩法迭代验证** 的标准作业流程（SOP）。

## 环境配置约定

脚本会自动按以下顺序查找本机可执行文件，无需硬编码路径：
1. 命令行参数 `-BlenderExe` / `-UnityExe`
2. 环境变量 `BLENDER_EXE` / `UNITY_EXE`
3. 系统 `PATH` 中的 `blender` / `Unity` 或 Windows 常见安装路径

> **Unity 版本双轨策略**：
> - **Unity 2022.3 LTS**：通过 `AssetPostprocessor` 自动导入 + Editor 菜单一键刷新 Prefab + 可选 `-batchmode` 无头校验。
> - **Unity 6.0+**：可结合 `unity-cli` 与 `com.unity.pipeline` 实现实时编辑器驱动与 Play Mode 截屏验证。

---

## 标准 5 步工作流（SOP）

### 第 1 步：确定资产规格与目录结构
先阅读 [建模与命名规范](./references/modeling_and_naming_standards.md)，确认以下要点：
- **比例统一**：`1 Blender Unit = 1 米 = 1 Unity Unit`。
- **Pivot 归位**：独立道具原点在底部中心 `(0, 0, 0)`；建筑模块原点在统一网格角点。
- **推荐 Unity 目录约定**：
  ```text
  <UnityProject>/Assets/
  ├── Art/Models/<AssetGroup>/      # Blender 直接导出 .fbx 与 Textures/ 到这里
  ├── Prefabs/Generated/            # 自动装配好的 Prefab
  ├── Scripts/                      # 游戏玩法 C# 脚本
  └── Editor/BlenderWorkflow/       # 放置本工作流的自动导入脚本
  ```

### 第 2 步：在 Blender 中脚本化建模与预览
1. 使用 `bpy` 编写建模脚本，按功能拆分为清晰的 **Collection**（如 `01_Architecture`、`02_Props`）。
2. 为需要精确碰撞的不可见代理盒命名以 `_COL` 结尾（导入 Unity 时自动转成隐藏碰撞体）。
3. 渲染预览图确认外观、比例、零穿模后再导出。

### 第 3 步：运行标准导出与质检脚本
调用 [blender_export_unity.py](./scripts/blender_export_unity.py) 或一键脚本 [run_pipeline.ps1](./scripts/run_pipeline.ps1)：

```powershell
powershell -ExecutionPolicy Bypass -File ./scripts/run_pipeline.ps1 `
  -BlendFile "path/to/scene.blend" `
  -OutputDir "path/to/UnityProject/Assets/Art/Models/MyScene" `
  -Mode collections `
  -Preview
```

脚本会自动完成：
- 应用所有修改器并烘焙 Unity Y-Up 变换（`axis_forward='-Z'`, `axis_up='Y'`, `bake_space_transform=True`）。
- 剔除测试用摄像机与灯光，避免污染 Unity 场景。
- 解包图像贴图到 `Textures/`，同步程序化材质代表色防止白模，并生成 `asset_report.json` 质检报告。

### 第 4 步：接入 Unity 自动导入与 Prefab 生成
首次在新 Unity 项目启用时，传入 `-UnityProjectPath <dir> -InstallUnityEditorTools`（或手动复制 `resources/` 下两个 `.cs` 文件到 `Assets/Editor/BlenderWorkflow/`）：
1. [UnityBlenderPostprocessor.cs](./resources/UnityBlenderPostprocessor.cs)
2. [UnityBatchImportTool.cs](./resources/UnityBatchImportTool.cs)

### 第 5 步：验证闭环
1. 检查 `asset_report.json`，确认 `status == "ok"`、无三角面异常或负缩放。
2. 切回已打开的 Unity Editor 自动刷新资产，并点击顶部菜单 **`Tools → Blender Workflow → Rebuild Prefabs From Models`**；若 Editor 未打开，可传入 `-RunUnityBatch` 执行无头同步校验。
