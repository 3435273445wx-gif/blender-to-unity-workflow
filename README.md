# Blender-to-Unity AI Game Asset Workflow

<p align="center">
  <b>简体中文</b> | <a href="./README_EN.md">English</a>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Blender-3.6%20--%205.2%2B%20LTS-E87D0D?logo=blender&logoColor=white" alt="Blender 3.6 - 5.2+" />
  <img src="https://img.shields.io/badge/Unity-2021%20%7C%202022%20%7C%206-222222?logo=unity&logoColor=white" alt="Unity 2021 / 2022 / 6" />
  <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux-3B82F6" alt="Cross Platform" />
  <img src="https://img.shields.io/badge/License-MIT-22C55E" alt="MIT License" />
</p>

一套面向独立游戏开发与 AI Agent 协作的 **全版本通用 Blender → Unity 自动化 3D 资产生产工作流**。  
支持 **Windows / macOS / Linux**，兼容 **Blender 3.6 / 4.x / 5.x** 与 **Unity 2021.3 / 2022.3 / Unity 6（Built-in / URP / HDRP）**，将后台程序化建模、GPU/CPU 预览、FBX/GLB 质检导出和 Unity 自动导入装配串成一条零硬编码的可复用流水线。

---

## 预览效果（内置完整示例：Isometric 温馨书房）

> 以下场景完全由 [examples/isometric_study_room/build_study_room.py](./examples/isometric_study_room/build_study_room.py) 通过 Blender Python 后台脚本生成（兼容 Blender 3.6/4.x/5.x 与多厂商 GPU/CPU），两张展示图均采用 **1:1（1440×1440）** 统一比例。

| Isometric 等距主视图（1:1） | 书桌与外设局部特写（1:1） |
| :---: | :---: |
| <img src="./docs/render_main.png" width="460" alt="Isometric Study Room Main" /> | <img src="./docs/render_closeup.png" width="460" alt="Desk Closeup" /> |

### 实测一键拆分导出数据（Unity-Ready FBX）

使用本工作流 `--mode collections` 对上述书房一键拆分的实测质检结果（完整报告见 [asset_report.sample.json](./examples/isometric_study_room/asset_report.sample.json)）：

| 导出模块 (FBX) | 网格数 | 三角面数 (Tris) | 包围盒尺寸 (m) | 文件大小 |
| :--- | :---: | :---: | :---: | :---: |
| `01_Architecture.fbx` | 148 | 19,056 | `3.60 × 3.62 × 2.96` | 598.1 KB |
| `02_Desk_And_Workspace.fbx` | 124 | 15,340 | `1.72 × 0.78 × 1.30` | 531.6 KB |
| `03_Desk_Chair.fbx` | 19 | 2,244 | `0.61 × 0.63 × 0.88` | 80.5 KB |
| `04_Bookshelf.fbx` | 121 | 17,184 | `0.42 × 1.48 × 2.37` | 518.9 KB |
| `05_Wall_Decor.fbx` | 54 | 20,112 | `3.20 × 3.09 × 0.83` | 408.7 KB |
| `06_Reading_Nook_And_Rug.fbx` | 27 | 5,960 | `2.67 × 2.31 × 1.62` | 150.7 KB |
| `07_Plants_And_Vinyl.fbx` | 72 | 10,200 | `0.88 × 2.18 × 1.29` | 319.6 KB |
| **合计（自动跳过灯光与相机集合）** | **565** | **90,096** | **已解包 UI 贴图 + 11 个程序化材质配色同步** | **2.61 MB** |

---

## 工作流架构

```mermaid
flowchart LR
    A["0. 环境自检与配置\n(--doctor / pipeline.config.json)"] --> B["1. Blender 后台建模\n(bpy 脚本 · 3.6/4.x/5.x 兼容)"]
    B --> C["2. 自动化质检导出\n(FBX/GLB · Y-Up · 贴图与配色同步)"]
    C --> D["3. Unity 自动导入\n(2021/2022/6 · Built-in/URP/HDRP)"]
    D --> E["4. Prefab 装配与校验\n(一键 Rebuild / Batchmode / unity-cli)"]
```

## 全版本与跨平台兼容能力

| 维度 | 支持范围 | 核心适配机制 |
| :--- | :--- | :--- |
| **操作系统** | Windows / macOS / Linux | 纯标准库跨平台入口 `run_pipeline.py`（另保留 Windows `run_pipeline.ps1`） |
| **Blender 版本** | 3.6 LTS / 4.x / 5.x（含中英文界面） | 节点按 `type` 查找、BSDF 端口别名映射、导出器参数动态过滤、`OPTIX/CUDA/METAL/HIP/ONEAPI/CPU` 自动回落 |
| **Unity 版本** | 2021.3 LTS / 2022.3 LTS / Unity 6 (6000.x) | 预处理器宏兼容各版本 API；Unity 2021/2022 用 `AssetPostprocessor` + Batchmode，Unity 6 可叠加 `unity-cli` / `com.unity.pipeline` |
| **渲染管线** | Built-in RP / URP / HDRP | 运行时自动识别当前管线并提供 `Tools → Blender Workflow → Diagnose Environment & Pipeline` 一键诊断 |
| **导出格式** | `fbx` / `glb` / `both` | 既支持 Unity 原生 FBX，也支持 glTFast / WebGL / 跨引擎 GLB 工作流 |

