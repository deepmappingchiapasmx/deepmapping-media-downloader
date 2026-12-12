[CmdletBinding()]
param(
    [switch]$SkipTests,
    [switch]$SkipInstaller,
    [switch]$NoZip,
    [switch]$AllowMissingFfmpeg,
    [switch]$AllowMissingDeno
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

# Ejecuta un programa externo sin que sus mensajes en stderr (pip, PyInstaller,
# pytest los usan para avisos normales) se conviertan en errores terminantes de
# PowerShell 5.1 cuando la salida está redirigida. Solo cuenta $LASTEXITCODE.
function Invoke-Native {
    param([Parameter(Mandatory)][scriptblock]$Command)
    $previous = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        & $Command 2>&1 | ForEach-Object { Write-Host "$_" }
    } finally {
        $ErrorActionPreference = $previous
    }
}

# La versión se lee del paquete para no tener que editarla en varios sitios.
$initFile = Join-Path $Root "src\deep_media_downloader\__init__.py"
$versionMatch = Select-String -Path $initFile -Pattern '__version__\s*=\s*"([^"]+)"'
if (-not $versionMatch) { throw "No se pudo leer la versión de $initFile" }
$Version = $versionMatch.Matches[0].Groups[1].Value
Write-Host "Deep Media Downloader $Version"

$venvPython = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    Write-Host "Virtual environment not found. Running setup..."
    & (Join-Path $Root "setup.ps1")
    if ($LASTEXITCODE -ne 0) {
        throw "Setup failed."
    }
}

# Sincroniza siempre las dependencias fijadas (rápido si ya están instaladas).
Write-Host "Syncing pinned dependencies..."
Invoke-Native { & $venvPython -m pip install --disable-pip-version-check -q -r requirements-dev.txt }
if ($LASTEXITCODE -ne 0) {
    throw "Dependency installation failed."
}

Write-Host "Generating application icon..."
Invoke-Native { & $venvPython scripts\make_icon.py }
if ($LASTEXITCODE -ne 0) {
    throw "Icon generation failed."
}

# --- FFmpeg / FFprobe -------------------------------------------------------
$ffmpegTarget = Join-Path $Root "tools\ffmpeg\bin"
$bundledFfmpeg = (Test-Path (Join-Path $ffmpegTarget "ffmpeg.exe")) -and (Test-Path (Join-Path $ffmpegTarget "ffprobe.exe"))
$ffmpeg = Get-Command ffmpeg -ErrorAction SilentlyContinue
$ffprobe = Get-Command ffprobe -ErrorAction SilentlyContinue
if ($ffmpeg -and $ffprobe -and ($ffmpeg.Source -notlike "$ffmpegTarget*")) {
    New-Item -ItemType Directory -Path $ffmpegTarget -Force | Out-Null
    Copy-Item $ffmpeg.Source (Join-Path $ffmpegTarget "ffmpeg.exe") -Force
    Copy-Item $ffprobe.Source (Join-Path $ffmpegTarget "ffprobe.exe") -Force
    Write-Host "Bundled FFmpeg: $($ffmpeg.Source)"
} elseif ($bundledFfmpeg) {
    Write-Host "Using FFmpeg already in tools\ffmpeg\bin"
} elseif (-not $AllowMissingFfmpeg) {
    throw "FFmpeg/FFprobe not found. Install with: winget install --id Gyan.FFmpeg -e --scope user"
} else {
    Write-Warning "Building without bundled FFmpeg. The app will look for it on PATH."
}

# --- Deno (JavaScript para YouTube) ----------------------------------------
$denoTarget = Join-Path $Root "tools\deno"
$denoSource = Join-Path $Root ".venv\Scripts\deno.exe"
if (-not (Test-Path $denoSource)) {
    $denoCommand = Get-Command deno -ErrorAction SilentlyContinue
    if ($denoCommand) { $denoSource = $denoCommand.Source }
}
if (Test-Path $denoSource) {
    New-Item -ItemType Directory -Path $denoTarget -Force | Out-Null
    Copy-Item $denoSource (Join-Path $denoTarget "deno.exe") -Force
    Write-Host "Bundled Deno: $denoSource"
} elseif (-not $AllowMissingDeno) {
    throw "Deno not found. It is installed by requirements.txt (pip package 'deno')."
} else {
    Write-Warning "Building without Deno. YouTube downloads may be limited."
}

if (-not $SkipTests) {
    Write-Host "Running test suite..."
    Invoke-Native { & $venvPython -m pytest -q }
    if ($LASTEXITCODE -ne 0) {
        throw "Tests failed. Build aborted."
    }
}

