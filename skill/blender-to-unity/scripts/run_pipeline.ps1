<#
.SYNOPSIS
    一键运行 Blender -> Unity 游戏资产导出与校验流水线（通用跨环境版）
.DESCRIPTION
    1. 自动探测 Blender 可执行文件（支持参数、环境变量 BLENDER_EXE、PATH 或常见安装路径）
    2. 后台执行 blender_export_unity.py 导出 Unity 标准 FBX/GLB、贴图与 asset_report.json
    3. （可选）将自动化导入 C# 脚本同步到目标 Unity 项目的 Assets/Editor/BlenderWorkflow/
    4. （可选）当 Unity Editor 未打开时，触发 Unity Batchmode 无头刷新与 Prefab 装配校验
#>

param(
    [Parameter(Mandatory = $true)]
    [string]$BlendFile,

    [Parameter(Mandatory = $true)]
    [string]$OutputDir,

    [ValidateSet("single", "collections")]
    [string]$Mode = "collections",

    [string]$AssetName = "",
    [switch]$ExportGlb,
    [switch]$Preview,
    [int]$TriBudget = 25000,

    [string]$UnityProjectPath = "",
    [switch]$InstallUnityEditorTools,
    [switch]$RunUnityBatch,

    [string]$BlenderExe = "",
    [string]$UnityExe = ""
)

$ErrorActionPreference = "Stop"

function Resolve-BlenderExe([string]$ExplicitPath) {
    if ($ExplicitPath -and (Test-Path $ExplicitPath)) { return $ExplicitPath }
    if ($env:BLENDER_EXE -and (Test-Path $env:BLENDER_EXE)) { return $env:BLENDER_EXE }
    $cmd = Get-Command blender -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    $candidates = Get-ChildItem "C:\Program Files\Blender Foundation\Blender*\blender.exe", "D:\blender.exe" -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending
    if ($candidates) { return $candidates[0].FullName }
    throw "未找到 blender.exe。请将其加入 PATH、设置环境变量 BLENDER_EXE，或通过 -BlenderExe 参数指定路径。"
}

function Resolve-UnityExe([string]$ExplicitPath) {
    if ($ExplicitPath -and (Test-Path $ExplicitPath)) { return $ExplicitPath }
    if ($env:UNITY_EXE -and (Test-Path $env:UNITY_EXE)) { return $env:UNITY_EXE }
    $candidates = Get-ChildItem "C:\Program Files\Unity\Hub\Editor\*\Editor\Unity.exe", "D:\*\Editor\Unity.exe" -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending
    if ($candidates) { return $candidates[0].FullName }
    throw "未找到 Unity.exe。请设置环境变量 UNITY_EXE，或通过 -UnityExe 参数指定路径。"
}

$SkillRoot = Split-Path -Parent $PSScriptRoot
$ExportPy = Join-Path $PSScriptRoot "blender_export_unity.py"
$ResourcesDir = Join-Path $SkillRoot "resources"

$ResolvedBlender = Resolve-BlenderExe $BlenderExe
if (-not (Test-Path $BlendFile)) {
    throw "未找到输入 .blend 文件: $BlendFile"
}

$blenderArgs = @(
    "--background",
    "--python", $ExportPy,
    "--",
    "--input", $BlendFile,
    "--output-dir", $OutputDir,
    "--mode", $Mode,
    "--tri-budget", $TriBudget.ToString()
)
if ($AssetName) { $blenderArgs += @("--name", $AssetName) }
if ($ExportGlb) { $blenderArgs += "--export-glb" }
if ($Preview)   { $blenderArgs += "--preview" }

Write-Host "[1/3] 正在调用 Blender ($ResolvedBlender) 导出 Unity 资产..." -ForegroundColor Cyan
& $ResolvedBlender @blenderArgs
if ($LASTEXITCODE -ne 0) {
    throw "Blender 导出失败，退出码: $LASTEXITCODE"
}

$reportPath = Join-Path $OutputDir "asset_report.json"
if (Test-Path $reportPath) {
    $report = Get-Content $reportPath -Raw -Encoding UTF8 | ConvertFrom-Json
    Write-Host "[2/3] 导出质检报告:" -ForegroundColor Green
    Write-Host "  - 状态: $($report.status)"
    Write-Host "  - 模块数: $($report.exports.Count) | 总三角面: $($report.total_triangles)"
    Write-Host "  - 提取贴图: $($report.extracted_textures -join ', ')"
    foreach ($item in $report.exports) {
        $b = $item.bounds_meters_xyz -join " x "
        Write-Host ("  * {0} ({1} KB) | {2} meshes | {3} tris | 尺寸(m): {4}" -f $item.fbx_file, $item.fbx_size_kb, $item.mesh_count, $item.triangles, $b)
    }
    if ($report.warnings.Count -gt 0) {
        Write-Host "  [WARN] 质检提示:" -ForegroundColor Yellow
        foreach ($w in $report.warnings) {
            Write-Host "    - $w" -ForegroundColor Yellow
        }
    }
}

if ($UnityProjectPath -and $InstallUnityEditorTools) {
    $editorDir = Join-Path $UnityProjectPath "Assets\Editor\BlenderWorkflow"
    New-Item -ItemType Directory -Path $editorDir -Force | Out-Null
    Copy-Item (Join-Path $ResourcesDir "UnityBlenderPostprocessor.cs") $editorDir -Force
    Copy-Item (Join-Path $ResourcesDir "UnityBatchImportTool.cs") $editorDir -Force
    Write-Host "[3/3] 已将 Unity 自动导入脚本同步至: $editorDir" -ForegroundColor Green
}

if ($UnityProjectPath -and $RunUnityBatch) {
    $ResolvedUnity = Resolve-UnityExe $UnityExe
    $lockFile = Join-Path $UnityProjectPath "Temp\UnityLockfile"
    if (Test-Path $lockFile) {
        Write-Host "[INFO] 检测到 Unity Editor 正在打开该项目，跳过 Batchmode；切回 Unity 窗口即可自动热刷新资产。" -ForegroundColor Yellow
    } else {
        $logFile = Join-Path $OutputDir "unity_batch_import.log"
        Write-Host "[3/3] 正在启动 Unity Batchmode ($ResolvedUnity) 自动刷新与 Prefab 装配..." -ForegroundColor Cyan
        & $ResolvedUnity -batchmode -nographics -quit -projectPath $UnityProjectPath -executeMethod "BlenderWorkflow.BatchImportTool.SyncAndVerify" -logFile $logFile
        if ($LASTEXITCODE -ne 0) {
            throw "Unity Batchmode 同步失败 (退出码 $LASTEXITCODE)，请查看日志: $logFile"
        }
        Write-Host "[OK] Unity Batchmode 同步与校验完成！日志: $logFile" -ForegroundColor Green
    }
}
