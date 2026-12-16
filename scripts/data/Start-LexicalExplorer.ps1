[CmdletBinding()]
param(
    [string]$Generation,
    [ValidateSet('fixture', 'sample', 'full')][string]$Scope = 'fixture',
    [string]$Source,
    [string]$RawSha256,
    [string]$Archive,
    [string]$ArchiveSha256,
    [string]$Selection,
    [long]$ReserveBytes = 0,
    [string]$Root = 'data/processed/lexical',
    [string]$Rollback,
    [ValidateRange(1, 65535)][int]$ElasticPort = 9200,
    [ValidateRange(1, 65535)][int]$ApiPort = 8511,
    [ValidateRange(1, 65535)][int]$ExplorerPort = 8503,
    [switch]$UseRunningElastic,
    [switch]$Audit,
    [switch]$BuildOnly,
    [switch]$Rebuild,
    [switch]$OpenBrowser
)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path (Split-Path $PSScriptRoot -Parent) -Parent)
$python = Join-Path (Get-Location) '.venv\Scripts\python.exe'
$root = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Root)
$phase = 'prerequisiti'
$env:ELASTIC_PORT = "$ElasticPort"
$env:MENTOR_ELASTIC_URL = "http://127.0.0.1:$ElasticPort"
$env:MENTOR_EXPLORER_API = "http://127.0.0.1:$ApiPort"
$env:MENTOR_LEXICAL_ROOT = $root

function Invoke-Checked {
    param([string]$Program, [string[]]$Arguments)
    $null = Get-Command $Program -ErrorAction Stop
    # Windows PowerShell wraps redirected native stderr as non-terminating errors.
    $ErrorActionPreference = 'Continue'
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program terminato con codice $LASTEXITCODE" }
}

function Wait-Endpoint {
    param([string]$Uri, [System.Diagnostics.Process]$Process, [scriptblock]$Ready = { $true })
    for ($i = 0; $i -lt 60; $i++) {
        if ($Process -and $Process.HasExited) { throw "Processo terminato prima di rispondere a $Uri" }
        try {
            $response = Invoke-RestMethod -Uri $Uri -TimeoutSec 3
            if (& $Ready $response) { return $response }
        }
        catch {}
        Start-Sleep -Seconds 1
    }
    throw "Nessuna risposta da $Uri"
}

function Start-ExplorerService {
    param([int]$Port, [hashtable]$Expected, [string]$Arguments,
          [string]$OwnedCommand, [string]$LogName)
    $uri = "http://127.0.0.1:$Port/health"
    $matchesConfig = {
        param($response)
        if (-not $response) { return $false }
        foreach ($key in $Expected.Keys) {
            if ($response.$key -ne $Expected[$key]) { return $false }
        }
        return $true
    }
    $running = $null
    try { $running = Invoke-RestMethod -Uri $uri -TimeoutSec 2 } catch {}
    if (& $matchesConfig $running) { return }

    $listeners = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
    foreach ($listener in ($listeners | Sort-Object OwningProcess -Unique)) {
        $process = Get-CimInstance Win32_Process -Filter "ProcessId = $($listener.OwningProcess)"
        $parent = if ($process) { Get-CimInstance Win32_Process -Filter "ProcessId = $($process.ParentProcessId)" }
        if ($process.CommandLine -notmatch $OwnedCommand -or
            ($process.ExecutablePath -ine $python -and
             ($parent.ExecutablePath -ine $python -or $parent.CommandLine -notmatch $OwnedCommand))) {
            throw "La porta $Port è occupata da un altro servizio. Indicare una porta libera."
        }
        Stop-Process -Id $process.ProcessId
        Wait-Process -Id $process.ProcessId -Timeout 8 -ErrorAction SilentlyContinue
    }
    $service = Start-Process $python -ArgumentList $Arguments -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput "$root/logs/$LogName.out.log" -RedirectStandardError "$root/logs/$LogName.err.log"
    $null = Wait-Endpoint $uri $service $matchesConfig
}

