Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$deploymentRoot = Split-Path -Parent $PSScriptRoot
$manifestPath = Join-Path $deploymentRoot 'target-environments.json'
. (Join-Path $deploymentRoot 'DeploymentGuard.ps1')

$validIdentity = @'
{
  "Account": "357001292388",
  "Arn": "arn:aws:iam::357001292388:user/firaz-mlops",
  "UserId": "AIDAMOCKEDIDENTITY"
}
'@

function Assert-Throws {
    param(
        [Parameter(Mandatory)] [scriptblock] $ScriptBlock,
        [Parameter(Mandatory)] [string] $MessagePattern
    )

    $didThrow = $false
    try {
        & $ScriptBlock | Out-Null
    }
    catch {
        $didThrow = $true
        if ($_.Exception.Message -notmatch $MessagePattern) {
            throw "Expected error matching '$MessagePattern', got '$($_.Exception.Message)'."
        }
    }

    if (-not $didThrow) {
        throw "Expected an error matching '$MessagePattern', but no error was raised."
    }
}

$verified = Invoke-DeploymentPreflight `
    -ManifestPath $manifestPath `
    -Environment 'dev' `
    -Profile 'novamind' `
    -Region 'us-east-1' `
    -CallerIdentityJson $validIdentity

if ($verified.AccountId -cne '357001292388' -or $verified.IamUser -cne 'firaz-mlops') {
    throw 'Valid mocked identity was not accepted correctly.'
}

Assert-Throws {
    Invoke-DeploymentPreflight -ManifestPath $manifestPath -Environment 'prod' -Profile 'novamind' -Region 'us-east-1' -CallerIdentityJson $validIdentity
} 'Unknown deployment environment'

Assert-Throws {
    Invoke-DeploymentPreflight -ManifestPath $manifestPath -Environment 'dev' -Profile 'default' -Region 'us-east-1' -CallerIdentityJson $validIdentity
} 'profile mismatch'

Assert-Throws {
    Invoke-DeploymentPreflight -ManifestPath $manifestPath -Environment 'dev' -Profile 'novamind' -Region 'us-west-2' -CallerIdentityJson $validIdentity
} 'region mismatch'

$wrongAccount = $validIdentity.Replace('357001292388', '111122223333')
Assert-Throws {
    Invoke-DeploymentPreflight -ManifestPath $manifestPath -Environment 'dev' -Profile 'novamind' -Region 'us-east-1' -CallerIdentityJson $wrongAccount
} 'account mismatch'

$assumedRole = $validIdentity.Replace(
    'arn:aws:iam::357001292388:user/firaz-mlops',
    'arn:aws:sts::357001292388:assumed-role/DeployRole/session'
)
Assert-Throws {
    Invoke-DeploymentPreflight -ManifestPath $manifestPath -Environment 'dev' -Profile 'novamind' -Region 'us-east-1' -CallerIdentityJson $assumedRole
} 'IAM identity mismatch'

Write-Host 'Deployment guard tests passed: 6'
