---
name: blender-to-unity
description: >-
  End-to-end Blender-to-Unity game asset and scene production workflow. Use when
  the user wants to model 3D game assets or environments in Blender (bpy),
  export them cleanly to Unity (FBX/GLB with Y-Up axis, scale, textures, and
  polycount checks), set up automated Unity import/prefab pipelines, or iterate
  between Blender art and Unity gameplay across Blender 3.6/4.x/5.x and Unity
  2021/2022/6.
---

# Blender → Unity 游戏开发自动化工作流（全版本通用版）

本技能定义了从 **Blender 后台建模 → 游戏化质检导出 → Unity 自动导入装配 → 玩法迭代验证** 的标准作业流程（SOP），兼容 **Windows / macOS / Linux**、**Blender 3.6 / 4.x / 5.x** 以及 **Unity 2021.3 / 2022.3 / Unity 6（Built-in / URP / HDRP）**。

## 第 0 步：环境自检与版本适配

首次在新机器或新项目中使用时，先运行跨平台自检脚本确认本机所有可用版本：
```bash
python ./scripts/run_pipeline.py --doctor
```
- **可执行文件解析优先级**：命令行 `--blender-exe` / `--unity-exe` → `pipeline.config.json` → 环境变量 `BLENDER_EXE` / `UNITY_EXE` → 自动探测系统 `PATH` 与常见安装目录。
- 详细的多版本搭配方法、渲染管线兼容矩阵与排错说明，请参阅 [多版本搭配与兼容指南](./references/compatibility_guide.md)。

---

## 标准 5 步工作流（SOP）

### 第 1 步：确定资产规格与目录结构
先阅读 [建模与命名规范](./references/modeling_and_naming_standards.md)：
- **比例统一**：`1 Blender Unit = 1 米 = 1 Unity Unit`。
- **Pivot 归位**：独立道具原点在底部中心 `(0, 0, 0)`；建筑模块原点在统一网格角点。
- **推荐 Unity 目录约定**：
  ```text
  <UnityProject>/Assets/
  ├── Art/Models/<AssetGroup>/      # Blender 直接导出 .fbx/.glb 与 Textures/ 到这里
  ├── Prefabs/Generated/            # 自动装配好的 Prefab
  ├── Scripts/                      # 游戏玩法 C# 脚本
  └── Editor/BlenderWorkflow/       # 放置本工作流的自动导入脚本
  ```

### 第 2 步：在 Blender 中脚本化建模与预览
1. 使用 `bpy` 编写建模脚本，按功能拆分成清晰的 **Collection**（如 `01_Architecture`、`02_Props`）。
2. 为兼容 Blender 3.6/4.x/5.x 与中英文界面：按节点类型 (`node.type == 'BSDF_PRINCIPLED'`) 查找节点，并对 `Coat Weight`/`Clearcoat` 等更名端口做兼容映射。
3. 为需要精确碰撞的不可见代理盒命名以 `_COL` 结尾（导入 Unity 时自动转成隐藏碰撞体）。

### 第 3 步：运行跨平台导出与质检脚本
优先使用跨平台入口 [run_pipeline.py](./scripts/run_pipeline.py)（Windows 也可用 [run_pipeline.ps1](./scripts/run_pipeline.ps1)）：

```bash
# 方式 1：命令行一键导出（支持 --format fbx | glb | both）
python ./scripts/run_pipeline.py \
  --blend "path/to/scene.blend" \
  --out "path/to/UnityProject/Assets/Art/Models/MyScene" \
  --mode collections \
  --format fbx \
  --preview

# 方式 2：使用项目配置文件（适合多版本固定搭配）
python ./scripts/run_pipeline.py --config pipeline.config.json
```

导出引擎 [blender_export_unity.py](./scripts/blender_export_unity.py) 会自动完成：
- 动态适配 Blender 3.6/4.x/5.x 导出器参数，烘焙 Unity Y-Up 变换并应用修改器。
- 剔除预览灯光与摄像机，解包图像纹理至 `Textures/`，同步程序化材质代表色防止白模。
- 生成 `asset_report.json` 质检报告（面数、尺寸、负缩放与超预算预警）。

### 第 4 步：接入 Unity 自动导入与 Prefab 生成
首次在新 Unity 项目启用时，传入 `--unity-project <dir> --install-unity-tools`（或复制 `resources/` 下两个 `.cs` 到 `Assets/Editor/BlenderWorkflow/`）：
1. [UnityBlenderPostprocessor.cs](./resources/UnityBlenderPostprocessor.cs)（兼容 Unity 2021/2022/6 与 Built-in/URP/HDRP）
2. [UnityBatchImportTool.cs](./resources/UnityBatchImportTool.cs)

### 第 5 步：验证闭环
1. 检查 `asset_report.json`，确认 `status == "ok"` 且无异常警告。
2. **Unity 2021/2022 LTS**：切回 Unity Editor 自动刷新资产，可在菜单运行 **`Tools → Blender Workflow → Diagnose Environment & Pipeline`** 与 **`Rebuild Prefabs From Models`**；若 Editor 未打开，传入 `--run-unity-batch` 执行无头校验。
3. **Unity 6.0+**：若安装了 `unity-cli` 与 `com.unity.pipeline`，可直接通过 CLI 触发热编译、Console 零错误校验及 Play Mode 运行验证。
