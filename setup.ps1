[CmdletBinding()]
param(
    [string]$Python = "",
    [switch]$InstallFfmpeg
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

function Get-PythonCommand {
    if ($Python) {
        return @{ Exe = $Python; Prefix = @() }
    }
    $candidates = @(
        @{ Exe = "py"; Prefix = @("-3.12") },
        @{ Exe = "python"; Prefix = @() }
    )
    foreach ($candidate in $candidates) {
        $exe = $candidate.Exe
        $prefix = $candidate.Prefix
        if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) {
            continue
        }
        try {
            $version = & $exe @prefix -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>$null
            if ($version -eq "3.12") {
                return $candidate
            }
        } catch {
            continue
        }
    }
    throw "Python 3.12 is required. Install it from https://www.python.org/downloads/ and run setup.ps1 again."
}

$python = Get-PythonCommand
Write-Host "Using Python: $($python.Exe) $($python.Prefix -join ' ')"

$venv = Join-Path $Root ".venv"
$venvPython = Join-Path $venv "Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    Write-Host "Creating local virtual environment..."
    $prefix = @($python.Prefix)
    & $python.Exe @prefix -m venv $venv
    if ($LASTEXITCODE -ne 0) {
        throw "Could not create the virtual environment."
    }
}

Write-Host "Installing pinned dependencies..."
& $venvPython -m pip install --disable-pip-version-check -r requirements-dev.txt
if ($LASTEXITCODE -ne 0) {
    throw "Dependency installation failed. Check your network connection."
}

$ffmpeg = Get-Command ffmpeg -ErrorAction SilentlyContinue
$ffprobe = Get-Command ffprobe -ErrorAction SilentlyContinue
if (-not $ffmpeg -or -not $ffprobe) {
    if ($InstallFfmpeg) {
        Write-Host "Installing FFmpeg for the current user with winget..."
        winget install --id Gyan.FFmpeg -e --scope user --accept-package-agreements --accept-source-agreements
    } else {
        Write-Warning "FFmpeg/FFprobe were not found on PATH."
        Write-Warning "Install them for your user with:"
        Write-Warning "  winget install --id Gyan.FFmpeg -e --scope user"
        Write-Warning "Or rerun: .\setup.ps1 -InstallFfmpeg"
    }
} else {
    Write-Host "FFmpeg: $($ffmpeg.Source)"
    Write-Host "FFprobe: $($ffprobe.Source)"
}

Write-Host ""
Write-Host "Setup complete."
Write-Host "Run the app:  .\run.ps1"
Write-Host "Run tests:    .venv\Scripts\python.exe -m pytest -q"
Write-Host "Build EXE:    .\build.ps1"
