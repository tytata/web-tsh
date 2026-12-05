param(
    [switch]$Startup
)

$ErrorActionPreference = "Stop"
$script:ProjectRoot = $PSScriptRoot
$script:DockerPath = $null
$script:ComposeEnvOverride = $null
$script:StartupMode = $Startup.IsPresent
$script:StartupLog = Join-Path $env:LOCALAPPDATA "EnrollmentWorkbook\deploy-startup.log"

function Write-StartupLog {
    param([string]$Message)

    if (-not $script:StartupMode) {
        return
    }

    $logDirectory = Split-Path -Parent $script:StartupLog
    New-Item -ItemType Directory -Force -Path $logDirectory | Out-Null
    Add-Content -Path $script:StartupLog -Encoding UTF8 -Value (
        "{0} {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Message
    )
}

function Write-Status {
    param([string]$Message)

    Write-StartupLog $Message
    if (-not $script:StartupMode) {
        Write-Host $Message
    }
}

function Get-DockerExecutable {
    $command = Get-Command docker.exe -ErrorAction SilentlyContinue
    if ($command) {
        return $command.Source
    }

    $candidates = @(
        (Join-Path $env:ProgramFiles "Docker\Docker\resources\bin\docker.exe"),
        (Join-Path $env:LOCALAPPDATA "Programs\Docker\Docker\resources\bin\docker.exe"),
        (Join-Path $env:LOCALAPPDATA "Programs\DockerDesktop\resources\bin\docker.exe")
    )
    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath $candidate -PathType Leaf) {
            return $candidate
        }
    }

    return $null
}

function Get-DockerDesktopExecutable {
    $candidates = @(
        (Join-Path $env:ProgramFiles "Docker\Docker\Docker Desktop.exe"),
        (Join-Path $env:LOCALAPPDATA "Programs\Docker\Docker Desktop.exe"),
        (Join-Path $env:LOCALAPPDATA "Programs\DockerDesktop\Docker Desktop.exe")
    )
    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath $candidate -PathType Leaf) {
            return $candidate
        }
    }

    return $null
}

