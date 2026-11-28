param(
    [ValidateSet('core', 'enrich', 'market')][string]$Stage = 'enrich',
    [Parameter(Mandatory=$true)][string]$RunId,
    [int]$Limit = 0,
    [string]$Python = 'D:\vietjobs_env\Scripts\python.exe',
    [string]$JavaHome = 'C:\Program Files\Java\jdk-17.0.19',
    [string]$RefreshLocations = ''
)
$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if ($RunId -notmatch '^[a-zA-Z0-9_-]+$' -or $Limit -lt 0) {
    throw 'RunId must contain letters, numbers, underscore or dash; Limit must be nonnegative.'
}
if ($Stage -eq 'market' -and $Limit -gt 0) { throw 'Market aggregates require the full validated source; Limit is not supported.' }
$outputPath = Join-Path $projectRoot "DATA_/tinix/data/raw/tinix_normalized/$RunId"
if (Test-Path -LiteralPath $outputPath) { throw 'Output exists; choose a new RunId.' }
$scratchPath = Join-Path $projectRoot "build/spark-temp/$RunId"
$logDirectory = Join-Path $projectRoot 'build/tinix-normalization'
New-Item -ItemType Directory -Force -Path $scratchPath, $logDirectory | Out-Null
$variables = @{
    JAVA_HOME=$JavaHome; PYSPARK_PYTHON=$Python; PYSPARK_DRIVER_PYTHON=$Python;
    PYSPARK_SUBMIT_ARGS='--driver-memory 2g pyspark-shell'; SPARK_LOCAL_IP='127.0.0.1';
    PYTHONPATH=$projectRoot; SPARK_LOCAL_DIRS=$scratchPath; TEMP=$scratchPath; TMP=$scratchPath
}
$previous = @{}
foreach ($name in $variables.Keys) {
    $previous[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
    [Environment]::SetEnvironmentVariable($name, $variables[$name], 'Process')
}
Push-Location $projectRoot
try {
    $moduleName = switch ($Stage) { 'core' { 'pipelines.tinix.normalize' } 'enrich' { 'pipelines.tinix.enrich' } 'market' { 'pipelines.tinix.market' } }
    $arguments = @('-u', '-m', $moduleName, '--scratch', $scratchPath, '--output', $outputPath)
    if ($Limit -gt 0) { $arguments += @('--limit', $Limit) }
    if ($RefreshLocations) {
        if ($Stage -ne 'enrich') { throw 'RefreshLocations requires Stage enrich.' }
        $arguments += @('--refresh-locations', $RefreshLocations)
    }
    $logPath = Join-Path $logDirectory "$RunId.log"
    Write-Host "Running $Stage. Output: $outputPath. Log: $logPath"
    # PowerShell 5 treats native stderr warnings as error records: log them without aborting.
    $ErrorActionPreference = 'Continue'
    & $Python @arguments > $logPath 2>&1
    $processCode = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    if ($processCode -ne 0) { throw "Spark failed with exit $processCode. Read $logPath" }
    if ($Stage -ne 'market') {
        & $Python -m pipelines.tinix.verify $outputPath
        if ($LASTEXITCODE -ne 0) { throw 'Output verification failed.' }
    }
} finally {
    Pop-Location
    foreach ($name in $previous.Keys) {
        [Environment]::SetEnvironmentVariable($name, $previous[$name], 'Process')
    }
}