$fullLock = $null
$buildPhase = $false
try {
    if ($ElasticPort -eq $ApiPort -or $ApiPort -eq $ExplorerPort -or $ElasticPort -eq $ExplorerPort) {
        throw 'Usare porte distinte per Elasticsearch, API ed Explorer.'
    }
    $prepare = $Generation -or $BuildOnly -or $Rebuild -or $PSBoundParameters.ContainsKey('Scope')
    if (-not $prepare -and ($Source -or $Archive -or $Selection)) { throw 'Indicare anche -Scope o -Generation.' }
    if ($prepare -and $Rollback) { throw 'Usare -Rollback <GENERAZIONE> come operazione separata.' }
    if ($Generation -and $Generation -cnotmatch '^[a-z0-9][a-z0-9-]{0,62}$') {
        throw 'Usare un nome di generazione minuscolo con cifre o trattini.'
    }
    if ($Rebuild -and $Generation -and (Test-Path -LiteralPath (Join-Path $root $Generation))) {
        throw 'Per una rigenerazione indicare un nome di generazione nuovo.'
    }
    $inventory = $null
    if ($prepare) {
        if ($Scope -eq 'full') {
            if (-not $PSBoundParameters.ContainsKey('ReserveBytes')) {
                $config = Get-Content -LiteralPath 'config/lexical-full.json' -Raw | ConvertFrom-Json
                $ReserveBytes = [long]$config.reserve_bytes
            }
            if ($ReserveBytes -le 0) { throw 'Indicare una riserva disco positiva per il full.' }
            if (-not $RawSha256) {
                $inventory = Get-Content -LiteralPath 'results/statistics/discovery-full.json' -Raw | ConvertFrom-Json
                if (-not $inventory.scan.complete_scan) { throw 'Serve un inventario verificato del corpus full.' }
                $RawSha256 = $inventory.scan.source_sha256
            }
            if (-not $Source) { $Source = 'data/raw/tables.json' }
        }
        elseif ($Scope -eq 'sample') {
            if (-not $Source -or -not $Selection) { throw 'Per il campione indicare -Source e -Selection.' }
        }
        elseif (-not $Source) {
            if ($Archive) { throw "Indicare -Source per estrarre l'archivio della fixture in un file locale." }
            $Source = 'data/synthetic/v2_tables.jsonl'
        }
        if (($Scope -ne 'fixture' -or $Archive -or $RawSha256) -and $RawSha256 -notmatch '^[0-9a-f]{64}$') {
            throw 'Indicare -RawSha256 con lo SHA-256 atteso del raw.'
        }
        if ($Archive -and $ArchiveSha256 -notmatch '^[0-9a-f]{64}$') {
            throw "Indicare -ArchiveSha256 con lo SHA-256 atteso dell'archivio."
        }
        if ($RawSha256) { $RawSha256 = $RawSha256.ToLowerInvariant() }
        if ($ArchiveSha256) { $ArchiveSha256 = $ArchiveSha256.ToLowerInvariant() }
    }
    if ($ReserveBytes -lt 0) { throw 'Indicare una riserva disco non negativa.' }
    if (-not (Test-Path -LiteralPath $python)) {
        & (Join-Path (Split-Path $PSScriptRoot -Parent) 'Setup-Repo.ps1')
    }
    Invoke-Checked $python @('-c', "import sys, duckdb, pyarrow, elasticsearch, httpx, starlette, uvicorn; assert sys.version_info[:2] == (3, 12)")
    $phase = 'avvio Elasticsearch'
    try {
        Write-Host "Elasticsearch: $env:MENTOR_ELASTIC_URL"
        if (-not $UseRunningElastic) { Invoke-Checked docker @('compose', 'up', '-d', 'elasticsearch') }
        if ($prepare -or $Rollback) {
            $elastic = Wait-Endpoint "$env:MENTOR_ELASTIC_URL/"
            if ($elastic.version.number -notlike '8.19.*') { throw 'Serve Elasticsearch 8.19.x.' }
            $cluster = "$env:MENTOR_ELASTIC_URL/_cluster/health?wait_for_status=yellow&timeout=2s"
            $null = Wait-Endpoint $cluster -Ready { param($value) -not $value.timed_out -and $value.status -in @('yellow', 'green') }
        }
    }
    catch {
        if ($prepare -or $Rollback) { throw }
        Write-Warning 'Elasticsearch indisponibile. Explorer può aprire il catalogo attivo.'
    }
    $base = @('-m', 'src.lexical', '--root', $root, '--url', $env:MENTOR_ELASTIC_URL, '--progress')

    if ($Rollback) {
        $phase = 'Verifica e ripristino generazione'
        Invoke-Checked $python ($base + @('rollback', $Rollback))
    }

    $inputOptions = @()
    if ($RawSha256) { $inputOptions += @('--sha256', $RawSha256) }
    if ($Selection) { $inputOptions += @('--selection', $Selection) }
    if ($Audit) { $inputOptions += '--audit' }
    if ($prepare -and -not $BuildOnly -and -not $Rebuild) {
        $phase = 'Verifica della generazione attiva'
        $check = $base + @('reuse-active', $Source, '--scope', $Scope) + $inputOptions
        if ($Generation) { $check += @('--generation', $Generation) }
        $reuse = Invoke-Checked $python $check | Out-String | ConvertFrom-Json
        if ($reuse.reusable) {
            Write-Host "Riutilizzo generazione verificata: $($reuse.generation)"
            $prepare = $false
        }
    }
    if ($prepare) {
        $phase = 'Preparazione input e spazio'
        if (-not $Archive -and -not (Test-Path -LiteralPath $Source -PathType Leaf)) {
            throw "File raw mancante: collocare il corpus in $Source oppure fornire un archivio locale con -Archive."
        }
        if ($inventory -and -not $Archive -and (Get-Item -LiteralPath $Source).Length -ne $inventory.scan.scanned_bytes) {
            throw "Dimensione di $Source diversa da quella del corpus full nell'inventario."
        }
        if (-not $Generation -and $Scope -eq 'full') {
            $directory = New-Item -ItemType Directory -Force -Path $root
            $lockPath = Join-Path $directory.FullName '.full-build.lock'
            try { $fullLock = [System.IO.File]::Open($lockPath, 'OpenOrCreate', 'ReadWrite', 'None') }
            catch [System.IO.IOException] { throw "È già in corso una build full in $root." }
            $number = 0L
            foreach ($entry in Get-ChildItem -LiteralPath $root -Force) {
                if ($entry.Name -match '^mentor-full-(\d+)$') { $number = [Math]::Max($number, [long]$Matches[1]) }
            }
            $Generation = 'mentor-full-{0:D2}' -f ($number + 1)
        }
        elseif (-not $Generation) {
            if ($Rebuild) { throw 'Indicare -Generation con un nome nuovo per la rigenerazione.' }
            $Generation = "lessicale-$Scope"
        }
        Write-Host "Generazione: $Generation. Riserva disco: $ReserveBytes byte."
        if ($Archive -and -not (Test-Path -LiteralPath (Join-Path $root "$Generation/manifest.json"))) {
            $phase = 'verifica ed estrazione archivio'
            Invoke-Checked $python ($base + @('extract', $Archive, $Source, '--archive-sha256', $ArchiveSha256,
                                               '--sha256', $RawSha256, '--reserve-bytes', "$ReserveBytes"))
        }
        $phase = 'Elaborazione raw e verifica Parquet'
        $buildPhase = $true
        $arguments = $base + @('build', $Generation, $Source, '--scope', $Scope, '--reserve-bytes', "$ReserveBytes") + $inputOptions
        Invoke-Checked $python $arguments
        $phase = 'Indicizzazione e verifica Elasticsearch'
        Invoke-Checked $python ($base + @('index', $Generation))
        $phase = 'Grafo dei metadati'
        Invoke-Checked $python ($base + @('build-kg', $Generation, '--reuse'))
        $buildPhase = $false
        if ($BuildOnly) {
            Write-Host "Generazione verificata e pronta per l'attivazione: $root/$Generation"
            return
        }
        $phase = 'Attivazione generazione'
        Invoke-Checked $python ($base + @('activate', $Generation, '--require-graph'))
    }

    $phase = 'Avvio API ed Explorer'
    New-Item -ItemType Directory -Force -Path "$root/logs" | Out-Null
    $api = @{
        Port = $ApiPort; LogName = "api-$ApiPort"
        Expected = @{ service_version = 12; root = $root; elastic_url = $env:MENTOR_ELASTIC_URL }
        Arguments = "-m uvicorn src.lexical.api:app --factory --host 127.0.0.1 --port $ApiPort"
        OwnedCommand = "uvicorn\s+src\.lexical\.api:app\s.*--port\s+$ApiPort(?:\s|$)"
    }
    $explorer = @{
        Port = $ExplorerPort; LogName = "ui-$ExplorerPort"
        Expected = @{ explorer_version = 11; api_url = $env:MENTOR_EXPLORER_API }
        Arguments = "-m uvicorn demo.web:app --factory --host 127.0.0.1 --port $ExplorerPort"
        OwnedCommand = "(?:uvicorn\s+demo\.web:app\s.*--port|streamlit\s+run\s+demo/explorer\.py\s.*--server\.port)\s+$ExplorerPort(?:\s|$)"
    }
    Start-ExplorerService @api
    Start-ExplorerService @explorer
    $state = Wait-Endpoint "$env:MENTOR_EXPLORER_API/status"
    Write-Host "Explorer http://127.0.0.1:$ExplorerPort"
    Write-Host "API $env:MENTOR_EXPLORER_API/status"
    $state | ConvertTo-Json -Depth 5
    if ($OpenBrowser) {
        Start-Process "http://127.0.0.1:$ExplorerPort"
    }
}
catch {
    $hint = if ($buildPhase) { " Prima di riprovare, verifica lo spazio e usa un nuovo nome se la build $Generation è incompleta." }
    throw "Fase $phase. $($_.Exception.Message)$hint"
}
finally {
    if ($null -ne $fullLock) { $fullLock.Dispose() }
}
