$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot

if (-not (Test-Path -LiteralPath ".env")) {
    Write-Host "First-time Docker setup"
    Write-Host "  1. Generate random secrets for local development"
    Write-Host "  2. Enter your own secrets"
    $choice = Read-Host "Choose 1 or 2"

    if ($choice -ne "1" -and $choice -ne "2") {
        throw "Choose 1 or 2 to continue."
    }

    Copy-Item -LiteralPath ".env.example" -Destination ".env"

    if ($choice -eq "1") {
        $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
        try {
            $passwordBytes = New-Object byte[] 32
            $tokenBytes = New-Object byte[] 32
            $rng.GetBytes($passwordBytes)
            $rng.GetBytes($tokenBytes)
        }
        finally {
            $rng.Dispose()
        }

        $postgresPassword = [BitConverter]::ToString($passwordBytes).Replace("-", "").ToLowerInvariant()
        $bootstrapToken = [BitConverter]::ToString($tokenBytes).Replace("-", "").ToLowerInvariant()
        $environment = Get-Content -LiteralPath ".env"
        $environment = $environment -replace '^POSTGRES_PASSWORD=.*$', "POSTGRES_PASSWORD=$postgresPassword"
        $environment = $environment -replace '^STOCKROOM_BOOTSTRAP_TOKEN=.*$', "STOCKROOM_BOOTSTRAP_TOKEN=$bootstrapToken"
        Set-Content -LiteralPath ".env" -Value $environment -Encoding ascii
        Write-Host ""
        Write-Host "Development secrets generated. Use this one-time token for the first administrator setup:"
        Write-Host $bootstrapToken
        Write-Host "Keep this token private. It is also saved in .env."
    }
    else {
        Write-Host "Edit .env and replace POSTGRES_PASSWORD and STOCKROOM_BOOTSTRAP_TOKEN with strong values."
        notepad.exe ".env"
        Read-Host "Save .env, then press Enter to continue"
    }
}
else {
    Write-Host "Using the existing .env; no secrets will be changed."
}

$environment = Get-Content -LiteralPath ".env"
$passwordLine = $environment | Where-Object { $_ -match '^POSTGRES_PASSWORD=' } | Select-Object -Last 1
$tokenLine = $environment | Where-Object { $_ -match '^STOCKROOM_BOOTSTRAP_TOKEN=' } | Select-Object -Last 1
$postgresPassword = if ($passwordLine) { $passwordLine.Substring("POSTGRES_PASSWORD=".Length) } else { "" }
$bootstrapToken = if ($tokenLine) { $tokenLine.Substring("STOCKROOM_BOOTSTRAP_TOKEN=".Length) } else { "" }

if ($postgresPassword.Length -lt 32 -or $postgresPassword -eq "replace-with-a-random-64-character-hex-value") {
    throw "POSTGRES_PASSWORD in .env must contain at least 32 characters."
}
if ($bootstrapToken.Length -gt 0 -and ($bootstrapToken.Length -lt 32 -or $bootstrapToken -eq "replace-with-a-random-64-character-hex-value")) {
    throw "STOCKROOM_BOOTSTRAP_TOKEN in .env must be empty or contain at least 32 characters."
}

docker compose up --build
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}
