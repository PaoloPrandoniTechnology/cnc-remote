param([switch]$NoDriver)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$data = @("--add-data", "cnc_remote/static;cnc_remote/static")
if ($NoDriver) {
    Write-Warning "-NoDriver: l'exe NON potra' installare il driver com0com."
} elseif (-not (Test-Path vendor/com0com/setupc.exe)) {
    throw "vendor/com0com/setupc.exe mancante: copia i file com0com firmati (vedi vendor/com0com/SOURCE.txt) oppure usa -NoDriver."
} else {
    $data += @("--add-data", "vendor/com0com;com0com")
    $gpl = $true
}
# run.py: __main__.py usa import relativi, non funziona come script
& .venv\Scripts\pyinstaller --noconfirm --onefile --name cnc-remote --hidden-import pystray._win32 @data run.py
if ($LASTEXITCODE) { throw "pyinstaller fallito" }
if ($gpl) {
    # GPL: license text and source pointer must accompany the exe
    New-Item -ItemType Directory -Force dist | Out-Null
    Copy-Item vendor/com0com/SOURCE.txt dist/
    $lic = Get-ChildItem vendor/com0com -File | Where-Object { $_.Name -match "license|copying" }
    if ($lic) { $lic | Copy-Item -Destination dist/ } else { Write-Warning "nessun file di licenza GPL in vendor/com0com: aggiungilo prima di distribuire l'exe." }
}
Copy-Item THIRD_PARTY_NOTICES.txt dist/
