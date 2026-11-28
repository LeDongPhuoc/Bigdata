param([string]$Python='D:/vietjobs_env/Scripts/python.exe',[string]$JavaHome='C:/Program Files/Java/jdk-17.0.19')
$ErrorActionPreference='Stop'
$projectRoot=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$scratchRelative='build/spark-temp/live-'+(Get-Date -Format 'yyyyMMdd-HHmmss')+'-'+$PID
$scratchPath=Join-Path $projectRoot $scratchRelative
New-Item -ItemType Directory -Force -Path $scratchPath | Out-Null
# The Windows Spark batch launcher redirects an unquoted TEMP path. Keep TEMP
# relative to the project working directory; SPARK_LOCAL_DIRS remains absolute.
$scratchTemp=$scratchRelative.Replace('/','\')
$variables=@{JAVA_HOME=$JavaHome;PYSPARK_PYTHON=$Python;PYSPARK_DRIVER_PYTHON=$Python;PYTHONPATH=$projectRoot;PYSPARK_SUBMIT_ARGS='--driver-memory 1g pyspark-shell';SPARK_LOCAL_IP='127.0.0.1';SPARK_LOCAL_DIRS=$scratchPath;TEMP=$scratchTemp;TMP=$scratchTemp}
$previous=@{}
foreach($name in $variables.Keys){$previous[$name]=[Environment]::GetEnvironmentVariable($name,'Process');[Environment]::SetEnvironmentVariable($name,$variables[$name],'Process')}
Push-Location $projectRoot
try{& $Python -u -i -m pipelines.tinix.presentation}
finally{Pop-Location;foreach($name in $previous.Keys){[Environment]::SetEnvironmentVariable($name,$previous[$name],'Process')}}
