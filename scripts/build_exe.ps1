param(
    [string]$DistPath = ""
)

$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$VenvPyInstaller = Join-Path $Root ".venv\Scripts\pyinstaller.exe"

if (Test-Path $VenvPyInstaller) {
    $PyInstaller = $VenvPyInstaller
}
else {
    $Cmd = Get-Command pyinstaller -ErrorAction SilentlyContinue
    if ($null -eq $Cmd) {
        throw "PyInstaller nicht gefunden (.venv oder PATH)."
    }
    $PyInstaller = $Cmd.Source
}

$ResolvedDist = if ([string]::IsNullOrWhiteSpace($DistPath)) {
    Join-Path $Root "dist"
} elseif ([System.IO.Path]::IsPathRooted($DistPath)) {
    $DistPath
} else {
    Join-Path $Root $DistPath
}

Push-Location $Root
try {
    & $PyInstaller --noconfirm --clean --distpath $ResolvedDist "ShopGrafiken.spec"
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller fehlgeschlagen (Exit-Code $LASTEXITCODE)."
    }

    # templates/ und assets/ zusätzlich direkt neben ShopGrafiken.exe bereitstellen
    $BundleDir = Join-Path $ResolvedDist "ShopGrafiken"
    foreach ($res in @("templates", "assets")) {
        $DistRes = Join-Path $BundleDir $res
        if (-not (Test-Path $DistRes)) {
            Copy-Item -Path (Join-Path $Root $res) -Destination $DistRes -Recurse -Force
        }
    }
    Write-Host "Build erfolgreich: $(Join-Path $BundleDir 'ShopGrafiken.exe')"
}
finally {
    Pop-Location
}
