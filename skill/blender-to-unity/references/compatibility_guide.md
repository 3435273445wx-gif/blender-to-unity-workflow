# 多版本搭配与跨平台兼容指南 (Compatibility Guide)

本工作流通过**运行期特性探测 + 参数自适配 + 配置外置化**，支持不同版本的 Blender、Unity、操作系统及渲染管线自由组合，无需修改核心代码。

---

## 1. 兼容矩阵一览

### Blender 侧（建模、材质同步、FBX/GLB 导出）

| Blender 版本 | 支持状态 | 自动适配机制 |
| :--- | :---: | :--- |
| **Blender 3.6 LTS** | 完全支持 | 自动开启 `use_nodes`；`Principled BSDF` 自动映射 `Clearcoat`/`Transmission`/`Subsurface` 旧端口名；色彩管理自动回退至 `Filmic` |
| **Blender 4.0 ~ 4.5 LTS** | 完全支持 | 自动适配新 BSDF 端口（`Coat Weight` 等）；支持 `AgX` 色调映射；动态过滤导出器参数 |
| **Blender 5.0 ~ 5.2+ LTS** | 完全支持 | 跳过已废弃的 `use_nodes` 赋值（零 DeprecationWarning）；完整支持 FBX/GLB 导出与 Cycles OPTIX |
| **中/英/日等多语言界面** | 完全支持 | 按节点 `type` (`BSDF_PRINCIPLED` / `BACKGROUND` / `TEX_IMAGE`) 查找，不依赖节点显示名称 |
| **多厂商 GPU / 纯 CPU** | 完全支持 | 自动按 `OPTIX → CUDA → METAL → HIP → ONEAPI → CPU` 顺序探测最优加速后端 |

### Unity 侧（导入、碰撞体、Prefab 装配、命令行同步）

| Unity 版本 | 支持状态 | 推荐同步方式 |
| :--- | :---: | :--- |
| **Unity 2021.3 LTS** | 完全支持 | `AssetPostprocessor` 自动导入 + 菜单一键 `Rebuild Prefabs` + `-batchmode` 校验 |
| **Unity 2022.3 LTS** | 完全支持 | 同上（支持 Built-in / URP / HDRP 自动识别） |
| **Unity 6 (6000.x)** | 完全支持 | 兼容上述方式，且可叠加 `unity-cli` + `com.unity.pipeline` 实现运行中 Editor 实时驱动、热编译与 Play Mode 验证 |

### 操作系统侧

| 系统 | 推荐入口 | 自动探测路径范围 |
| :--- | :--- | :--- |
| **Windows** | `python run_pipeline.py` 或 `run_pipeline.ps1` | `PATH`、`Program Files`、Steam、Unity Hub `secondaryInstallPath.json`、自定义盘符 |
| **macOS** | `python3 run_pipeline.py` | `/Applications/Blender*.app`、`/Applications/Unity/Hub/Editor/*`（支持 Apple Silicon `METAL`） |
| **Linux** | `python3 run_pipeline.py` | `/usr/bin/blender`、Snap、`~/Unity/Hub/Editor/*` |

---

## 2. 任意版本搭配的 3 种配置方法

克隆仓库后，先运行环境自检命令查看当前机器上已安装的所有版本：

```bash
python skill/blender-to-unity/scripts/run_pipeline.py --doctor
```

如果你本机同时装了多个版本（例如 Blender 3.6 + 5.2，或 Unity 2022.3 + Unity 6），可以任选以下方式精确指定搭配：

### 方法 A：使用项目配置文件 `pipeline.config.json`（推荐团队协作）
复制根目录的 [pipeline.config.example.json](../../../pipeline.config.example.json) 为 `pipeline.config.json` 并按需填写：

```json
{
  "blender_exe": "/Applications/Blender 4.2.app/Contents/MacOS/Blender",
  "unity_exe": "/Applications/Unity/Hub/Editor/6000.0.28f1/Unity.app/Contents/MacOS/Unity",
  "blend_file": "./art/hero_prop.blend",
  "output_dir": "./MyUnityGame/Assets/Art/Models/HeroProp",
  "mode": "collections",
  "export_format": "fbx",
  "unity_project": "./MyUnityGame",
  "install_unity_tools": true
}
```
随后一键运行：
```bash
python skill/blender-to-unity/scripts/run_pipeline.py --config pipeline.config.json
```

### 方法 B：环境变量全局固定（适合多项目共用）
- **Windows (PowerShell)**:
  ```powershell
  $env:BLENDER_EXE = "C:\Program Files\Blender Foundation\Blender 4.2\blender.exe"
  $env:UNITY_EXE   = "C:\Program Files\Unity\Hub\Editor\2022.3.45f1\Editor\Unity.exe"
  ```
- **macOS / Linux (bash/zsh)**:
  ```bash
  export BLENDER_EXE="/Applications/Blender.app/Contents/MacOS/Blender"
  export UNITY_EXE="/Applications/Unity/Hub/Editor/6000.0.28f1/Unity.app/Contents/MacOS/Unity"
  ```

### 方法 C：命令行临时覆盖（适合对比测试不同版本）
```bash
python skill/blender-to-unity/scripts/run_pipeline.py \
  --blender-exe "D:/Blender4.2/blender.exe" \
  --unity-exe "D:/Unity6/Editor/Unity.exe" \
  --blend scene.blend \
  --out UnityProject/Assets/Art/Models/Scene \
  --format both
```

---

## 3. 按项目类型选择导出格式与渲染管线

### 导出格式选择 (`--format`)
- **`fbx`（默认）**：Unity 原生零依赖支持，适配所有 Unity 2021 / 2022 / Unity 6 项目。
- **`glb`**：适合安装了 **glTFast (`com.unity.cloud.gltfast`)** 的现代 Unity 项目、WebGL 轻量化项目，或需要同时给 Godot / Three.js / Unreal 复用的资产。
- **`both`**：一次导出同时生成 `.fbx` 与 `.glb`，方便跨引擎共享。

### Unity 渲染管线适配 (Built-in / URP / HDRP)
`UnityBlenderPostprocessor.cs` 会自动兼容三个管线，点击 Unity 菜单 **`Tools → Blender Workflow → Diagnose Environment & Pipeline`** 可随时查看当前识别结果：
- **Built-in RP**：FBX 导入的 Standard 材质直接正常显示。
- **URP**：Unity 2022+ 导入 FBX 时会自动映射至 `Universal Render Pipeline/Lit`。若旧项目出现粉红材质，在 Unity 中点击 `Window → Rendering → Render Pipeline Converter`（勾选 Material Upgrade）一键转换即可。
- **HDRP**：建议使用 `--format glb` + glTFast 或在 Blender 中预先烘焙标准 PBR 贴图（BaseColor / MaskMap / Normal）再导入。

---

## 4. 升级到 Unity 6 时的进阶闭环
当你的项目升级至 **Unity 6 (6000.x)** 并安装 `unity` CLI 与 `com.unity.pipeline` 包后，可在保持 Blender 导出层完全不变的前提下，把第 5 步同步方式升级为实时闭环：
1. Blender 导出 FBX 到 `Assets/Art/Models/`（不变）。
2. 用 `unity command script recompile` 与 `unity command console status` 校验零报错。
3. 用 `unity command editor.playmode start` 进入 Play Mode 进行自动化玩法验证。
