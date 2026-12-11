param(
    [Parameter(Mandatory=$true)][string]$Output,
    [Parameter(Mandatory=$true)][string]$Archive,
    [Parameter(Mandatory=$true)][string]$CaseRoot,
    [string]$Viewer = 'D:/0Learn/myself/paper/code/only_viewer'
)
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '../../..')).Path
$occ = 'D:/Users/vv339/anaconda3/envs/pyoccenv'
$harness = 'D:/Users/vv339/anaconda3/envs/llmagents'
$offline = 'C:/Users/vv339/.cache/codex-runtimes/codex-primary-runtime/dependencies/python'

function PythonRuntime($Executable, $Packages) {
    $code = 'import importlib.metadata as m,json,platform,sys; print(json.dumps(dict(python=platform.python_version(), packages={d.metadata["Name"]:d.version for d in m.distributions() if d.metadata["Name"].lower() in sys.argv[1:]})))'
    # Python reads the source over stdin so Windows argument quoting stays literal.
    ($code | & $Executable -X utf8 - @Packages) | ConvertFrom-Json
}

function SnapshotDifferences($Case) {
    $tracked = @(git -c core.quotepath=false -C $repo ls-files -- "src/$Case/harness" "src/$Case/only_viewer")
    $result = [ordered]@{ tracked_count = $tracked.Count; missing = @(); changed = @(); extra_code_paths = @() }
    $localNames = @{}
    foreach ($relative in $tracked) {
        $localPath = $relative.Substring("src/$Case/".Length)
        $localNames[$localPath] = $true
        $actual = Join-Path "$CaseRoot/$Case" $localPath
        if (!(Test-Path -LiteralPath $actual -PathType Leaf)) {
            $result.missing += $localPath
            continue
        }
        $expected = Join-Path $repo $relative
        $baselineHash = (Get-FileHash -LiteralPath $expected -Algorithm SHA256).Hash
        $localHash = (Get-FileHash -LiteralPath $actual -Algorithm SHA256).Hash
        if ($baselineHash -ne $localHash) {
            $result.changed += @{ path = $localPath; baseline_sha256 = $baselineHash; local_sha256 = $localHash }
        }
    }
    $search = 'harness/src', 'harness/scripts', 'harness/config', 'harness/tests', 'harness/tests_occ', 'only_viewer/src'
    foreach ($subdirectory in $search) {
        $folder = Join-Path "$CaseRoot/$Case" $subdirectory
        if (!(Test-Path -LiteralPath $folder -PathType Container)) { continue }
        foreach ($file in (Get-ChildItem -LiteralPath $folder -Recurse -File)) {
            if ($file.FullName -match '[/\\](__pycache__|\.env[^/\\]*|node_modules)[/\\]' -or
                $file.Extension -notin '.py','.json','.js','.css','.html','.md','.yaml','.yml') { continue }
            $localPath = $subdirectory + '/' + $file.FullName.Substring($folder.Length + 1).Replace('\','/')
            if (!$localNames.ContainsKey($localPath)) { $result.extra_code_paths += $localPath }
        }
    }
    $result['node_modules_link_type'] = (Get-Item -LiteralPath "$CaseRoot/$Case/only_viewer/node_modules").LinkType
    $result
}

$system = Get-CimInstance Win32_OperatingSystem
$cpu = @(Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors)
$computer = Get-CimInstance Win32_ComputerSystem
$fromArchive = [ordered]@{
    origin = git -C $Archive remote get-url origin
    head = git -C $Archive rev-parse HEAD
    porcelain = @(git --no-optional-locks -C $Archive status --porcelain=v1 --untracked-files=all)
    archive_branch = git -C $Archive branch --show-current
}
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PATH = "$occ;$occ/Library/bin;$occ/Scripts;$env:PATH"
$occRuntime = PythonRuntime "$occ/python.exe" @('numpy','matplotlib','pythonocc-core')
$occRuntime | Add-Member NoteProperty pythonocc (& "$occ/python.exe" -c 'import OCC; print(OCC.VERSION)')
$occRuntime | Add-Member NoteProperty occt_tkernel_file_version ((Get-Item "$occ/Library/bin/TKernel.dll").VersionInfo.FileVersion)
$occRuntime | Add-Member NoteProperty occt_conda_record ((Get-ChildItem "$occ/conda-meta/occt-*.json").Name)
$caseRuntime = [ordered]@{}
foreach ($case in 'vise','battery') {
    $env:PYTHONPATH = "$CaseRoot/$case/harness;$CaseRoot/$case"
    $caseRuntime[$case] = PythonRuntime "$harness/python.exe" @('langchain-openai','deepagents','langgraph','neo4j','pydantic','python-dotenv')
}
Push-Location $repo
try {
    $report = [ordered]@{
        checked_at = [DateTimeOffset]::UtcNow.ToString('o')
        windows = $system | Select-Object Caption,Version,BuildNumber,OSArchitecture
        cpu = $cpu
        ram_bytes = [long]$computer.TotalPhysicalMemory
        powershell = $PSVersionTable.PSVersion.ToString()
        git = git --version
        node = node --version
        npm = npm.cmd --version
        docker = docker version --format '{{.Client.Version}}/{{.Server.Version}}' 2>$null
        electron_installed = (Get-Content -Raw -LiteralPath "$Viewer/node_modules/electron/package.json" | ConvertFrom-Json).version
        occt_import_js_installed = (Get-Content -Raw -LiteralPath "$Viewer/node_modules/occt-import-js/package.json" | ConvertFrom-Json).version
        python_offline = PythonRuntime "$offline/python.exe" @('pydantic')
        python_occ = $occRuntime
        python_harness = $caseRuntime
        archive_checkout = $fromArchive
        worktree_origin = git remote get-url origin
        worktree_branch = git branch --show-current
        fetched_origin_main = git rev-parse origin/main
        git_base = git rev-parse HEAD
        case_copies = @{ vise = SnapshotDifferences 'vise'; battery = SnapshotDifferences 'battery' }
    }
    [IO.File]::WriteAllText((Join-Path $repo $Output), ($report | ConvertTo-Json -Depth 12) + "`n", [Text.UTF8Encoding]::new($false))
} finally {
    Pop-Location
}