Write-Host "Building portable folder with PyInstaller..."
Invoke-Native { & $venvPython -m PyInstaller --noconfirm --clean DeepMediaDownloader.spec }
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller build failed."
}

$dist = Join-Path $Root "dist\DeepMediaDownloader"
$exe = Join-Path $dist "DeepMediaDownloader.exe"
$docs = @(
    "README.md",
    "USER_GUIDE.md",
    "SECURITY.md",
    "CHANGELOG.md",
    "THIRD_PARTY_NOTICES.md",
    "AGENTS.md",
    "ARCHITECTURE.md"
)
foreach ($doc in $docs) {
    $source = Join-Path $Root $doc
    if (Test-Path $source) {
        Copy-Item $source (Join-Path $dist $doc) -Force
    }
}
$docsDir = Join-Path $Root "docs"
if (Test-Path $docsDir) {
    Copy-Item $docsDir (Join-Path $dist "docs") -Recurse -Force
}
$licensesDir = Join-Path $Root "licenses"
if (Test-Path $licensesDir) {
    Copy-Item $licensesDir (Join-Path $dist "licenses") -Recurse -Force
}

# Autocomprobación del ejecutable empaquetado con datos aislados.
Write-Host "Running packaged self-test..."
$selfTestData = Join-Path $env:TEMP "dmd-selftest-$Version"
$proc = $null
try {
    $proc = Start-Process -FilePath $exe -ArgumentList @("--self-test", "--data-dir", "`"$selfTestData`"") -Wait -PassThru -WindowStyle Hidden
} catch {
    # Smart App Control / WDAC puede bloquear un ejecutable nuevo sin firma
    # digital. No se modifican políticas del sistema: se avisa y se continúa.
    if ($_.Exception.Message -match "Control de aplicaciones|Application Control|bloque|blocked") {
        Write-Warning "Windows bloqueó la autocomprobación del ejecutable sin firma (Control inteligente de aplicaciones)."
        Write-Warning "El paquete se genera igualmente; para distribuirlo sin avisos, fírmalo con un certificado de firma de código."
    } else {
        throw
    }
}
$selfTestReport = Join-Path $selfTestData "self-test.txt"
if ($proc -and (Test-Path $selfTestReport)) { Get-Content $selfTestReport | Write-Host }
if ($proc -and $proc.ExitCode -ne 0) {
    throw "Packaged self-test failed (exit code $($proc.ExitCode))."
}

if (-not $NoZip) {
    $zip = Join-Path $Root "dist\DeepMediaDownloader-$Version-portable.zip"
    if (Test-Path $zip) {
        Remove-Item $zip -Force
    }
    # La edición portable guarda configuración e historial junto al ejecutable.
    $flag = Join-Path $dist "portable.flag"
    Set-Content -Path $flag -Value "Deep Media Downloader portable: los datos se guardan en .\data" -Encoding UTF8
    try {
        Write-Host "Creating portable archive..."
        Compress-Archive -Path $dist -DestinationPath $zip -CompressionLevel Optimal
        Write-Host "Portable archive: $zip"
    } finally {
        Remove-Item $flag -Force -ErrorAction SilentlyContinue
    }
}

if (-not $SkipInstaller) {
    $isccCandidates = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"),
        (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"),
        (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe")
    )
    $iscc = $null
    foreach ($candidate in $isccCandidates) {
        if ($candidate -and (Test-Path $candidate)) {
            $iscc = $candidate
            break
        }
    }
    if (-not $iscc) {
        $command = Get-Command iscc.exe -ErrorAction SilentlyContinue
        if ($command) {
            $iscc = $command.Source
        }
    }
    if ($iscc) {
        Write-Host "Compiling installer with Inno Setup..."
        Invoke-Native { & $iscc "/DMyAppVersion=$Version" "installer\installer.iss" }
        if ($LASTEXITCODE -ne 0) {
            throw "Inno Setup compilation failed."
        }
    } else {
        Write-Warning "Inno Setup 6 was not found. Installer was not compiled."
        Write-Warning "Install it for the current user or run: winget install --id JRSoftware.InnoSetup -e --scope user"
    }
}

Write-Host ""
Write-Host "Build complete."
Write-Host "EXE:       $exe"
if (-not $NoZip) { Write-Host "Portable:  $Root\dist\DeepMediaDownloader-$Version-portable.zip" }
if (-not $SkipInstaller) { Write-Host "Installer: $Root\installer\output\DeepMediaDownloader-$Version-Setup.exe" }
