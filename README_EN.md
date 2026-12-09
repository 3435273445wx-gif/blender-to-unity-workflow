# Blender-to-Unity AI Game Asset Workflow

<p align="center">
  <a href="./README.md">简体中文</a> | <b>English</b>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Blender-3.6%20--%205.2%2B%20LTS-E87D0D?logo=blender&logoColor=white" alt="Blender 3.6 - 5.2+" />
  <img src="https://img.shields.io/badge/Unity-2021%20%7C%202022%20%7C%206-222222?logo=unity&logoColor=white" alt="Unity 2021 / 2022 / 6" />
  <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux-3B82F6" alt="Cross Platform" />
  <img src="https://img.shields.io/badge/License-MIT-22C55E" alt="MIT License" />
</p>

A cross-platform, multi-version **Blender → Unity automated 3D game asset production workflow & AI Agent Skill** designed for indie game developers and agentic coding assistants.  
It bridges headless Blender Python (`bpy`) modeling, GPU/CPU Cycles previews, Unity-ready FBX/GLB exporting with quality checks, and automated Unity Editor importing & Prefab assembly—with zero hardcoded paths.

---

## Showcase (Included Example: Cozy Isometric Study Room)

> The entire scene below was generated headlessly via [examples/isometric_study_room/build_study_room.py](./examples/isometric_study_room/build_study_room.py) (compatible with Blender 3.6/4.x/5.x and multi-vendor GPU/CPU backends), then split into 7 Unity-ready FBX modules with one command.

| Isometric Main View (1:1) | Desk & Peripherals Close-up (1:1) |
| :---: | :---: |
| <img src="./docs/render_main.png" width="460" alt="Isometric Study Room Main" /> | <img src="./docs/render_closeup.png" width="460" alt="Desk Closeup" /> |

### Verified Modular Export Metrics (`--mode collections`)

Measured directly from [asset_report.sample.json](./examples/isometric_study_room/asset_report.sample.json):

| Exported Module (FBX) | Meshes | Triangles | Bounds (m) | File Size |
| :--- | :---: | :---: | :---: | :---: |
| `01_Architecture.fbx` | 148 | 19,056 | `3.60 × 3.62 × 2.96` | 598.1 KB |
| `02_Desk_And_Workspace.fbx` | 124 | 15,340 | `1.72 × 0.78 × 1.30` | 531.6 KB |
| `03_Desk_Chair.fbx` | 19 | 2,244 | `0.61 × 0.63 × 0.88` | 80.5 KB |
| `04_Bookshelf.fbx` | 121 | 17,184 | `0.42 × 1.48 × 2.37` | 518.9 KB |
| `05_Wall_Decor.fbx` | 54 | 20,112 | `3.20 × 3.09 × 0.83` | 408.7 KB |
| `06_Reading_Nook_And_Rug.fbx` | 27 | 5,960 | `2.67 × 2.31 × 1.62` | 150.7 KB |
| `07_Plants_And_Vinyl.fbx` | 72 | 10,200 | `0.88 × 2.18 × 1.29` | 319.6 KB |
| **Total (auto-skips preview lights & cameras)** | **565** | **90,096** | **UI texture extracted + 11 procedural colors synced** | **2.61 MB** |

---

## Pipeline Architecture

```mermaid
flowchart LR
    A["0. Environment Doctor & Config\n(--doctor / pipeline.config.json)"] --> B["1. Headless Blender Modeling\n(bpy · Blender 3.6/4.x/5.x)"]
    B --> C["2. Export & QA Report\n(FBX/GLB · Y-Up · Textures & Colors)"]
    C --> D["3. Unity Auto-Import\n(2021/2022/6 · Built-in/URP/HDRP)"]
    D --> E["4. Prefab Assembly & Verification\n(Rebuild Menu / Batchmode / unity-cli)"]
```

## Multi-Version & Cross-Platform Compatibility

| Dimension | Supported Range | Built-in Adaptation |
| :--- | :--- | :--- |
| **OS** | Windows / macOS / Linux | Standard-library Python CLI `run_pipeline.py` (plus Windows `run_pipeline.ps1`) |
| **Blender** | 3.6 LTS / 4.x / 5.x (any UI locale) | Node lookup by `type`, Principled BSDF port aliases (`Clearcoat` ↔ `Coat Weight`), dynamic exporter kwargs filtering, `OPTIX/CUDA/METAL/HIP/ONEAPI/CPU` auto-fallback |
| **Unity** | 2021.3 LTS / 2022.3 LTS / Unity 6 (6000.x) | Preprocessor guards across Unity APIs; works out-of-the-box with `AssetPostprocessor` + Batchmode, and scales up to Unity 6 `unity-cli` / `com.unity.pipeline` |
| **Render Pipeline** | Built-in RP / URP / HDRP | Runtime pipeline detection with `Tools → Blender Workflow → Diagnose Environment & Pipeline` |
| **Export Format** | `fbx` / `glb` / `both` | Native Unity FBX or glTFast/WebGL/cross-engine GLB |

See [Compatibility Guide](./skill/blender-to-unity/references/compatibility_guide.md) for detailed pairing recipes.

---

## Quick Start

### 1. Run Environment Diagnostics
Auto-detect all installed Blender and Unity versions on your machine:
```bash
python skill/blender-to-unity/scripts/run_pipeline.py --doctor
```

### 2. Pair Any Versions (3 Flexible Ways)
- **Zero-config auto-detection**: Automatically picks the latest installed Blender and Unity.
- **Project config file**: Copy `pipeline.config.example.json` to `pipeline.config.json`, set `blender_exe`, `unity_exe`, and `export_format`, then run:
  ```bash
  python skill/blender-to-unity/scripts/run_pipeline.py --config pipeline.config.json
  ```
- **Environment variables or CLI flags**: Use `BLENDER_EXE` / `UNITY_EXE`, or pass `--blender-exe` / `--unity-exe`.

### 3. Generate the Example & Export to Unity
```bash
# Build the study room .blend and 1:1 renders into examples/isometric_study_room/output/
blender --background --python examples/isometric_study_room/build_study_room.py

# Export modular FBX assets (or use --format glb / --format both) and install Unity Editor tools
python skill/blender-to-unity/scripts/run_pipeline.py \
  --blend examples/isometric_study_room/output/isometric_study_room.blend \
  --out path/to/YourUnityProject/Assets/Art/Models/StudyRoom \
  --mode collections \
  --format fbx \
  --unity-project path/to/YourUnityProject \
  --install-unity-tools
```
Switch back to Unity Editor and run **`Tools → Blender Workflow → Rebuild Prefabs From Models`** to generate collider-ready Prefabs.

### 4. One-Click Install as an AI Agent Skill
Run the cross-platform installer at the repo root (supports Antigravity, Claude Code, Cursor, Codex, or project-scoped `.agents/skills/`):
```bash
# Install to Antigravity global skills and run environment diagnostics
python install.py --doctor

# Or install into all detected AI Agent skill folders on your machine
python install.py --target all

# Or install as a team-shared Skill inside a Unity project
python install.py --project path/to/YourUnityProject
```

---

## License

Released under the [MIT License](./LICENSE).
