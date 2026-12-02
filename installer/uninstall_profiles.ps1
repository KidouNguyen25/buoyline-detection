<#
Safely remove only DayPhao files that still match the installed payload hashes.
User-modified files are retained. This script is designed for Windows PowerShell 5.1.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)] [string]$PayloadRoot,
    [string]$QgisRoot = (Join-Path $env:APPDATA 'QGIS'),
    [string]$LogDirectory = '',
    [string]$LogPath = ''
)

$ErrorActionPreference = 'Stop'
$Marker = 'dayphao-v11-install-manifest.json'
$PrivateDir = '_dayphao_v11_private'
$LogRoot = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) 'logs'
if ($LogDirectory) { $LogRoot = $LogDirectory }
if ($LogPath) {
    $TranscriptPath = $LogPath
    $LogRoot = Split-Path -Parent $LogPath
} else {
    $TranscriptPath = Join-Path $LogRoot ("uninstall_profiles-{0}.log" -f (Get-Date -Format 'yyyyMMdd-HHmmssfff'))
}

$TranscriptStarted = $false
try {
    if ($LogRoot) { New-Item -ItemType Directory -Path $LogRoot -Force | Out-Null }
    Start-Transcript -LiteralPath $TranscriptPath -Force | Out-Null
    $TranscriptStarted = $true
} catch {
    Write-Warning "Could not start transcript: $($_.Exception.Message)"
}
Write-Host "LOG FILE: $TranscriptPath"

function Get-Sha256([string]$Path) {
    $algorithm = [System.Security.Cryptography.SHA256]::Create()
    try {
        $stream = [System.IO.File]::OpenRead($Path)
        try {
            return ([System.BitConverter]::ToString($algorithm.ComputeHash($stream))).Replace('-', '')
        } finally {
            $stream.Dispose()
        }
    } finally {
        $algorithm.Dispose()
    }
}

function Get-QgisProfiles([string]$Root) {
    $profiles = @()
    foreach ($family in @('QGIS3', 'QGIS4')) {
        $profilesRoot = Join-Path (Join-Path $Root $family) 'profiles'
        if (-not (Test-Path -LiteralPath $profilesRoot -PathType Container)) { continue }
        foreach ($dir in @(Get-ChildItem -LiteralPath $profilesRoot -Directory -ErrorAction Stop)) {
            $profiles += [PSCustomObject]@{
                Family = $family
                Name = $dir.Name
                Scripts = Join-Path $dir.FullName 'processing\scripts'
            }
        }
    }
    return $profiles
}

function Get-PayloadItems([string]$Root) {
    $items = @(
        [PSCustomObject]@{ Source = Join-Path $Root 'buoy_line_detector_v11.py'; Relative = 'buoy_line_detector_v11.py' },
        [PSCustomObject]@{ Source = Join-Path $Root '_private\buoy_line_detector_v8.py.txt'; Relative = Join-Path $PrivateDir 'buoy_line_detector_v8.py.txt' },
        [PSCustomObject]@{ Source = Join-Path $Root '_private\buoy_line_detector_algorithm_ver3.py.txt'; Relative = Join-Path $PrivateDir 'buoy_line_detector_algorithm_ver3.py.txt' },
        [PSCustomObject]@{ Source = Join-Path $Root $Marker; Relative = $Marker }
    )
    foreach ($item in $items) {
        if (-not (Test-Path -LiteralPath $item.Source -PathType Leaf)) {
            throw "Missing installer payload file: $($item.Source)"
        }
    }
    return $items
}

try {
    if (-not (Test-Path -LiteralPath $PayloadRoot -PathType Container)) {
        throw "Payload directory not found: $PayloadRoot"
    }
    $payload = @(Get-PayloadItems $PayloadRoot)
    $profiles = @(Get-QgisProfiles $QgisRoot)
    $removed = 0
    $preserved = @()

    foreach ($profile in $profiles) {
        $label = "$($profile.Family)/$($profile.Name)"
        foreach ($item in $payload) {
            $destination = Join-Path $profile.Scripts $item.Relative
            if (-not (Test-Path -LiteralPath $destination -PathType Leaf)) { continue }

            if ((Get-Sha256 $item.Source) -eq (Get-Sha256 $destination)) {
                Remove-Item -LiteralPath $destination -Force
                $removed++
                Write-Host "Removed managed file: $label/$($item.Relative)"
            } else {
                $preserved += "$label/$($item.Relative)"
                Write-Warning "Preserving modified user file: $label/$($item.Relative)"
            }
        }

        $privatePath = Join-Path $profile.Scripts $PrivateDir
        if (Test-Path -LiteralPath $privatePath -PathType Container) {
            $remaining = @(Get-ChildItem -LiteralPath $privatePath -Force -ErrorAction SilentlyContinue)
            if ($remaining.Count -eq 0) {
                Remove-Item -LiteralPath $privatePath -Force
            }
        }
    }

    Write-Host "Completed: removed $removed managed file(s) from $($profiles.Count) QGIS profile(s)."
    if ($preserved.Count -gt 0) {
        Write-Host "Preserved $($preserved.Count) modified file(s): $($preserved -join '; ')"
    }
    if ($TranscriptStarted) { Stop-Transcript | Out-Null }
    exit 0
} catch {
    $message = $_.Exception.Message
    Write-Host "ERROR TYPE: Uninstall failed"
    Write-Host "ERROR: $message"
    Write-Host "LOG FILE: $TranscriptPath"
    if ($TranscriptStarted) { Stop-Transcript | Out-Null }
    exit 1
}
