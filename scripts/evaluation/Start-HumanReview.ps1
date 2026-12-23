param(
    [ValidateRange(1, 65535)][int]$Port = 8504,
    [string]$Queue = 'results/validation/local/evaluation/m7-audit-twenty-20261219/queue.sqlite',
    [switch]$OpenBrowser
)

$ErrorActionPreference = 'Stop'
$taskRoot = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$pythonPath = Join-Path $taskRoot '.venv/Scripts/python.exe'
$queueRelative = $Queue
$queuePath = Join-Path $taskRoot $queueRelative
$appUrl = "http://127.0.0.1:$Port"

if (-not (Test-Path -LiteralPath $pythonPath -PathType Leaf)) {
    throw 'Ambiente Python assente: eseguire il setup della repository.'
}
if (-not (Test-Path -LiteralPath $queuePath -PathType Leaf)) {
    throw 'Coda assente: preparare o ripristinare il database locale prima di avviare la valutazione.'
}

$listeners = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
if ($listeners.Count) {
    foreach ($listener in $listeners) {
        $serverProcess = Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)"
        $commandLine = ([string]$serverProcess.CommandLine).Replace('\', '/')
        if ($commandLine -notmatch 'demo\.human_review' -or
            (-not $commandLine.Contains($queueRelative) -and
             -not $commandLine.Contains($queuePath.Replace('\', '/')))) {
            throw "Porta $Port occupata da un altro servizio. Nessun processo e' stato arrestato."
        }
    }
} else {
    $logRoot = Join-Path $taskRoot 'results/validation/local/evaluation'
    $logPrefix = "human-review-$Port"
    $serverArguments = @('-X', 'utf8', '-m', 'demo.human_review', '--queue', $queueRelative, '--port', "$Port")
    Start-Process -FilePath $pythonPath -ArgumentList $serverArguments -WorkingDirectory $taskRoot `
        -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logRoot "$logPrefix.stdout.log") `
        -RedirectStandardError (Join-Path $logRoot "$logPrefix.stderr.log") | Out-Null
}

$ready = $false
for ($attempt = 0; $attempt -lt 30; $attempt++) {
    try {
        $response = Invoke-WebRequest -Uri $appUrl -UseBasicParsing -TimeoutSec 2
        if ($response.StatusCode -eq 200) { $ready = $true; break }
    } catch { Start-Sleep -Milliseconds 500 }
}
if (-not $ready) {
    throw "Interfaccia non pronta. Controllare results/validation/local/evaluation/human-review-$Port.stderr.log."
}

Write-Host "Valutazione umana pronta: $appUrl"
Write-Host 'La coda esistente e i voti salvati vengono conservati.'
if ($OpenBrowser) { Start-Process $appUrl }
