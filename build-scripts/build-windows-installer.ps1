param(
  [string]$Python = "python",
  [string]$Output = ""
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if (!$Output) { $Output = Join-Path $root 'installer' }
Push-Location $root
try {
    & $Python -m PyInstaller --version
    if ($LASTEXITCODE) { throw 'Install PyInstaller 6.22.3 in a development environment.' }
    $work = Join-Path $root 'build\windows-installer'
    New-Item -ItemType Directory -Path "$work\spec", $Output -Force | Out-Null
    & $Python -m PyInstaller --noconfirm --clean --onefile --windowed `
      --name Install-Vcmi-Kindle --distpath $Output --workpath $work --specpath "$work\spec" `
      --add-data "$root/tools/prepare-game-data.py:tools" --add-data "$root/tools/animation-frames.json:tools" `
      --add-data "$root/tools/make-white-cursors.py:tools" --add-data "$root/tools/make-map-flags.py:tools" `
      "installer/install_windows.py"
    if ($LASTEXITCODE) { throw 'Windows installer build failed.' }
}
finally { Pop-Location }
