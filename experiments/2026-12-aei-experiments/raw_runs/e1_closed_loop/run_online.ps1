param(
    [Parameter(Mandatory=$true)][ValidateSet('vise','battery')][string]$Case,
    [Parameter(Mandatory=$true)][ValidateSet('B2','M3')][string]$Arm,
    [Parameter(Mandatory=$true)][ValidateRange(1,3)][int]$Repeat,
    [Parameter(Mandatory=$true)][string]$Runs,
    [Parameter(Mandatory=$true)][string]$HarnessPython,
    [Parameter(Mandatory=$true)][string]$OccRoot
)
$ErrorActionPreference='Stop'
$env:PYTHONDONTWRITEBYTECODE='1'
$env:PYTHONPATH="$Runs/$Case/harness;$Runs/$Case"
$env:AEI_OCC_ROOT=$OccRoot
$env:LANGCHAIN_TRACING_V2='false'
$env:LANGSMITH_TRACING='false'
$env:STEP_PROCESS_LLM_BASE_URL='https://api.deepseek.com'
$env:STEP_PROCESS_LLM_MODEL='deepseek-flash'
$sealed=Join-Path $env:TEMP 'orca-aei-deepseek-4b58dcbf.dpapi'
$secure=ConvertTo-SecureString ([IO.File]::ReadAllText($sealed).Trim())
$buffer=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try {
    $env:STEP_PROCESS_LLM_API_KEY=[Runtime.InteropServices.Marshal]::PtrToStringBSTR($buffer)
    & $HarnessPython -B -X utf8 (Join-Path $PSScriptRoot 'batch.py') $Case $Arm $Repeat
    if($LASTEXITCODE -ne 0){exit $LASTEXITCODE}
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($buffer)
    Remove-Item Env:STEP_PROCESS_LLM_API_KEY -ErrorAction SilentlyContinue
    $secure.Dispose()
}
