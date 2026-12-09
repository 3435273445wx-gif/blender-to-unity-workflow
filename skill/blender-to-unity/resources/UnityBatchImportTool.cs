using UnityEditor;
using UnityEngine;

namespace BlenderWorkflow
{
    /// <summary>
    /// 供命令行 Unity -batchmode 调用的资产同步与校验入口。
    /// 示例: Unity.exe -batchmode -nographics -quit -projectPath <path> -executeMethod BlenderWorkflow.BatchImportTool.SyncAndVerify
    /// </summary>
    public static class BatchImportTool
    {
        public static void SyncAndVerify()
        {
            Debug.Log("[BlenderWorkflow] BatchImportTool.SyncAndVerify 开始执行...");
            AssetDatabase.Refresh(ImportAssetOptions.ForceSynchronousImport);
            UnityBlenderPostprocessor.RebuildAllPrefabs();
            Debug.Log("[BlenderWorkflow] 资产刷新与 Prefab 装配完成！");
        }
    }
}
