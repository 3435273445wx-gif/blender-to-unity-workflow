# Blender-to-Unity AI Game Asset Workflow

一套面向独立游戏开发与 AI Agent 协作的 **Blender → Unity 自动化 3D 资产生产工作流**。  
通过 Python (`bpy`) 后台程序化建模、Cycles GPU 快速预览、游戏化质检导出（FBX/GLB）以及 Unity 自动化导入与 Prefab 装配，将原本割裂的建模与引擎集成过程串成一条可复用的流水线。

---

## 预览效果（内置完整示例：Isometric 温馨书房）

> 以下场景完全由 [examples/isometric_study_room/build_study_room.py](./examples/isometric_study_room/build_study_room.py) 通过 Blender Python 后台脚本生成，并使用 Cycles OPTIX 渲染，随后经由本工作流一键拆分为 7 个 Unity 模块 FBX。

| Isometric 等距主视图 | 书桌与外设局部特写 |
| :---: | :---: |
| ![Isometric Study Room Main](./docs/render_main.png) | ![Desk Closeup](./docs/render_closeup.png) |

---

## 工作流架构

```mermaid
flowchart LR
    A["1. Blender 后台建模\n(bpy 脚本 · 米制比例 · Collection 分层)"] --> B["2. 自动导出与质检\n(Y-Up 修正 · 贴图解包 · 程序化配色同步)"]
    B --> C["3. Unity 自动导入\n(AssetPostprocessor · _COL 碰撞体识别)"]
    C --> D["4. Prefab 装配与玩法开发\n(一键 Rebuild Prefabs · Batchmode 校验)"]
```

## 核心特性

- **开箱即用的 AI Agent Skill**：`skill/blender-to-unity/` 目录遵循标准 `SKILL.md` 规范，可直接安装到支持 Skill 的 AI 编码助手（如 Antigravity）中自动触发。
- **解决 Blender → Unity 常见痛点**：
  - **坐标系与旋转归零**：自动以 `axis_forward='-Z', axis_up='Y'` 并烘焙空间变换，导入 Unity 后 Transform 保持干净的 `(0,0,0)` 与 `(1,1,1)`。
  - **防止程序化材质变白模**：自动将无法被 FBX 识别的程序化节点（如 `ColorRamp` 木纹/布艺）代表色写回 `Principled BSDF Base Color`，同时保留真实图像纹理并解包到 `Textures/`。
  - **按模块拆分导出**：支持 `single`（单资产）或 `collections`（按顶层 Collection 拆分为多个独立 FBX，自动跳过灯光与摄像机集合）。
  - **结构化质检报告**：每次导出自动输出 `asset_report.json`，包含模块体积、网格数、三角面预算预警、包围盒尺寸（米）与负缩放检查。
- **Unity 双轨兼容**：
  - 兼容 **Unity 2022.3 LTS**（通过 `AssetPostprocessor` + 顶部菜单 `Tools → Blender Workflow → Rebuild Prefabs From Models` + `-batchmode` 无头校验）。
  - 预留 **Unity 6.0+** 升级策略（可无缝结合 `unity-cli` / `com.unity.pipeline` 实现实时 Play Mode 闭环）。

---

## 仓库目录结构

```text
blender-to-unity-workflow/
├── README.md
├── LICENSE
├── .gitignore
├── docs/                                              # 示例渲染图
│   ├── render_main.png
│   └── render_closeup.png
├── skill/blender-to-unity/                            # 可直接复用的 Skill 与自动化工具
│   ├── SKILL.md                                       # 工作流主规范 (SOP)
│   ├── references/
│   │   └── modeling_and_naming_standards.md           # 米制、Pivot、命名与面数预算规范
│   ├── scripts/
│   │   ├── blender_export_unity.py                    # 核心 Blender 导出与质检脚本
│   │   └── run_pipeline.ps1                           # Windows 一键流水线脚本
│   └── resources/
│       ├── UnityBlenderPostprocessor.cs               # Unity 自动导入与一键 Prefab 工具
│       └── UnityBatchImportTool.cs                    # Unity Batchmode 同步入口
└── examples/isometric_study_room/                     # 完整可运行建模示例
    ├── build_study_room.py                            # 温馨书房全流程建模渲染脚本
    └── asset_report.sample.json                       # 导出质检报告示例
```

---

## 快速开始

### 1. 环境准备
- **Blender 4.2+ / 5.2+ LTS**（建议配置到 `PATH` 或设置环境变量 `BLENDER_EXE`）
- **Unity 2022.3 LTS 或 Unity 6+**（如需无头同步，可设置环境变量 `UNITY_EXE`）

### 2. 运行示例：生成温馨书房场景
```powershell
blender --background --python .\examples\isometric_study_room\build_study_room.py
```
运行后会在 `examples/isometric_study_room/output/` 生成 `isometric_study_room.blend`、`render_main.png` 和 `render_closeup.png`。

### 3. 一键导出为 Unity 模块资产（FBX + 贴图 + 质检报告）
```powershell
powershell -ExecutionPolicy Bypass -File .\skill\blender-to-unity\scripts\run_pipeline.ps1 `
  -BlendFile .\examples\isometric_study_room\output\isometric_study_room.blend `
  -OutputDir .\examples\isometric_study_room\unity_export `
  -Mode collections
```

若要直接导入你的 Unity 项目并自动安装 Editor 自动化脚本：
```powershell
powershell -ExecutionPolicy Bypass -File .\skill\blender-to-unity\scripts\run_pipeline.ps1 `
  -BlendFile path\to\your_asset.blend `
  -OutputDir path\to\YourUnityProject\Assets\Art\Models\YourAsset `
  -UnityProjectPath path\to\YourUnityProject `
  -InstallUnityEditorTools
```
安装完成后，切回 Unity Editor 即可自动应用导入设置，点击顶部菜单 **`Tools → Blender Workflow → Rebuild Prefabs From Models`** 批量生成带碰撞体的 Prefab。

### 4. 作为 AI Agent Skill 安装
将 `skill/blender-to-unity/` 整个文件夹复制到全局技能目录（例如 `~/.gemini/config/skills/blender-to-unity/`）或项目根目录的 `.agents/skills/blender-to-unity/`，即可在后续游戏开发对话中自动生效。

---

## License

本项目采用 [MIT License](./LICENSE) 开源，欢迎自由使用、修改与二次开发。
