param(
    [Parameter(Mandatory=$true)][ValidateSet('vise','battery')][string]$Case,
    [Parameter(Mandatory=$true)][string]$Runs,
    [Parameter(Mandatory=$true)][string]$HarnessPython,
    [Parameter(Mandatory=$true)][string]$LocalGraphConfig,
    [Parameter(Mandatory=$true)][string]$OutputName,
    [switch]$Refit
)
$ErrorActionPreference = 'Stop'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONPATH = "$Runs/$Case/harness;$Runs/$Case"
$env:LANGCHAIN_TRACING_V2 = 'false'
$env:LANGSMITH_TRACING = 'false'
$env:STEP_PROCESS_LLM_BASE_URL = 'https://api.deepseek.com'
$env:STEP_PROCESS_LLM_MODEL = 'deepseek-flash'
$sealed = Join-Path $env:TEMP 'orca-aei-deepseek-4b58dcbf.dpapi'
$secure = ConvertTo-SecureString ([IO.File]::ReadAllText($sealed).Trim())
$buffer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
$options = @()
if ($Refit) { $options = @('--refit') }
try {
    $env:STEP_PROCESS_LLM_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($buffer)
    & $HarnessPython -X utf8 (Join-Path $PSScriptRoot 'probe.py') $Case "$Runs/$Case" $LocalGraphConfig $OutputName @options
    exit $LASTEXITCODE
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($buffer)
    Remove-Item Env:STEP_PROCESS_LLM_API_KEY -ErrorAction SilentlyContinue
    $secure.Dispose()
}
