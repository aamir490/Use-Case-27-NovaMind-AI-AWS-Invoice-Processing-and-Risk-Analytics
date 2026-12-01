Set-StrictMode -Version Latest

function Get-TargetEnvironment {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory)] [string] $ManifestPath,
        [Parameter(Mandatory)] [string] $Environment
    )

    if (-not (Test-Path -LiteralPath $ManifestPath -PathType Leaf)) {
        throw "Target environment manifest not found: $ManifestPath"
    }

    try {
        $manifest = Get-Content -LiteralPath $ManifestPath -Raw | ConvertFrom-Json
    }
    catch {
        throw "Target environment manifest is invalid JSON: $($_.Exception.Message)"
    }

    if ($manifest.schemaVersion -ne 1 -or $null -eq $manifest.environments) {
        throw 'Target environment manifest has an unsupported schema.'
    }

    $entry = $manifest.environments.PSObject.Properties |
        Where-Object { $_.Name -ceq $Environment } |
        Select-Object -First 1

    if ($null -eq $entry) {
        throw "Unknown deployment environment '$Environment'."
    }

    $target = $entry.Value
    foreach ($field in @('profile', 'accountId', 'region', 'iamUser')) {
        if (-not $target.$field) {
            throw "Environment '$Environment' is missing required field '$field'."
        }
    }

    return $target
}

function Invoke-DeploymentPreflight {
    [CmdletBinding()]
    param(
        [Parameter(Mandatory)] [string] $ManifestPath,
        [Parameter(Mandatory)] [string] $Environment,
        [Parameter(Mandatory)] [string] $Profile,
        [Parameter(Mandatory)] [string] $Region,
        [string] $CallerIdentityJson
    )

    $target = Get-TargetEnvironment -ManifestPath $ManifestPath -Environment $Environment

    if ($Profile -cne $target.profile) {
        throw "AWS profile mismatch. Required '$($target.profile)', received '$Profile'."
    }

    if ($Region -cne $target.region) {
        throw "AWS region mismatch. Required '$($target.region)', received '$Region'."
    }

    if (-not $CallerIdentityJson) {
        if (-not (Get-Command aws -ErrorAction SilentlyContinue)) {
            throw 'AWS CLI is required for deployment identity verification.'
        }

        $identityOutput = & aws sts get-caller-identity `
            --profile $Profile `
            --region $Region `
            --output json 2>&1

        if ($LASTEXITCODE -ne 0) {
            throw "AWS identity verification failed for profile '$Profile'."
        }

        $CallerIdentityJson = $identityOutput | Out-String
    }

    try {
        $identity = $CallerIdentityJson | ConvertFrom-Json
    }
    catch {
        throw "AWS identity response was not valid JSON: $($_.Exception.Message)"
    }

    if ($identity.Account -cne $target.accountId) {
        throw "AWS account mismatch. Required '$($target.accountId)', received '$($identity.Account)'."
    }

    $expectedArn = "arn:aws:iam::$($target.accountId):user/$($target.iamUser)"
    if ($identity.Arn -cne $expectedArn) {
        throw "AWS IAM identity mismatch. Required '$expectedArn', received '$($identity.Arn)'."
    }

    return [PSCustomObject]@{
        Environment = $Environment
        Profile = $target.profile
        AccountId = $target.accountId
        Region = $target.region
        IamUser = $target.iamUser
        Arn = $identity.Arn
    }
}
