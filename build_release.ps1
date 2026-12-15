$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -LiteralPath $Root

# Python 3.14 ships Tcl/Tk libraries as ZIP archives. Extract them for
# PyInstaller's Tk hook when those archives are present.
$PythonPrefix = python -c "import sys; print(sys.prefix)"
$TclRoot = Join-Path $PythonPrefix 'tcl'
$TclArchive = Get-ChildItem -LiteralPath $TclRoot -Filter 'libtcl*.zip' -ErrorAction SilentlyContinue | Select-Object -First 1
$TkArchive = Get-ChildItem -LiteralPath $TclRoot -Filter 'libtk*.zip' -ErrorAction SilentlyContinue | Select-Object -First 1
if ($TclArchive -and $TkArchive) {
  $TclRuntime = Join-Path $Root 'build\tcl-runtime'
  New-Item -ItemType Directory -Path $TclRuntime -Force | Out-Null
  Expand-Archive -LiteralPath $TclArchive.FullName -DestinationPath $TclRuntime -Force
  Expand-Archive -LiteralPath $TkArchive.FullName -DestinationPath $TclRuntime -Force
  $env:TCL_LIBRARY = Join-Path $TclRuntime 'tcl_library'
  $env:TK_LIBRARY = Join-Path $TclRuntime 'tk_library'
}

python -m PyInstaller --noconfirm --clean --onefile --noconsole `
  --name LIBRADAT `
  --distpath (Join-Path $Root 'dist') `
  --workpath (Join-Path $Root 'build') `
  --specpath (Join-Path $Root 'build') `
  --collect-all PIL `
  --collect-all openpyxl `
  --collect-all apscheduler `
  --collect-all googleapiclient `
  --collect-all google_auth_oauthlib `
  --collect-all google.auth `
  libradat_app.py
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed.' }

$PortableDir = Join-Path $Root 'dist\portable'
New-Item -ItemType Directory -Path $PortableDir -Force | Out-Null
Copy-Item -LiteralPath (Join-Path $Root 'dist\LIBRADAT.exe') -Destination $PortableDir -Force
Copy-Item -LiteralPath (Join-Path $Root 'README.md') -Destination $PortableDir -Force
Copy-Item -LiteralPath (Join-Path $Root 'LICENSE') -Destination $PortableDir -Force
Copy-Item -LiteralPath (Join-Path $Root 'libradat_config.example.json') -Destination $PortableDir -Force
$ZipPath = Join-Path $Root 'dist\Project-LibOnix-Portable-1.0.1-pre.zip'
if (Test-Path -LiteralPath $ZipPath) { Remove-Item -LiteralPath $ZipPath -Force }
Compress-Archive -Path (Join-Path $PortableDir '*') -DestinationPath $ZipPath -CompressionLevel Optimal

$Candidates = @(
  (Get-Command ISCC.exe -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source -ErrorAction SilentlyContinue),
  'C:\Program Files (x86)\Inno Setup 7\ISCC.exe',
  'C:\Program Files\Inno Setup 7\ISCC.exe',
  'C:\Program Files (x86)\Inno Setup 6\ISCC.exe',
  'C:\Program Files\Inno Setup 6\ISCC.exe'
) | Where-Object { $_ -and (Test-Path -LiteralPath $_) }
if (-not $Candidates) { throw 'Inno Setup ISCC.exe was not found.' }
$IsccPath = $Candidates[0]
& $IsccPath (Join-Path $Root 'installer\Project-LibOnix.iss')
if ($LASTEXITCODE -ne 0) { throw 'Inno Setup compilation failed.' }
Write-Host "Created $ZipPath"
