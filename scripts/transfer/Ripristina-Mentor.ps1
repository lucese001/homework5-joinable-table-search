[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$repoRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../..')).Path
Push-Location -LiteralPath $repoRoot
try {
    $python = Join-Path $repoRoot '.venv/Scripts/python.exe'
    if (!(Test-Path -LiteralPath $python)) { throw 'Prepara la .venv Python 3.12 seguendo docs/LEGGIMI-MENTOR.md.' }
    $env:ELASTIC_PORT = '9220'
    $env:ELASTIC_VERSION = '8.19.0'
    docker compose -f docker-compose.yml -f scripts/transfer/compose.mentor-restore.yml up -d --wait elasticsearch
    if ($LASTEXITCODE -ne 0) { throw 'Avvio Elasticsearch non riuscito.' }
    $url = 'http://127.0.0.1:9220'
    $expected = Get-Content -Raw 'data/processed/transfer/mentor-transfer-snapshot.json' | ConvertFrom-Json
    $state = Invoke-RestMethod "$url/_cat/indices?format=json&h=index,uuid"
    $present = @($state | Where-Object { $_.index -in $expected.indices })
    $checks = @('scripts/transfer/mentor-transfer-verify.py', '--root', $repoRoot)
    if (!$present.Count) {
        $repo = @{type='fs';settings=@{location='/mentor-snapshot';readonly=$true}} | ConvertTo-Json -Compress
        Invoke-RestMethod "$url/_snapshot/mentor_transfer" -Method Put -ContentType 'application/json' -Body $repo | Out-Null
        $saved = (Invoke-RestMethod "$url/_snapshot/mentor_transfer/mentor-full-02").snapshots[0]
        if ($saved.uuid -ne $expected.uuid -or $saved.state -ne 'SUCCESS' -or
                (Compare-Object @($expected.indices | Sort-Object) @($saved.indices | Sort-Object))) {
            throw 'Snapshot differente da quello atteso.'
        }
        $options = @{indices=($expected.indices -join ',');include_global_state=$false} | ConvertTo-Json -Compress
        $restore = Invoke-RestMethod "$url/_snapshot/mentor_transfer/mentor-full-02/_restore?wait_for_completion=true" -Method Post -ContentType 'application/json' -Body $options -TimeoutSec 1200
        if ($restore.snapshot.shards.failed -ne 0 -or $restore.snapshot.shards.successful -ne $expected.indices.Count) {
            throw 'Ripristino Elasticsearch incompleto.'
        }
        $checks += '--bind-restored'
    } elseif ($present.Count -ne $expected.indices.Count) {
        throw 'Sono presenti solo alcuni indici Mentor. Usa una nuova istanza Elasticsearch.'
    }
    & $python @checks
    if ($LASTEXITCODE -ne 0) { throw 'Verifica locale non riuscita.' }
    & .\scripts\data\Start-LexicalExplorer.ps1 -UseRunningElastic -ElasticPort 9220 -OpenBrowser
    if ($LASTEXITCODE -ne 0) { throw 'Avvio Explorer non riuscito.' }
} finally {
    Pop-Location
}