function Install-DockerDesktop {
    if ($script:StartupMode) {
        throw "Docker CLI is unavailable. Sign in, install or repair Docker Desktop, then run deploy.bat again."
    }

    $ErrorActionPreference = "Continue"
    $winget = Get-Command winget.exe -ErrorAction SilentlyContinue
    if (-not $winget) {
        throw "Docker Desktop and winget were not found. Install Docker Desktop manually, then run deploy.bat again."
    }

    Write-Host "Docker Desktop is not installed or its CLI is unavailable."
    $confirmation = Read-Host "Type Y to install Docker Desktop with winget"
    if ($confirmation -cne "Y") {
        throw "Installation was not started. Install Docker Desktop, then run deploy.bat again."
    }

    Write-Status "Installing Docker Desktop. Approve any Windows permission prompt."
    & $winget.Source install --id Docker.DockerDesktop --exact `
        --accept-package-agreements --accept-source-agreements
    if ($LASTEXITCODE -ne 0) {
        throw "Docker Desktop installation failed with exit code $LASTEXITCODE. Complete any required setup and retry."
    }

    $script:DockerPath = Get-DockerExecutable
    if (-not $script:DockerPath) {
        throw "Docker Desktop was installed, but its CLI is not available yet. Finish WSL 2 setup or restart Windows, then run deploy.bat again."
    }
}

function Test-DockerEngine {
    $ErrorActionPreference = "Continue"
    & $script:DockerPath info *> $null
    return $LASTEXITCODE -eq 0
}

function Start-DockerDesktopIfNeeded {
    if (Test-DockerEngine) {
        return
    }

    $desktopPath = Get-DockerDesktopExecutable
    if (-not $desktopPath) {
        throw "Docker Desktop is installed but its launcher was not found. Open Docker Desktop manually and retry."
    }

    $desktopProcess = Get-Process -Name "Docker Desktop" -ErrorAction SilentlyContinue
    if (-not $desktopProcess) {
        Write-Status "Starting Docker Desktop."
        Start-Process -FilePath $desktopPath
    }

    Write-Status "Waiting for the Docker engine (up to 5 minutes)."
    for ($attempt = 0; $attempt -lt 60; $attempt++) {
        Start-Sleep -Seconds 5
        if (Test-DockerEngine) {
            return
        }
    }

    throw "Docker engine did not become ready. Check Docker Desktop, WSL 2, and virtualization, then run deploy.bat again."
}

function Invoke-Docker {
    param([string[]]$Arguments)

    $ErrorActionPreference = "Continue"
    $commandArguments = $Arguments
    if (
        $script:ComposeEnvOverride -and
        $Arguments.Count -gt 1 -and
        $Arguments[0] -eq "compose"
    ) {
        $commandArguments = @(
            "compose",
            "--env-file",
            (Join-Path $script:ProjectRoot ".env"),
            "--env-file",
            $script:ComposeEnvOverride
        )
        if ($Arguments.Count -gt 1) {
            $commandArguments += $Arguments[1..($Arguments.Count - 1)]
        }
    }

    if ($script:StartupMode) {
        & $script:DockerPath @commandArguments *> $null
    }
    else {
        & $script:DockerPath @commandArguments
    }

    if ($LASTEXITCODE -ne 0) {
        $command = "docker " + ($commandArguments -join " ")
        throw "$command failed with exit code $LASTEXITCODE."
    }
}

function New-ComposeEnvironmentOverride {
    $path = Join-Path $env:TEMP (
        "enrollment-deploy-{0}.env" -f [guid]::NewGuid().ToString("N")
    )
    $stream = [System.IO.File]::Open(
        $path,
        [System.IO.FileMode]::CreateNew,
        [System.IO.FileAccess]::Write,
        [System.IO.FileShare]::None
    )
    try {
        $writer = [System.IO.StreamWriter]::new(
            $stream,
            [System.Text.Encoding]::ASCII
        )
        try {
            $writer.WriteLine("ADMIN_INITIAL_PASSWORD=")
            $writer.Flush()
        }
        finally {
            $writer.Dispose()
        }
    }
    finally {
        $stream.Dispose()
    }

    return $path
}

function Get-DotEnvValue {
    param(
        [string]$Path,
        [string]$Name
    )

    $pattern = "^\s*" + [regex]::Escape($Name) + "\s*=\s*(.*?)\s*$"
    foreach ($line in Get-Content -LiteralPath $Path) {
        $match = [regex]::Match($line, $pattern)
        if ($match.Success) {
            $value = $match.Groups[1].Value.Trim()
            if (
                ($value.StartsWith('"') -and $value.EndsWith('"')) -or
                ($value.StartsWith("'") -and $value.EndsWith("'"))
            ) {
                $value = $value.Substring(1, $value.Length - 2)
            }
            return $value
        }
    }

    return $null
}

function Test-PublicDomain {
    param([string]$Domain)

    if ([string]::IsNullOrWhiteSpace($Domain)) {
        return $false
    }

    return [System.Uri]::CheckHostName($Domain.Trim()) -eq [System.UriHostNameType]::Dns
}

function New-AppSecret {
    $bytes = New-Object byte[] 48
    $generator = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $generator.GetBytes($bytes)
    }
    finally {
        $generator.Dispose()
    }

    return [System.BitConverter]::ToString($bytes).Replace("-", "").ToLowerInvariant()
}

function Initialize-EnvironmentFile {
    $environmentPath = Join-Path $script:ProjectRoot ".env"
    if (Test-Path -LiteralPath $environmentPath) {
        Write-Status "Keeping the existing .env file unchanged."
    }
    else {
        if ($script:StartupMode) {
            throw "The .env file is missing. Run deploy.bat interactively to configure deployment."
        }

        do {
            $domain = (Read-Host "Public domain for HTTPS (for example workbook.example.com)").Trim()
            if (-not (Test-PublicDomain $domain)) {
                Write-Host "Enter a public DNS hostname without https://, a port, or a path."
            }
        } while (-not (Test-PublicDomain $domain))

        $secret = New-AppSecret
        $lines = @(
            "DOMAIN=$domain",
            "APP_SECRET_KEY=$secret",
            "ADMIN_INITIAL_PASSWORD="
        )

        $stream = $null
        $writer = $null
        try {
            $stream = [System.IO.File]::Open(
                $environmentPath,
                [System.IO.FileMode]::CreateNew,
                [System.IO.FileAccess]::Write,
                [System.IO.FileShare]::None
            )
            $writer = [System.IO.StreamWriter]::new(
                $stream,
                [System.Text.Encoding]::ASCII
            )
            foreach ($line in $lines) {
                $writer.WriteLine($line)
            }
            $writer.Flush()
        }
        catch [System.IO.IOException] {
            if (-not (Test-Path -LiteralPath $environmentPath)) {
                throw
            }
            Write-Status "The .env file appeared during setup; keeping it unchanged."
        }
        finally {
            if ($writer) {
                $writer.Dispose()
            }
            elseif ($stream) {
                $stream.Dispose()
            }
        }
    }

    $domain = Get-DotEnvValue -Path $environmentPath -Name "DOMAIN"
    if (-not (Test-PublicDomain $domain)) {
        throw "DOMAIN in .env is missing or invalid. Edit .env and run deploy.bat again."
    }

    $secret = Get-DotEnvValue -Path $environmentPath -Name "APP_SECRET_KEY"
    if (
        [string]::IsNullOrWhiteSpace($secret) -or
        $secret.Length -lt 32 -or
        $secret -eq "replace-with-a-long-random-secret"
    ) {
        throw "APP_SECRET_KEY in .env is missing or too short. Set a random secret of at least 32 characters, then retry."
    }

    return [pscustomobject]@{
        Domain = $domain
        AppSecretKey = $secret
    }
}

function Convert-SecureStringToPlainText {
    param([System.Security.SecureString]$Value)

    $pointer = [IntPtr]::Zero
    try {
        $pointer = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($Value)
        return [System.Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer)
    }
    finally {
        if ($pointer -ne [IntPtr]::Zero) {
            [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer)
        }
        $Value.Dispose()
    }
}

function Read-InitialAdminPassword {
    if ($script:StartupMode) {
        return ""
    }

    Write-Host "This password initializes admin only when the database has no admin account."
    Write-Host "Leave it blank if the database is already initialized."
    $securePassword = Read-Host "Initial admin password" -AsSecureString
    $password = Convert-SecureStringToPlainText $securePassword
    if ([string]::IsNullOrEmpty($password)) {
        return ""
    }

    if ($password.Length -lt 12 -or $password.Length -gt 1024) {
        $password = $null
        throw "The initial admin password must contain 12 to 1024 characters."
    }

    $secureConfirmation = Read-Host "Confirm initial admin password" -AsSecureString
    $confirmation = Convert-SecureStringToPlainText $secureConfirmation
    if ($password -cne $confirmation) {
        $password = $null
        $confirmation = $null
        throw "The passwords do not match."
    }

    $confirmation = $null
    return $password
}

function Wait-ForAppHealth {
    $ErrorActionPreference = "Continue"
    Write-Status "Waiting for the app health check (up to 3 minutes)."
    for ($attempt = 0; $attempt -lt 36; $attempt++) {
        $containerId = & $script:DockerPath compose ps -q app 2>$null
        if ($LASTEXITCODE -eq 0 -and $containerId) {
            $health = & $script:DockerPath inspect --format '{{.State.Health.Status}}' $containerId 2>$null
            if ($LASTEXITCODE -eq 0 -and $health -eq "healthy") {
                return
            }
        }
        Start-Sleep -Seconds 5
    }

    if (-not $script:StartupMode) {
        Write-Host "Recent app logs:"
        & $script:DockerPath compose logs --tail 30 app
    }
    throw "The app did not become healthy. Check Docker Desktop and the app logs before retrying."
}

function Wait-ForCaddy {
    $ErrorActionPreference = "Continue"
    Write-Status "Waiting for Caddy to start."
    for ($attempt = 0; $attempt -lt 36; $attempt++) {
        $containerId = & $script:DockerPath compose ps -q caddy 2>$null
        if ($LASTEXITCODE -eq 0 -and $containerId) {
            $state = & $script:DockerPath inspect --format '{{.State.Status}}' $containerId 2>$null
            if ($LASTEXITCODE -eq 0 -and $state -eq "running") {
                return
            }
        }
        Start-Sleep -Seconds 5
    }

    if (-not $script:StartupMode) {
        Write-Host "Recent Caddy logs:"
        & $script:DockerPath compose logs --tail 30 caddy
    }
    throw "Caddy did not start. Check Docker Desktop, ports 80/443, and the Caddy logs."
}

function Set-StartupShortcut {
    $confirmation = Read-Host "Type Y to start Docker and this deployment after your Windows sign-in"
    if ($confirmation -cne "Y") {
        Write-Host "Automatic startup was not configured."
        return
    }

    $startupDirectory = [Environment]::GetFolderPath("Startup")
    $shortcutPath = Join-Path $startupDirectory "Enrollment Workbook Docker.lnk"
    $powershellPath = Join-Path $PSHOME "powershell.exe"
    $scriptPath = Join-Path $script:ProjectRoot "deploy.ps1"
    $shell = New-Object -ComObject WScript.Shell
    $shortcut = $shell.CreateShortcut($shortcutPath)
    $shortcut.TargetPath = $powershellPath
    $shortcut.Arguments = (
        '-NoLogo -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "{0}" -Startup' -f $scriptPath
    )
    $shortcut.WorkingDirectory = $script:ProjectRoot
    $shortcut.WindowStyle = 7
    $shortcut.Description = "Starts Docker Desktop and the enrollment workbook services."
    $shortcut.Save()

    Write-Host "Automatic startup is configured for this Windows user."
    Write-Host "To disable it, remove 'Enrollment Workbook Docker' from shell:startup."
}

try {
    Set-Location -LiteralPath $script:ProjectRoot
    $env:ADMIN_INITIAL_PASSWORD = ""

    $script:DockerPath = Get-DockerExecutable
    if (-not $script:DockerPath) {
        Install-DockerDesktop
    }

    Start-DockerDesktopIfNeeded
    Invoke-Docker -Arguments @("compose", "version")

    $deployment = Initialize-EnvironmentFile
    $domain = $deployment.Domain
    $env:DOMAIN = $deployment.Domain
    $env:APP_SECRET_KEY = $deployment.AppSecretKey
    $script:ComposeEnvOverride = New-ComposeEnvironmentOverride
    Invoke-Docker -Arguments @("compose", "config", "--quiet")
    if (-not $Startup) {
        $bootstrapPassword = Read-InitialAdminPassword
        $env:ADMIN_INITIAL_PASSWORD = $bootstrapPassword
    }
    else {
        $env:ADMIN_INITIAL_PASSWORD = ""
    }

    if ($Startup) {
        Invoke-Docker -Arguments @("compose", "up", "-d")
        Wait-ForAppHealth
        Wait-ForCaddy
        Write-Status "Docker services are running after Windows sign-in."
    }
    else {
        Invoke-Docker -Arguments @("compose", "up", "--build", "-d")
        $initialStartupError = $null
        try {
            Wait-ForAppHealth
            Wait-ForCaddy
        }
        catch {
            $initialStartupError = $_.Exception.Message
        }

        $hasBootstrapPassword = -not [string]::IsNullOrEmpty($bootstrapPassword)
        $env:ADMIN_INITIAL_PASSWORD = ""
        $bootstrapPassword = $null
        if ($hasBootstrapPassword) {
            try {
                Invoke-Docker -Arguments @("compose", "up", "-d", "--force-recreate", "app")
                Wait-ForAppHealth
            }
            catch {
                throw "Could not clear the bootstrap password from the app container: $($_.Exception.Message)"
            }
        }
        if ($initialStartupError) {
            throw $initialStartupError
        }
        Wait-ForCaddy

        Write-Host ""
        Write-Host "Deployment is healthy: https://$domain"
        Write-Host "Ensure public DNS points here and inbound ports 80 and 443 are reachable."
        Write-Host "Caddy may need a few minutes to obtain its HTTPS certificate."
        Set-StartupShortcut
    }
}
catch {
    $safeMessage = $_.Exception.Message
    Write-StartupLog "Deployment startup failed: $safeMessage"
    if ($Startup) {
        exit 1
    }

    Write-Host ""
    Write-Host "Deployment did not complete: $safeMessage" -ForegroundColor Red
    exit 1
}
finally {
    $env:ADMIN_INITIAL_PASSWORD = ""
    $bootstrapPassword = $null
    if (
        $script:ComposeEnvOverride -and
        (Test-Path -LiteralPath $script:ComposeEnvOverride -PathType Leaf)
    ) {
        Remove-Item -LiteralPath $script:ComposeEnvOverride -Force
    }
}
