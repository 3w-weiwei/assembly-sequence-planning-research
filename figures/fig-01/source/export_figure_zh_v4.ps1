$ErrorActionPreference = 'Stop'
$figureDir=Split-Path -Parent $MyInvocation.MyCommand.Path
$svgPath=Join-Path $figureDir 'two_stage_framework_zh_v4.svg'
$pdfPath=Join-Path $figureDir 'two_stage_framework_zh_v4.pdf'
$pngStem=Join-Path $figureDir 'two_stage_framework_zh_v4_600dpi'
$svg=Get-Content -LiteralPath $svgPath -Raw -Encoding UTF8
$svg=$svg -replace '^<\?xml[^>]*>\s*',''
$renderDir=Join-Path $figureDir 'tmp\pdfs'
New-Item -ItemType Directory -Path $renderDir -Force | Out-Null
$htmlPath=Join-Path $renderDir 'figure_render_zh_v4.html'
$html='<!doctype html><html><head><meta charset="utf-8"><title>两阶段方法框架（中文投稿版）</title><style>@page{size:180mm 134.71mm;margin:0}html,body{width:180mm;height:134.71mm;margin:0;padding:0}svg{display:block;width:180mm;height:134.71mm}</style></head><body>'+$svg+'</body></html>'
[System.IO.File]::WriteAllText($htmlPath,$html,(New-Object System.Text.UTF8Encoding($false)))
$programFilesX86=[System.Environment]::GetEnvironmentVariable('ProgramFiles(x86)')
$browserPaths=@(
  ($programFilesX86+'\Microsoft\Edge\Application\msedge.exe'),
  "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe",
  "$env:ProgramFiles\Google\Chrome\Application\chrome.exe",
  ($programFilesX86+'\Google\Chrome\Application\chrome.exe'),
  "$env:LOCALAPPDATA\Microsoft\Edge\Application\msedge.exe",
  "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe"
)
$browser=$browserPaths | Where-Object {Test-Path -LiteralPath $_} | Select-Object -First 1
if(-not $browser){throw 'Microsoft Edge or Chrome is required for the vector PDF export.'}
$htmlUri=([System.Uri]$htmlPath).AbsoluteUri
$profilePath=Join-Path $env:TEMP ('figure_export_'+[Guid]::NewGuid().ToString('N'))
$arguments=@('--headless=new','--disable-gpu','--no-pdf-header-footer','--print-to-pdf-no-header',('--user-data-dir="'+$profilePath+'"'),('--print-to-pdf="'+$pdfPath+'"'),('"'+$htmlUri+'"'))
$startedAt=[DateTime]::UtcNow
$process=Start-Process -FilePath $browser -ArgumentList $arguments -WindowStyle Hidden -PassThru
if(-not $process.WaitForExit(30000)){throw 'The browser PDF export timed out.'}
for($attempt=0;$attempt -lt 10;$attempt++){
  if((Test-Path -LiteralPath $pdfPath) -and (Get-Item -LiteralPath $pdfPath).LastWriteTimeUtc -ge $startedAt.AddSeconds(-1)){break}
  Start-Sleep -Milliseconds 300
}
if(-not (Test-Path -LiteralPath $pdfPath)){throw 'The browser did not create the PDF.'}
$poppler=Join-Path $env:USERPROFILE '.cache\codex-runtimes\codex-primary-runtime\dependencies\native\poppler\Library\bin\pdftoppm.exe'
if(-not (Test-Path -LiteralPath $poppler)){
  $poppler=(Get-Command pdftoppm.exe -ErrorAction SilentlyContinue).Source
}
if(-not $poppler){throw 'Poppler pdftoppm is required for the PNG preview export.'}
& $poppler -r 600 -singlefile -png $pdfPath $pngStem
if($LASTEXITCODE -ne 0){throw 'The PDF to PNG preview export failed.'}
Write-Output ('Created vector PDF: '+$pdfPath)
Write-Output ('Created 600 dpi PNG: '+$pngStem+'.png')