> 完整的版本搭配实操方法与排错手册见：[多版本搭配与兼容指南](./skill/blender-to-unity/references/compatibility_guide.md)。

---

## 仓库目录结构

```text
blender-to-unity-workflow/
├── README.md                                          # 简体中文文档
├── README_EN.md                                       # English documentation
├── LICENSE                                            # MIT License
├── install.py                                         # 一键安装 Skill 脚本 (Antigravity/Claude/Cursor/Codex)
├── .gitignore
├── pipeline.config.example.json                       # 可选多版本配置文件模板
├── docs/                                              # 示例渲染图与分享封面
│   ├── render_main.png                                # 1:1 主视图 (1440x1440)
│   ├── render_closeup.png                             # 1:1 书桌特写 (1440x1440)
│   └── social_preview.png                             # GitHub Social Preview (1280x640)
├── skill/blender-to-unity/                            # 可直接复用的 AI Agent Skill 与工具脚本
│   ├── SKILL.md                                       # 工作流主规范 (SOP)
│   ├── references/
│   │   ├── compatibility_guide.md                     # 多版本搭配与跨平台兼容指南
│   │   └── modeling_and_naming_standards.md           # 米制、Pivot、命名与面数预算规范
│   ├── scripts/
│   │   ├── run_pipeline.py                            # 跨平台总入口（支持 --doctor 与配置文件）
│   │   ├── run_pipeline.ps1                           # Windows PowerShell 快捷入口
│   │   └── blender_export_unity.py                    # 核心 Blender 导出与质检脚本
│   └── resources/
│       ├── UnityBlenderPostprocessor.cs               # Unity 自动导入、管线诊断与一键 Prefab 工具
│       └── UnityBatchImportTool.cs                    # Unity Batchmode 同步入口
└── examples/isometric_study_room/                     # 完整可运行建模示例
    ├── build_study_room.py                            # 温馨书房全流程建模渲染脚本
    └── asset_report.sample.json                       # 导出质检报告示例
```

---

## 快速开始

### 1. 一键环境自检（推荐第一步）
扫描本机已安装的所有 Blender / Unity 版本并给出适配建议：
```bash
python skill/blender-to-unity/scripts/run_pipeline.py --doctor
```

### 2. 指定任意版本搭配（3 种方式任选）
- **自动发现（零配置）**：直接运行即可自动探测系统里的 Blender / Unity。
- **配置文件（推荐多版本并存）**：复制 `pipeline.config.example.json` 为 `pipeline.config.json`，填入任意版本的 `blender_exe` / `unity_exe` / `export_format`，然后运行：
  ```bash
  python skill/blender-to-unity/scripts/run_pipeline.py --config pipeline.config.json
  ```
- **环境变量或命令行覆盖**：设置 `BLENDER_EXE` / `UNITY_EXE`，或通过 `--blender-exe` / `--unity-exe` 临时切换版本。

### 3. 运行示例并导出到 Unity
```bash
# 生成温馨书房 .blend 与 1:1 渲染图（输出至 examples/isometric_study_room/output/）
blender --background --python examples/isometric_study_room/build_study_room.py

# 导出为 Unity 模块 FBX（也可改为 --format glb 或 --format both）
python skill/blender-to-unity/scripts/run_pipeline.py \
  --blend examples/isometric_study_room/output/isometric_study_room.blend \
  --out path/to/YourUnityProject/Assets/Art/Models/StudyRoom \
  --mode collections \
  --format fbx \
  --unity-project path/to/YourUnityProject \
  --install-unity-tools
```
切回 Unity Editor 后，点击顶部菜单 **`Tools → Blender Workflow → Rebuild Prefabs From Models`** 即可批量生成带碰撞体的 Prefab。

### 4. 一键安装为 AI Agent Skill
直接运行根目录的一键安装脚本（自动支持 Antigravity、Claude Code、Cursor、Codex 或项目级 `.agents/skills/`）：
```bash
# 默认安装到 Antigravity 全局技能目录，并顺手运行环境自检
python install.py --doctor

# 或自动安装到本机已有的全部 AI Agent 平台
python install.py --target all

# 或安装为单个 Unity 项目的团队共享 Skill
python install.py --project path/to/YourUnityProject
```

---

## License

本项目采用 [MIT License](./LICENSE) 开源，欢迎自由使用、修改与二次开发。
