[CmdletBinding()]
param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$AppArgs
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$venvPython = Join-Path $Root ".venv\Scripts\python.exe"

if (-not (Test-Path $venvPython)) {
    Write-Host "Virtual environment not found. Running setup..."
    & (Join-Path $Root "setup.ps1")
    if ($LASTEXITCODE -ne 0) {
        throw "Setup failed."
    }
}

$env:PYTHONPATH = Join-Path $Root "src"
& $venvPython -m deep_media_downloader.main @AppArgs
exit $LASTEXITCODE
