param([Parameter(Mandatory=$true)][string]$Destination,[Parameter(Mandatory=$true)][string]$Working)
$ErrorActionPreference = 'Stop'
$beforeTemp=$env:TEMP
$beforeTmp=$env:TMP
$beforeTmpdir=$env:TMPDIR
$beforeCache=$env:PYINSTALLER_CONFIG_DIR
Push-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
try {
    $env:TEMP=$env:TMP=$env:TMPDIR=$Working
    $env:PYINSTALLER_CONFIG_DIR=Join-Path $Working 'pyi'
    python -B -m PyInstaller --distpath $Destination --workpath (Join-Path $Working "freeze") (Resolve-Path packaging\MultStudioAI.spec)
    if ($LASTEXITCODE -ne 0) {throw 'PyInstaller failed'}

} finally {
    $env:TEMP=$beforeTemp
    $env:TMP=$beforeTmp
    $env:TMPDIR=$beforeTmpdir
    $env:PYINSTALLER_CONFIG_DIR=$beforeCache
    Pop-Location
}
