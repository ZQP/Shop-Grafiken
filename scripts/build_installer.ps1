param(
    [string]$Version = "",
    [string]$DistPath = "",
    [switch]$SkipPyInstaller
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot

if ([string]::IsNullOrWhiteSpace($Version)) {
    $InitPy = Get-Content -Path (Join-Path $Root "src\shop_grafiken\__init__.py") -Raw -Encoding UTF8
    if ($InitPy -match '__version__\s*=\s*"([^"]+)"') {
        $Version = $Matches[1]
    }
    else {
        throw "Konnte __version__ nicht aus src/shop_grafiken/__init__.py lesen."
    }
}

$ResolvedDist = if ([string]::IsNullOrWhiteSpace($DistPath)) {
    Join-Path $Root "dist"
} elseif ([System.IO.Path]::IsPathRooted($DistPath)) {
    $DistPath
} else {
    Join-Path $Root $DistPath
}

if (-not $SkipPyInstaller) {
    & (Join-Path $PSScriptRoot "build_exe.ps1") -DistPath $ResolvedDist
    if ($LASTEXITCODE -ne 0) {
        throw "build_exe.ps1 fehlgeschlagen (Exit-Code $LASTEXITCODE)."
    }
}

$Iscc = $null
$IsccCmd = Get-Command iscc -ErrorAction SilentlyContinue
if ($null -ne $IsccCmd) {
    $Iscc = $IsccCmd.Source
}
else {
    $Candidates = @(
        "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        "C:\Program Files\Inno Setup 6\ISCC.exe",
        (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe")
    )
    foreach ($Cand in $Candidates) {
        if (Test-Path $Cand) {
            $Iscc = $Cand
            break
        }
    }
}

if ($null -eq $Iscc) {
    throw "Inno Setup 6 (ISCC.exe) nicht gefunden. Installation: winget install JRSoftware.InnoSetup"
}

$BundleDir = Join-Path $ResolvedDist "ShopGrafiken"
$IssPath = Join-Path $Root "installer\ShopGrafiken.iss"
& $Iscc "/DAppVersion=$Version" "/DSourceDir=$BundleDir" $IssPath
if ($LASTEXITCODE -ne 0) {
    throw "Inno Setup fehlgeschlagen (Exit-Code $LASTEXITCODE)."
}

$OutDir = Join-Path $Root "dist\installer"
$SetupName = "ShopGrafiken-Setup-$Version.exe"
$SetupPath = Join-Path $OutDir $SetupName
if (-not (Test-Path $SetupPath)) {
    throw "Erwartete Setup-Datei fehlt: $SetupPath"
}

$Hash = (Get-FileHash -Path $SetupPath -Algorithm SHA256).Hash.ToLowerInvariant()
$SumsPath = Join-Path $OutDir "SHA256SUMS.txt"
"$Hash  $SetupName" | Set-Content -Path $SumsPath -Encoding ASCII

Write-Host "Installer erstellt: $SetupPath"
Write-Host "SHA256 ($SetupName): $Hash"
