$ErrorActionPreference = 'Stop'
$lab = $PSScriptRoot
$python = Join-Path $lab '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    py -3.12 -m venv (Join-Path $lab '.venv')
    if ($LASTEXITCODE) { throw 'Se requiere Python 3.12 de 64 bits.' }
}
& $python -m pip install --disable-pip-version-check -r (Join-Path $lab 'requirements.txt') -c (Join-Path $lab 'requirements-lock.txt')
if ($LASTEXITCODE) { throw 'Falló la instalación del entorno independiente.' }
$model = Join-Path $lab 'models/hand_landmarker.task'
$expected = 'fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1'
if ((Test-Path -LiteralPath $model) -and ((Get-FileHash -LiteralPath $model).Hash -ieq $expected)) { return }
New-Item -ItemType Directory (Split-Path -Parent $model) -Force | Out-Null
$partial = "$model.partial"
Invoke-WebRequest -UseBasicParsing 'https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task' -OutFile $partial
if ((Get-FileHash -LiteralPath $partial).Hash -ine $expected) { throw 'SHA-256 del modelo inesperado.' }
Move-Item -LiteralPath $partial -Destination $model -Force
