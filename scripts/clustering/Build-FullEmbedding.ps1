[CmdletBinding()]
param(
    [string]$Generation = 'mentor-full-02',
    [string]$Root,
    [string]$EmbeddingWorkDir,
    [ValidateRange(1, 2147483647)]
    [int]$PilotSize
)

$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$arguments = @('-m', 'src.clustering.full', $Generation, '--view', 'embedding')
if ($Root) {
    $arguments += @('--root', (Resolve-Path -LiteralPath $Root).Path)
}
if ($EmbeddingWorkDir) {
    $arguments += @('--embedding-work-dir', (Resolve-Path -LiteralPath $EmbeddingWorkDir).Path)
}
if ($PilotSize) {
    $arguments += @('--pilot-size', $PilotSize)
}
Push-Location -LiteralPath $repo
try {
    & (Join-Path $repo '.venv/Scripts/python.exe') @arguments
    exit $LASTEXITCODE
}
finally {
    Pop-Location
}
