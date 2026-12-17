param(
    [Parameter(Mandatory=$true)][ValidateSet('vise','battery')][string]$Case,
    [Parameter(Mandatory=$true)][string]$Neo4jHome,
    [Parameter(Mandatory=$true)][string]$JavaHome
)
$ErrorActionPreference = 'Stop'
$root = Join-Path $PSScriptRoot 'runtime'
$conf = Join-Path $root "$Case-graph-conf"
New-Item -ItemType Directory -Path $conf -Force | Out-Null
$bolt = 7687
$routing = 7688
$cluster = 6000
$raft = 7000
if ($Case -eq 'vise') {
    $bolt = 17687
    $routing = 17688
    $cluster = 16000
    $raft = 17000
}
$settings = @(
    'dbms.security.auth_enabled=true', 'dbms.usage_report.enabled=false', 'dbms.fleet_manager.enabled=false',
    'server.fleet_discovery.enabled=false', 'server.metrics.enabled=false', 'server.backup.enabled=false',
    'server.default_listen_address=localhost', 'server.default_advertised_address=localhost',
    'server.http.enabled=false', 'server.https.enabled=false', 'server.bolt.enabled=true',
    "server.bolt.listen_address=localhost:$bolt", "server.bolt.advertised_address=localhost:$bolt",
    "server.routing.listen_address=localhost:$routing", "server.routing.advertised_address=localhost:$routing",
    "server.cluster.listen_address=localhost:$cluster", "server.cluster.advertised_address=localhost:$cluster",
    "dbms.cluster.endpoints=localhost:$cluster",
    "server.cluster.raft.listen_address=localhost:$raft", "server.cluster.raft.advertised_address=localhost:$raft",
    'server.memory.heap.initial_size=256m', 'server.memory.heap.max_size=768m', 'server.memory.pagecache.size=256m',
    'server.config.strict_validation.enabled=true'
)
[IO.File]::WriteAllLines((Join-Path $conf 'neo4j.conf'), $settings)
$env:JAVA_HOME = $JavaHome
$env:NEO4J_HOME = $Neo4jHome
$env:NEO4J_CONF = $conf
$exe = Join-Path $Neo4jHome 'bin/neo4j.bat'
$proc = Start-Process -FilePath $exe -ArgumentList 'console' -WorkingDirectory $Neo4jHome -WindowStyle Hidden -RedirectStandardOutput "$root/$Case-isolated.stdout.tmp" -RedirectStandardError "$root/$Case-isolated.stderr.tmp" -PassThru
Write-Output "Started $Case Neo4j wrapper, PID $($proc.Id)"
