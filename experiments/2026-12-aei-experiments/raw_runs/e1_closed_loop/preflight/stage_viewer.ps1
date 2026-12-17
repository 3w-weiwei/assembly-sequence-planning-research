param([Parameter(Mandatory=$true)][string]$Runs, [Parameter(Mandatory=$true)][string]$Viewer)
$ErrorActionPreference = 'Stop'
$stage = Join-Path $PSScriptRoot 'runtime/viewer'
$projects = Join-Path $stage 'project-data'
New-Item -ItemType Directory -Path $projects -Force | Out-Null
Get-ChildItem -LiteralPath $Viewer -File | Where-Object { $_.Extension -in '.js','.html','.css','.json' } | Copy-Item -Destination $stage
foreach ($name in 'lib','src') {
    $destination = Join-Path $stage $name
    if (!(Test-Path -LiteralPath $destination)) { Copy-Item -LiteralPath (Join-Path $Viewer $name) -Destination $destination -Recurse }
}
$modules = Join-Path $stage 'node_modules'
if (!(Test-Path -LiteralPath $modules)) {
    New-Item -ItemType Junction -Path $modules -Target (Join-Path $Viewer 'node_modules') | Out-Null
}
$cases = @{ vise = '084e4a89-a29d-4bff-a3ab-1e34c640e3f7'; battery = '3f85f5b4-84d2-4670-b598-0e143402fcb2' }
foreach ($case in $cases.Keys) {
    $id = $cases[$case]
    $source = Join-Path $Runs "$case/only_viewer/project-data/$id"
    $target = Join-Path $projects $id
    New-Item -ItemType Directory -Path $target -Force | Out-Null
    foreach ($name in 'manifest.json','assembly.json','source.step','thumbnail.svg') {
        Copy-Item -LiteralPath (Join-Path $source $name) -Destination $target
    }
}
$electron = Join-Path $modules 'electron/dist/electron.exe'
$profile = Join-Path $PSScriptRoot 'runtime/electron-profile'
Remove-Item Env:ELECTRON_RUN_AS_NODE -ErrorAction SilentlyContinue
$env:STEP_VIEWER_RENDER_TIMEOUT_MS = '26000'
$proc = Start-Process -FilePath $electron -WorkingDirectory $stage -ArgumentList @('.', ('--user-data-dir="' + $profile + '"'), '--disable-background-networking') -RedirectStandardOutput (Join-Path $PSScriptRoot 'runtime/electron.stdout.tmp') -RedirectStandardError (Join-Path $PSScriptRoot 'runtime/electron.stderr.tmp') -WindowStyle Hidden -PassThru
Write-Output "Started isolated CAD viewer, PID $($proc.Id)"
