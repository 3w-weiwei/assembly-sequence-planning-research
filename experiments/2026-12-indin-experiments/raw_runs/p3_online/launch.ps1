param(
    [Parameter(Mandatory=$true)][string]$RuntimeRoot,
    [Parameter(Mandatory=$true)][string]$LocalConfig,
    [Parameter(Mandatory=$true)][string]$SealedPath,
    [Parameter(Mandatory=$true)][string]$HarnessPython,
    [int]$Round = 1,
    [switch]$ContinueLatest,
    [ValidateSet('preflight','full','raw','step_only')][string[]]$Groups = @('full','raw','step_only'),
    [ValidateSet('vise','battery')][string[]]$Cases = @('vise','battery')
)
$ErrorActionPreference = 'Stop'
$exe = (Resolve-Path -LiteralPath $HarnessPython).Path
if ($Groups -notcontains 'preflight') {
    foreach ($case in @('vise','battery')) {
        $phase = Join-Path $PSScriptRoot "runs/$case-preflight-01/run.json"
        if (!(Test-Path -LiteralPath $phase) -or ((Get-Content -Raw -LiteralPath $phase | ConvertFrom-Json).status -ne 'Ready')) {
            throw "Phase A has not completed for $case"
        }
    }
}
$secure = (Get-Content -Raw -LiteralPath $SealedPath).Trim() | ConvertTo-SecureString
try {
    foreach ($group in $Groups) {
        foreach ($case in $Cases) {
            $working = "$RuntimeRoot/$case"
            $info = [Diagnostics.ProcessStartInfo]::new()
            $info.FileName = $exe
            $entry = if ($ContinueLatest) { 'continue_native.py' } else { 'run.py' }
            $info.Arguments = "-X utf8 `"$PSScriptRoot/$entry`" $case $group $Round"
            $info.WorkingDirectory = (Get-Location).Path
            $info.UseShellExecute = $false
            $info.EnvironmentVariables['PYTHONDONTWRITEBYTECODE'] = '1'
            $info.EnvironmentVariables['PYTHONPATH'] = "$working/harness;$working"
            $info.EnvironmentVariables['INDIN_LOCAL_CONFIG'] = $LocalConfig
            $info.EnvironmentVariables['INDIN_RUNTIME_CASE'] = $working
            $info.EnvironmentVariables['STEP_PROCESS_LLM_BASE_URL'] = 'https://api.deepseek.com'
            $info.EnvironmentVariables['STEP_PROCESS_LLM_MODEL'] = 'deepseek-flash'
            $info.EnvironmentVariables['STEP_PROCESS_LLM_API_KEY'] = [Net.NetworkCredential]::new('', $secure).Password
            try {
                $elapsed = [Diagnostics.Stopwatch]::StartNew()
                $process = [Diagnostics.Process]::Start($info)
                $process.WaitForExit()
                Write-Output "$case $group round=$Round exit=$($process.ExitCode)"
                $launcherFile = if ($ContinueLatest) { 'continuation_launcher.json' } else { 'launcher.json' }
                $artifact = Join-Path $PSScriptRoot ('runs/{0}-{1}-{2:D2}/{3}' -f $case,$group,$Round,$launcherFile)
                if (Test-Path -LiteralPath (Split-Path $artifact -Parent)) {
                    $data = @{ wall_s=$elapsed.Elapsed.TotalSeconds; exit_code=$process.ExitCode } | ConvertTo-Json
                    [IO.File]::WriteAllText($artifact, $data + "`n", [Text.UTF8Encoding]::new($false))
                }
                $process.Dispose()
            } finally {
                $info.EnvironmentVariables.Remove('STEP_PROCESS_LLM_API_KEY')
            }
        }
    }
} finally {
    $secure.Dispose()
}
