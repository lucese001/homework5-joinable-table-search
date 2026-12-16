[CmdletBinding()]
param(
    [string]$Generation = 'mentor-full-02',
    [string]$Root,
    [string]$EmbeddingWorkDir,
    [switch]$Disable
)

$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$arguments = @('-m', 'src.clustering.build_hierarchy', $Generation)
if ($Root) {
    $arguments += @('--root', (Resolve-Path -LiteralPath $Root).Path)
}
if ($EmbeddingWorkDir) {
    $arguments += @('--embedding-work-dir', (Resolve-Path -LiteralPath $EmbeddingWorkDir).Path)
}
if ($Disable) {
    $arguments += '--disable'
}
Push-Location -LiteralPath $repo
try {
    & (Join-Path $repo '.venv/Scripts/python.exe') @arguments
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}
