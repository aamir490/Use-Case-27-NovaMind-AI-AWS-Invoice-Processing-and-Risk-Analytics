[CmdletBinding()]
param(
    [ValidateSet('deploy', 'diff', 'destroy')]
    [string] $Action = 'deploy',
    [string] $Environment = 'dev',
    [string] $Profile = 'novamind',
    [string] $Region = 'us-east-1',
    [switch] $ConfirmDestructiveAction
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$manifestPath = Join-Path $PSScriptRoot 'target-environments.json'
. (Join-Path $PSScriptRoot 'DeploymentGuard.ps1')

$verified = Invoke-DeploymentPreflight `
    -ManifestPath $manifestPath `
    -Environment $Environment `
    -Profile $Profile `
    -Region $Region

if ($Action -eq 'destroy' -and -not $ConfirmDestructiveAction) {
    throw 'Destroy is blocked. Re-run with -ConfirmDestructiveAction after reviewing the exact target.'
}

Write-Host "Verified deployment target: $($verified.Arn) | $($verified.Region) | $Environment"

$cdkArguments = @(
    'cdk', $Action, '--all',
    '--context', "env=$Environment",
    '--profile', $Profile
)

if ($Action -eq 'deploy') {
    $cdkArguments += @('--require-approval', 'broadening')
}

Push-Location (Join-Path $PSScriptRoot '..\infrastructure')
try {
    & npx @cdkArguments
    if ($LASTEXITCODE -ne 0) {
        throw "CDK $Action failed with exit code $LASTEXITCODE."
    }
}
finally {
    Pop-Location
}
