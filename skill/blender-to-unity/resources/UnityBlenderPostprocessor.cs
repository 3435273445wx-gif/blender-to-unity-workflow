using System.IO;
using UnityEditor;
using UnityEngine;
using UnityEngine.Rendering;

namespace BlenderWorkflow
{
    /// <summary>
    /// 通用 Unity 自动导入与 Prefab 装配工具
    /// 兼容范围: Unity 2021.3 LTS / 2022.3 LTS / Unity 6 (6000.x)
    /// 兼容管线: Built-in RP / URP / HDRP（自动识别当前项目渲染管线）
    /// </summary>
    public class UnityBlenderPostprocessor : AssetPostprocessor
    {
        private const string ModelsRoot = "Assets/Art/Models/";
        private const string PrefabsRoot = "Assets/Prefabs/Generated/";

        private bool IsManagedModel()
        {
            return assetPath.Replace("\\", "/").StartsWith(ModelsRoot);
        }

        private void OnPreprocessModel()
        {
            if (!IsManagedModel()) return;

            var importer = assetImporter as ModelImporter;
            if (importer == null) return;

            importer.globalScale = 1.0f;
            importer.useFileScale = true;
            importer.importCameras = false;
            importer.importLights = false;
            importer.importBlendShapes = false;
            importer.generateSecondaryUV = true; // 支持光照贴图烘焙
            importer.materialImportMode = ModelImporterMaterialImportMode.ImportStandard;
            importer.materialLocation = ModelImporterMaterialLocation.InPrefab;

            // 建筑与静态大型网格默认启用碰撞体
            if (assetPath.Contains("Architecture") || assetPath.Contains("SM_"))
            {
                importer.addCollider = true;
            }
        }

        private void OnPostprocessModel(GameObject root)
        {
            if (!IsManagedModel() || root == null) return;

            // 将命名以 _COL 结尾或 COL_ 开头的网格转为不可见的精确碰撞体
            var renderers = root.GetComponentsInChildren<MeshRenderer>(true);
            foreach (var r in renderers)
            {
                if (r.name.EndsWith("_COL") || r.name.StartsWith("COL_"))
                {
                    var go = r.gameObject;
                    if (go.GetComponent<MeshCollider>() == null)
                    {
                        go.AddComponent<MeshCollider>();
                    }
                    Object.DestroyImmediate(r);
                }
            }
        }

        /// <summary>
        /// 跨 Unity 2021/2022/6 安全识别当前项目的渲染管线类型 (Built-in / URP / HDRP)
        /// </summary>
        public static string DetectRenderPipelineName()
        {
#if UNITY_6000_0_OR_NEWER
            RenderPipelineAsset rp = GraphicsSettings.defaultRenderPipeline;
#else
            RenderPipelineAsset rp = GraphicsSettings.renderPipelineAsset;
#endif
            if (rp == null) return "Built-in RP";
            string typeName = rp.GetType().FullName ?? rp.GetType().Name;
            if (typeName.Contains("Universal")) return "URP (Universal Render Pipeline)";
            if (typeName.Contains("HighDefinition") || typeName.Contains("HD")) return "HDRP (High Definition Render Pipeline)";
            return $"Custom SRP ({rp.GetType().Name})";
        }

        [MenuItem("Tools/Blender Workflow/Diagnose Environment & Pipeline")]
        public static void DiagnoseEnvironment()
        {
            string rp = DetectRenderPipelineName();
            bool hasModels = AssetDatabase.IsValidFolder("Assets/Art/Models");
            int modelCount = hasModels ? AssetDatabase.FindAssets("t:Model", new[] { "Assets/Art/Models" }).Length : 0;
            bool hasPrefabs = AssetDatabase.IsValidFolder("Assets/Prefabs/Generated");
            int prefabCount = hasPrefabs ? AssetDatabase.FindAssets("t:Prefab", new[] { "Assets/Prefabs/Generated" }).Length : 0;

            Debug.Log(
                $"[BlenderWorkflow] 环境诊断:\n" +
                $"  - Unity 版本   : {Application.unityVersion}\n" +
                $"  - 渲染管线     : {rp}\n" +
                $"  - 已托管模型数 : {modelCount} ({ModelsRoot})\n" +
                $"  - 已生成Prefab : {prefabCount} ({PrefabsRoot})"
            );
        }

        [MenuItem("Tools/Blender Workflow/Rebuild Prefabs From Models")]
        public static void RebuildAllPrefabs()
        {
            if (!AssetDatabase.IsValidFolder("Assets/Art/Models"))
            {
                Debug.LogWarning("[BlenderWorkflow] 未找到目录 Assets/Art/Models，请先通过 Blender 工作流导出模型。");
                return;
            }

            EnsureFolder("Assets/Prefabs");
            EnsureFolder("Assets/Prefabs/Generated");

            string[] guids = AssetDatabase.FindAssets("t:Model", new[] { "Assets/Art/Models" });
            int count = 0;

            foreach (string guid in guids)
            {
                string modelPath = AssetDatabase.GUIDToAssetPath(guid);
                GameObject modelAsset = AssetDatabase.LoadAssetAtPath<GameObject>(modelPath);
                if (modelAsset == null) continue;

                string relDir = Path.GetDirectoryName(modelPath.Substring(ModelsRoot.Length)) ?? "";
                string targetDir = string.IsNullOrEmpty(relDir)
                    ? PrefabsRoot.TrimEnd('/')
                    : Path.Combine(PrefabsRoot, relDir).Replace("\\", "/");
                EnsureFolder(targetDir);

                string prefabName = Path.GetFileNameWithoutExtension(modelPath) + ".prefab";
                string prefabPath = $"{targetDir}/{prefabName}";

                GameObject instance = (GameObject)PrefabUtility.InstantiatePrefab(modelAsset);
                try
                {
                    if (instance.GetComponentsInChildren<Collider>(true).Length == 0)
                    {
                        foreach (var mf in instance.GetComponentsInChildren<MeshFilter>(true))
                        {
                            if (mf.sharedMesh != null && mf.gameObject.GetComponent<Collider>() == null)
                            {
                                mf.gameObject.AddComponent<BoxCollider>();
                            }
                        }
                    }

                    PrefabUtility.SaveAsPrefabAsset(instance, prefabPath);
                    count++;
                }
                finally
                {
                    Object.DestroyImmediate(instance);
                }
            }

            AssetDatabase.SaveAssets();
            AssetDatabase.Refresh();
            Debug.Log($"[BlenderWorkflow] ({DetectRenderPipelineName()}) 已成功生成/更新 {count} 个 Prefab -> {PrefabsRoot}");
        }

        private static void EnsureFolder(string fullPath)
        {
            string normalized = fullPath.Replace("\\", "/").TrimEnd('/');
            if (AssetDatabase.IsValidFolder(normalized)) return;

            string[] parts = normalized.Split('/');
            string current = parts[0];
            for (int i = 1; i < parts.Length; i++)
            {
                string next = $"{current}/{parts[i]}";
                if (!AssetDatabase.IsValidFolder(next))
                {
                    AssetDatabase.CreateFolder(current, parts[i]);
                }
                current = next;
            }
        }
    }
}
