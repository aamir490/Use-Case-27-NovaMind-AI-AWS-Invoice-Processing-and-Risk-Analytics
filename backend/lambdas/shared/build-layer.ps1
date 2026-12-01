[CmdletBinding()]
param(
    [string] $BuilderImage = 'public.ecr.aws/sam/build-python3.12:1.146.0-arm64',
    [switch] $Force
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$sourceDirectory = $PSScriptRoot
$lambdaDirectory = Split-Path -Parent $sourceDirectory
$generatedDirectory = Join-Path $lambdaDirectory 'generated'
$outputDirectory = Join-Path $generatedDirectory 'shared-layer'
$lockFile = Join-Path $sourceDirectory 'requirements.layer.lock'

if (-not (Test-Path -LiteralPath $lockFile -PathType Leaf)) {
    throw "Pinned layer requirements not found: $lockFile"
}

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw 'Docker is required to build the Linux ARM64 Lambda layer.'
}

$imageArchitecture = & docker image inspect --format '{{.Architecture}}' $BuilderImage 2>$null
if ($LASTEXITCODE -ne 0) {
    throw "Builder image is not available locally. Preload the reviewed image explicitly: $BuilderImage"
}
if (($imageArchitecture | Out-String).Trim() -ne 'arm64') {
    throw "Builder image must be ARM64; Docker reported '$imageArchitecture'."
}

if (Test-Path -LiteralPath $outputDirectory) {
    if (-not $Force) {
        throw "Generated layer already exists: $outputDirectory. Re-run with -Force to replace only this generated directory."
    }
    Remove-Item -LiteralPath $outputDirectory -Recurse -Force
}

New-Item -ItemType Directory -Path $outputDirectory -Force | Out-Null

$containerCommand = @'
set -euo pipefail
test "$(uname -m)" = "aarch64"
python -c "import sys; assert sys.version_info[:2] == (3, 12), sys.version"
mkdir -p /asset-output/python/shared
python -m pip install --disable-pip-version-check --no-cache-dir --no-deps --only-binary=:all: -r /asset-input/requirements.layer.lock -t /asset-output/python
cp /asset-input/*.py /asset-output/python/shared/
PYTHONPATH=/asset-output/python python -m pip check
PYTHONPATH=/asset-output/python python -c "import boto3, pydantic, pydantic_core; from shared.models import Invoice; print(boto3.__version__, pydantic.__version__)"
'@ -replace "`r`n", "`n"

$encodedCommand = [Convert]::ToBase64String([System.Text.Encoding]::UTF8.GetBytes($containerCommand))

$dockerArguments = @(
    'run', '--rm', '--pull=never',
    '--platform', 'linux/arm64',
    '--entrypoint', '/bin/bash',
    '--volume', "${sourceDirectory}:/asset-input:ro",
    '--volume', "${outputDirectory}:/asset-output",
    $BuilderImage,
    '-c', "set -o pipefail; printf %s $encodedCommand | base64 -d | /bin/bash"
)

& docker @dockerArguments
if ($LASTEXITCODE -ne 0) {
    throw "Layer build failed with exit code $LASTEXITCODE."
}

$nativeModules = Get-ChildItem -LiteralPath (Join-Path $outputDirectory 'python\pydantic_core') -File
if ($nativeModules.Name -match '\.pyd$' -or -not ($nativeModules.Name -match '^_pydantic_core.*\.so$')) {
    throw 'Generated pydantic-core is not a Linux shared object.'
}

$metadata = [ordered]@{
    runtime = 'python3.12'
    platform = 'linux/arm64'
    builderImage = $BuilderImage
    requirementsSha256 = (Get-FileHash -LiteralPath $lockFile -Algorithm SHA256).Hash.ToLowerInvariant()
}
$metadata | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $outputDirectory 'BUILD-METADATA.json') -Encoding UTF8

Write-Host "Generated shared Lambda layer: $outputDirectory"
