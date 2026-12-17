param([string]$Case,[string]$Arm,[int]$Repeat,[string]$Runs,[string]$HarnessPython,[string]$OccRoot)
$ErrorActionPreference='Stop'
$env:PYTHONDONTWRITEBYTECODE='1'
$codeCase=if($Case -eq 'synthetic'){'vise'}else{$Case}
$env:PYTHONPATH="$Runs/$codeCase/harness;$Runs/$codeCase"
$env:AEI_OCC_ROOT=$OccRoot
$env:LANGCHAIN_TRACING_V2='false'
$env:LANGSMITH_TRACING='false'
$env:STEP_PROCESS_LLM_BASE_URL='https://api.deepseek.com'
$env:STEP_PROCESS_LLM_MODEL='deepseek-flash'
$sealed=Join-Path $env:TEMP 'orca-aei-deepseek-4b58dcbf.dpapi'
$secure=ConvertTo-SecureString ([IO.File]::ReadAllText($sealed).Trim())
$pointer=[Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try {
    $env:STEP_PROCESS_LLM_API_KEY=[Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer)
    & $HarnessPython -B -X utf8 (Join-Path $PSScriptRoot 'final_trial.py') $Case $Arm $Repeat
    if($LASTEXITCODE -ne 0){exit $LASTEXITCODE}
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
    Remove-Item Env:STEP_PROCESS_LLM_API_KEY -ErrorAction SilentlyContinue
    $secure.Dispose()
}
