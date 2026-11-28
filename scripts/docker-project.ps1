param(
    [ValidateSet('Status','Start','Containers','Logs')][string]$Action='Status',
    [ValidateSet('backend','frontend','arangodb')][string]$Service='backend'
)
$ErrorActionPreference='Stop'
$projectRoot=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$driveLetter=$projectRoot.Substring(0,1).ToLowerInvariant()
$linuxScript='/mnt/host/'+$driveLetter+'/'+$projectRoot.Substring(3).Replace('\','/')+'/scripts/docker-project-engine.sh'
function Engine([string[]]$DockerArguments) {
    & wsl.exe -d docker-desktop -- sh $linuxScript @DockerArguments
    if($LASTEXITCODE -ne 0){throw 'Docker Engine command failed. Read the message above.'}
}
if($Action -eq 'Start') {
    if(-not (Get-Process -Name 'com.docker.backend' -ErrorAction SilentlyContinue)) {
        $candidates=@("$env:LOCALAPPDATA/Programs/DockerDesktop/Docker Desktop.exe",'C:/Program Files/Docker/Docker/Docker Desktop.exe')
        $executable=$candidates | Where-Object {Test-Path -LiteralPath $_} | Select-Object -First 1
        if(-not $executable){throw 'Docker Desktop executable not found.'}
        Start-Process -FilePath $executable -WindowStyle Hidden
    }
    $ready=$false;$deadline=[DateTime]::UtcNow.AddSeconds(45)
    while([DateTime]::UtcNow -lt $deadline) {
        try {Invoke-WebRequest 'http://127.0.0.1:8529/_api/version' -UseBasicParsing -TimeoutSec 2 | Out-Null;$ready=$true;break}
        catch {if($_.Exception.Response -and [int]$_.Exception.Response.StatusCode -eq 401){$ready=$true;break}}
        # Existing project containers normally restart with the Engine.
        if(Get-Process -Name 'com.docker.backend' -ErrorAction SilentlyContinue){
            try {Engine @('start','job-referral-arangodb-1','job-referral-backend-1','job-referral-frontend-1');$ready=$true;break} catch {}
        }
        Start-Sleep -Seconds 1
    }
    if(-not $ready){throw 'Engine is not ready after 45 seconds. Check Docker logs; do not reset volumes.'}
    Engine @('start','job-referral-arangodb-1','job-referral-backend-1','job-referral-frontend-1')
    # Starting a container is not the same as API readiness after recovery.
    $servicesReady=$false;$servicesDeadline=[DateTime]::UtcNow.AddSeconds(60)
    while([DateTime]::UtcNow -lt $servicesDeadline) {
        $servicesReady=$true
        foreach($checkUrl in @('http://localhost:5173','http://127.0.0.1:8000/health/ready')) {
            try {Invoke-WebRequest $checkUrl -UseBasicParsing -TimeoutSec 3 | Out-Null}
            catch {$servicesReady=$false}
        }
        if($servicesReady){break}
        Start-Sleep -Milliseconds 500
    }
    if(-not $servicesReady){throw 'Project containers started, but web/API are not ready. Use -Action Containers or -Action Logs to inspect.'}
}
if($Action -eq 'Containers') {Engine @('ps','--format','{{.Names}} {{.Status}}');exit}
if($Action -eq 'Logs') {Engine @('logs','--tail','30',"job-referral-$Service-1");exit}
foreach($url in @('http://localhost:5173','http://127.0.0.1:8000/health/ready','http://127.0.0.1:8529/_api/version')) {
    try {$response=Invoke-WebRequest $url -UseBasicParsing -TimeoutSec 3;Write-Output "$($response.StatusCode) $url"}
    catch {if($_.Exception.Response -and [int]$_.Exception.Response.StatusCode -eq 401){Write-Output "401 $url (service available, authentication required)"}else{Write-Output "OFFLINE $url"}}
}
Write-Output 'A healthy Engine does not prove the Docker Desktop dashboard works. Use the web interfaces for the demo.'
