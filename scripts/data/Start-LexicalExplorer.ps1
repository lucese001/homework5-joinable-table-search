[CmdletBinding()]
param(
    [string]$Python = $env:MENTOR_PYTHON,
    [int]$ElasticPort = 9220,
    [int]$ApiPort = 8511,
    [int]$ExplorerPort = 8503,
    [switch]$UseRunningElastic,
    [switch]$OpenBrowser
)
$ErrorActionPreference = 'Stop'
$workspaceRoot = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
Set-Location -LiteralPath $workspaceRoot
if (-not $Python) { $Python = Join-Path $workspaceRoot '.venv\Scripts\python.exe' }
if (-not (Test-Path -LiteralPath $Python -PathType Leaf)) {
    throw 'Ambiente Python assente: eseguire scripts/Setup-Repo.ps1 o passare -Python <python.exe>.'
}
$root = 'data/processed/lexical'
$env:ELASTIC_PORT = "$ElasticPort"
$env:MENTOR_ELASTIC_URL = "http://127.0.0.1:$ElasticPort"
$env:MENTOR_EXPLORER_API = "http://127.0.0.1:$ApiPort"
$env:MENTOR_LEXICAL_ROOT = $root

function Wait-Endpoint {
    param([string]$Uri, [System.Diagnostics.Process]$Process)
    for ($i = 0; $i -lt 60; $i++) {
        if ($Process -and $Process.HasExited) { throw "Processo terminato prima di rispondere a $Uri" }
        try { return (Invoke-RestMethod -Uri $Uri -TimeoutSec 2) }
        catch { Start-Sleep -Seconds 1 }
    }
    throw "Nessuna risposta da $Uri"
}

if (-not $UseRunningElastic) {
    & docker compose up -d elasticsearch
    if ($LASTEXITCODE -ne 0) { throw 'Avvio Elasticsearch fallito.' }
}
$null = Wait-Endpoint "$env:MENTOR_ELASTIC_URL/"
# Activate only the retained generation, validating its Parquet/index identities.
& $Python -m src.lexical --root $root --url $env:MENTOR_ELASTIC_URL activate analisi-full-02
if ($LASTEXITCODE -ne 0) { throw 'Verifica o attivazione di analisi-full-02 fallita.' }
New-Item -ItemType Directory -Force -Path "$root/logs" | Out-Null
try { $state = Invoke-RestMethod -Uri "$env:MENTOR_EXPLORER_API/status" -TimeoutSec 2 }
catch {
    $service = Start-Process $Python -ArgumentList "-m uvicorn src.lexical.api:app --factory --host 127.0.0.1 --port $ApiPort" `
        -WorkingDirectory $workspaceRoot -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput "$root/logs/api.out.log" -RedirectStandardError "$root/logs/api.err.log"
    $state = Wait-Endpoint "$env:MENTOR_EXPLORER_API/status" $service
}
if ($state.snapshot -ne 'analisi-full-02') { throw 'API gia avviata su uno snapshot diverso: riavviare il relativo processo.' }
try { $null = Invoke-RestMethod -Uri "http://127.0.0.1:$ExplorerPort/_stcore/health" -TimeoutSec 2 }
catch {
    $ui = Start-Process $Python -ArgumentList "-m streamlit run demo/lexical_explorer.py --server.address 127.0.0.1 --server.port $ExplorerPort --server.headless true" `
        -WorkingDirectory $workspaceRoot -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput "$root/logs/ui.out.log" -RedirectStandardError "$root/logs/ui.err.log"
    $null = Wait-Endpoint "http://127.0.0.1:$ExplorerPort/_stcore/health" $ui
}
Write-Host "Explorer http://127.0.0.1:$ExplorerPort"
Write-Host "API $env:MENTOR_EXPLORER_API/status"
if ($OpenBrowser) { Start-Process "http://127.0.0.1:$ExplorerPort" }
