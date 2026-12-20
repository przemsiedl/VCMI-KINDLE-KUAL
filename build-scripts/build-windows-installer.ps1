param(
  [string]$Python = "python",
  [string]$Output = ""
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if (!$Output) { $Output = Join-Path $root 'dist/v1.0.2' }
$temp = (Resolve-Path -LiteralPath ([IO.Path]::GetTempPath())).Path
$work = Join-Path $temp ("vcmi-installer-" + [Guid]::NewGuid().ToString("N"))
Push-Location $root
try {
    & $Python -m PyInstaller --version
    if ($LASTEXITCODE) { throw 'Install PyInstaller 6.22.3 in a development environment.' }
    New-Item -ItemType Directory -Path "$work\spec", $Output -Force | Out-Null
    $payload = Join-Path $work "installer-payload.zip"
    & $Python "build-scripts/package-kual.py" $payload
    if ($LASTEXITCODE) { throw 'Could not package installer payload.' }
    $stage = Join-Path $work "payload"
    Expand-Archive -LiteralPath $payload -DestinationPath $stage
    & $Python -m PyInstaller --noconfirm --clean --onefile --windowed `
      --name Install-Vcmi-Kindle --distpath $Output --workpath $work --specpath "$work\spec" `
      --add-data "$root/tools/prepare-game-data.py:tools" --add-data "$root/tools/animation-frames.json:tools" `
      --add-data "$root/tools/make-white-cursors.py:tools" --add-data "$root/tools/make-map-flags.py:tools" `
      --add-data "$stage/vcmi-kindle:vcmi-kindle" --add-data "$stage/docs:licenses" `
      "installer/install_windows.py"
    if ($LASTEXITCODE) { throw 'Windows installer build failed.' }
}
finally {
    Pop-Location
    if (Test-Path -LiteralPath $work) {
        $item = Get-Item -LiteralPath $work -Force
        if ($item.FullName -ne $work -or $item.Parent.FullName -ne $temp.TrimEnd('\') -or
            ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
            throw "Unexpected temporary build directory: $work"
        }
        Remove-Item -LiteralPath $item.FullName -Recurse -Force
    }
}
