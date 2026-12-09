$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$PyInstaller = Join-Path $Root ".venv\Scripts\pyinstaller.exe"

if (-not (Test-Path $PyInstaller)) {
    throw "PyInstaller nicht gefunden unter $PyInstaller. Bitte zuerst .venv einrichten."
}

Push-Location $Root
try {
    & $PyInstaller --noconfirm --clean "ShopGrafiken.spec"
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller fehlgeschlagen (Exit-Code $LASTEXITCODE)."
    }

    # templates/ zusätzlich direkt neben ShopGrafiken.exe bereitstellen
    $DistTemplates = Join-Path $Root "dist\ShopGrafiken\templates"
    if (-not (Test-Path $DistTemplates)) {
        Copy-Item -Path (Join-Path $Root "templates") -Destination $DistTemplates -Recurse -Force
    }
    Write-Host "Build erfolgreich: $(Join-Path $Root 'dist\ShopGrafiken\ShopGrafiken.exe')"
}
finally {
    Pop-Location
}
