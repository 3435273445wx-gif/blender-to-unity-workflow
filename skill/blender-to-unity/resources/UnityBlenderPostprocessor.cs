using System.IO;
using UnityEditor;
using UnityEngine;

namespace BlenderWorkflow
{
    /// <summary>
    /// 自动监听 Assets/Art/Models/ 目录下由 Blender 导出的 FBX/GLB 资产：
    /// 1. 统一米制缩放、禁用 Blender 测试摄像机与灯光，开启光照贴图 UV 生成。
    /// 2. 自动识别命名以 _COL 结尾的网格，转为不可见的 MeshCollider 碰撞代理。
    /// 3. 提供菜单一键将模型批量装配为 Prefab（保存至 Assets/Prefabs/Generated/）。
    /// 兼容 Unity 2022.3 LTS（Built-in & URP 双管线）。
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
            importer.generateSecondaryUV = true; // 便于 Unity 光照烘焙 (Lightmapping)
            importer.materialImportMode = ModelImporterMaterialImportMode.ImportStandard;
            importer.materialLocation = ModelImporterMaterialLocation.InPrefab;

            // 静态建筑类目录自动生成默认碰撞体
            if (assetPath.Contains("Architecture") || assetPath.Contains("SM_"))
            {
                importer.addCollider = true;
            }
        }

        private void OnPostprocessModel(GameObject root)
        {
            if (!IsManagedModel() || root == null) return;

            // 遍历所有子网格，自动把 *_COL 命名对象转换为隐藏碰撞体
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

        [MenuItem("Tools/Blender Workflow/Rebuild Prefabs From Models")]
        public static void RebuildAllPrefabs()
        {
            if (!AssetDatabase.IsValidFolder("Assets/Art/Models"))
            {
                Debug.LogWarning("[BlenderWorkflow] 未找到目录 Assets/Art/Models");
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
                    // 为静态场景或家具根物体提供统一的盒碰撞兜底（仅当内部无任何碰撞体且非建筑细分层时）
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
            Debug.Log($"[BlenderWorkflow] 已成功生成/更新 {count} 个 Prefab -> {PrefabsRoot}");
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
