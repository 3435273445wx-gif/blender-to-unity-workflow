# Blender → Unity 游戏资产建模与命名规范

为了让 Blender 产出的 3D 模型无缝进入 Unity 并直接用于游戏开发，建模脚本应遵循以下统一标准：

## 1. 单位与坐标系
- **尺寸基准**：`1 Blender Unit = 1 米 = 1 Unity Unit`。
  - 常见人因参考：标准角色高 `1.70~1.80m`、门洞 `0.90m × 2.10m`、桌子高 `0.75m`、椅子座高 `0.45m`、单层层高 `2.70~3.00m`。
- **正方向**：在 Blender 中，模型正面向 **`-Y`**（导出脚本使用 `axis_forward='-Z', axis_up='Y'` 并烘焙空间变换后，模型在 Unity 中会自动面向 **`+Z`** 前方）。
- **缩放归零**：所有物体在导出前应保持正缩放，避免负缩放导致 Unity 法线翻转（导出脚本会自动检测并提醒）。

## 2. 命名规范（与 Unity 自动导入器联动）
使用前缀/后缀明确资产用途，Unity 的 `UnityBlenderPostprocessor.cs` 会按命名自动挂载组件：

| 命名规则 | 含义 | Unity 自动处理行为 |
| :--- | :--- | :--- |
| `SM_<Name>` | Static Mesh（静态建筑/大件家具） | 默认标记为可烘焙静态物体参考 |
| `PROP_<Name>` | 可交互或独立小道具 | 保留完整层级，便于挂交互脚本 |
| `CHAR_<Name>` | 角色/生物网格 | 保留骨架或独立枢轴 |
| `<Name>_COL` | 自定义不可见碰撞体代理网格 | 自动挂载 `MeshCollider` 并移除 `MeshRenderer` |
| `08_Lighting_And_Cameras` | Blender 预览灯光与摄像机集合 | 导出脚本默认自动跳过，不带入 Unity |

## 3. 多边形（三角面）预算建议
- **微型道具**（杯子、书、鼠标、钥匙）：`200 ~ 1,500 tris`
- **中型家具 / 交互件**（书桌、椅子、宝箱、台灯）：`1,500 ~ 8,000 tris`
- **大型场景模块 / 角色**：`8,000 ~ 25,000 tris`
- **Bevel 倒角控制**：游戏资产的 `Bevel` 修改器建议 `segments = 1~2`（建筑/近景主角最多 `3`），避免在大量重复小零件（如 70 颗键盘键帽、几十本书）上堆高细分导致面数暴涨。

## 4. 材质与贴图衔接策略（Blender → Unity 核心要点）
Unity **不能**直接读取 Blender 的程序化节点树（Noise / Wave / Mix / ColorRamp）。制作游戏资产时推荐采用以下 3 种策略之一：
1. **风格化 / Low-Poly 色彩方案（最快最稳）**：
   - 使用干净的 `Principled BSDF` 纯色（Base Color + Roughness + Metallic），或统一映射一张 **Color Palette Atlas** 色板纹理，导入 Unity 后材质直接还原度极高、Draw Call 极低。
2. **自定义像素贴图 / 图片纹理（如屏幕 UI、海报、地板贴图）**：
   - 直接连接到 `Principled BSDF -> Base Color` 的 `ShaderNodeTexImage` 节点，并执行 `img.pack()`；导出脚本会自动把贴图解包到 `Textures/` 目录并随 FBX 一起带入 Unity。
3. **复杂程序化材质烘焙（写实 PBR 需求）**：
   - 若使用了复杂程序化木纹/布艺，在导出前先进行 UV 展开并用 Cycles 烘焙出 `BaseColor.png`、`Roughness.png`、`Normal.png` 再连到 Image Texture 节点导出。
