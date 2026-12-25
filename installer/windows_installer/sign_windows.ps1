<#
.SYNOPSIS
Sign Windows executables or installers with Authenticode using GitHub Actions secrets or environment variables.

.DESCRIPTION
Reads base64-encoded PKCS#12 certificate data from WINDOWS_CERT_PFX_BASE64 and the certificate password
from WINDOWS_CERT_PASSWORD. When credentials are not configured, skips signing unless -RequireSigning
is specified, allowing unsigned local development builds to proceed.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true, Position = 0)]
    [string[]]$TargetPaths,

    [switch]$RequireSigning
)

$ErrorActionPreference = "Stop"

$certBase64 = $env:WINDOWS_CERT_PFX_BASE64
$certPassword = $env:WINDOWS_CERT_PASSWORD
$timestampUrl = if ($env:WINDOWS_TIMESTAMP_URL) { $env:WINDOWS_TIMESTAMP_URL } else { "http://timestamp.digicert.com" }

if ([string]::IsNullOrWhiteSpace($certBase64) -or [string]::IsNullOrWhiteSpace($certPassword)) {
    if ($RequireSigning) {
        throw "Windows code signing credentials (WINDOWS_CERT_PFX_BASE64 and WINDOWS_CERT_PASSWORD) are required but not configured."
    }
    Write-Output "Windows code signing skipped: WINDOWS_CERT_PFX_BASE64 / WINDOWS_CERT_PASSWORD not set (unsigned build)."
    exit 0
}

function Find-SignTool {
    $cmd = Get-Command signtool.exe -ErrorAction SilentlyContinue
    if ($cmd) {
        return $cmd.Source
    }
    $kitsRoot = "${env:ProgramFiles(x86)}\Windows Kits\10\bin"
    if (Test-Path $kitsRoot) {
        $found = Get-ChildItem -Path $kitsRoot -Filter "signtool.exe" -Recurse -ErrorAction SilentlyContinue |
            Where-Object { $_.FullName -match "\\x64\\signtool\.exe$" } |
            Sort-Object FullName -Descending |
            Select-Object -First 1
        if ($found) {
            return $found.FullName
        }
    }
    throw "signtool.exe not found. Install the Windows 10/11 SDK or add signtool.exe to PATH."
}

$signTool = Find-SignTool
$tempPfx = Join-Path ([System.IO.Path]::GetTempPath()) ("ck_sign_" + [System.Guid]::NewGuid().ToString("N") + ".pfx")

try {
    [System.IO.File]::WriteAllBytes($tempPfx, [System.Convert]::FromBase64String($certBase64.Trim()))

    foreach ($target in $TargetPaths) {
        if (-not (Test-Path $target)) {
            throw "Signing target not found: $target"
        }
        $resolved = (Resolve-Path $target).Path
        Write-Output "Signing $resolved ..."
        & $signTool sign /fd SHA256 /tr $timestampUrl /td SHA256 /f $tempPfx /p $certPassword $resolved
        if ($LASTEXITCODE -ne 0) {
            throw "signtool sign failed for $resolved with exit code $LASTEXITCODE"
        }

        Write-Output "Verifying Authenticode signature on $resolved ..."
        & $signTool verify /pa $resolved
        if ($LASTEXITCODE -ne 0) {
            throw "signtool verify failed for $resolved with exit code $LASTEXITCODE"
        }
    }
}
finally {
    if (Test-Path $tempPfx) {
        Remove-Item -Path $tempPfx -Force -ErrorAction SilentlyContinue
    }
}
