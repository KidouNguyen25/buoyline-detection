<#
Cai thuat toan Day phao v11 vao MOI profile QGIS3/QGIS4 cua nguoi dung hien tai.

Chinh sach an toan:
- Moi profile la mot giao dich rieng: kiem tra toan bo dich truoc, chi ghi khi
  toan bo dich hop le. Xung dot o mot tep => bo qua ca profile, khong ghi tep nao.
- Khong bao gio ghi de tep khac noi dung (tep nguoi dung tu sua duoc giu lai).
- Cai lai cung phien ban la thao tac khong doi: tep trung hash duoc bo qua.
- Khong tim thay profile nao => bao loi, vi khong co gi de cai.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string]$PayloadRoot,
    [string]$QgisRoot = (Join-Path $env:APPDATA 'QGIS'),
    [string]$LogDirectory = '',
    [string]$LogPath = '',
    [switch]$WhatIfOnly
)

$ErrorActionPreference = 'Stop'

$PrivateDir = '_dayphao_v11_private'
$Marker = 'dayphao-v11-install-manifest.json'
$LogRoot = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) 'logs'
if ($LogDirectory) { $LogRoot = $LogDirectory }
if ($LogPath) {
    $TranscriptPath = $LogPath
    $LogRoot = Split-Path -Parent $LogPath
} else {
    $TranscriptPath = Join-Path $LogRoot ("install_profiles-{0}.log" -f (Get-Date -Format 'yyyyMMdd-HHmmssfff'))
}
$TranscriptStarted = $false
try {
    New-Item -ItemType Directory -Path $LogRoot -Force | Out-Null
    Start-Transcript -LiteralPath $TranscriptPath -Force | Out-Null
    $TranscriptStarted = $true
} catch {
    Write-Warning "Could not start transcript: $($_.Exception.Message)"
}
Write-Host "LOG FILE: $TranscriptPath"

function Get-ErrorType([string]$Message) {
    switch -Regex ($Message) {
        'Missing installer payload'      { return 'Missing installer files' }
        'No QGIS profiles found'         { return 'No QGIS profile found' }
        'Could not install any QGIS'     { return 'All QGIS profiles blocked (file conflict)' }
        'Checksum mismatch'              { return 'File copy verification failed (checksum)' }
        'Access to the path|UnauthorizedAccess|denied' { return 'Permission denied (run as administrator)' }
        'Could not find a part of the path|being used by another process' { return 'File system error' }
        default                          { return 'Unexpected error' }
    }
}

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

function Get-PayloadItems([string]$Root) {
    $items = @(
        [PSCustomObject]@{ Source = (Join-Path $Root 'buoy_line_detector_v11.py'); Relative = 'buoy_line_detector_v11.py' },
        [PSCustomObject]@{ Source = (Join-Path $Root "_private\buoy_line_detector_v8.py.txt"); Relative = (Join-Path $PrivateDir 'buoy_line_detector_v8.py.txt') },
        [PSCustomObject]@{ Source = (Join-Path $Root "_private\buoy_line_detector_algorithm_ver3.py.txt"); Relative = (Join-Path $PrivateDir 'buoy_line_detector_algorithm_ver3.py.txt') },
        [PSCustomObject]@{ Source = (Join-Path $Root $Marker); Relative = $Marker }
    )
    foreach ($item in $items) {
        if (-not (Test-Path -LiteralPath $item.Source -PathType Leaf)) {
            throw "Missing installer payload file: $($item.Source)"
        }
    }
    return $items
}

function Test-ManifestFilesMatch([string]$Source, [string]$Destination) {
    try {
        $sourceManifest = Get-Content -LiteralPath $Source -Raw | ConvertFrom-Json
        $destinationManifest = Get-Content -LiteralPath $Destination -Raw | ConvertFrom-Json
        if ($sourceManifest.package -ne $destinationManifest.package -or
            $sourceManifest.algorithm -ne $destinationManifest.algorithm -or
            $sourceManifest.version -ne $destinationManifest.version) {
            return $false
        }
        $sourceFiles = @($sourceManifest.files.PSObject.Properties)
        $destinationFiles = @($destinationManifest.files.PSObject.Properties)
        if ($sourceFiles.Count -ne $destinationFiles.Count) { return $false }
        foreach ($sourceFile in $sourceFiles) {
            $destinationFile = $destinationFiles | Where-Object { $_.Name -eq $sourceFile.Name } | Select-Object -First 1
            if (-not $destinationFile -or $destinationFile.Value -ne $sourceFile.Value) {
                return $false
            }
        }
        return $true
    } catch {
        return $false
    }
}

function Get-QgisProfiles([string]$Root) {
    $profiles = @()
    foreach ($family in @('QGIS3', 'QGIS4')) {
        $profilesRoot = Join-Path (Join-Path $Root $family) 'profiles'
        if (-not (Test-Path -LiteralPath $profilesRoot -PathType Container)) { continue }
        foreach ($dir in @(Get-ChildItem -LiteralPath $profilesRoot -Directory -ErrorAction Stop)) {
            $profiles += [PSCustomObject]@{
                Family  = $family
                Name    = $dir.Name
                Scripts = (Join-Path $dir.FullName 'processing\scripts')
            }
        }
    }
    return $profiles
}

try {
$payload = Get-PayloadItems $PayloadRoot
$profiles = @(Get-QgisProfiles $QgisRoot)

if ($profiles.Count -eq 0) {
    throw "No QGIS profiles found in '$QgisRoot'. Open QGIS once, close it, then run the installer again."
}

$installed = 0
$skipped = @()

foreach ($profile in $profiles) {
    $label = "$($profile.Family)/$($profile.Name)"
    $plan = @()
    $conflict = $null

    # Giai doan 1 - kiem tra toan bo dich cua profile nay truoc khi ghi bat ky tep nao.
    foreach ($item in $payload) {
        $destination = Join-Path $profile.Scripts $item.Relative
        $state = 'write'
        if (Test-Path -LiteralPath $destination -PathType Container) {
            $conflict = "$destination is a directory, not a file"
            break
        }
        if (Test-Path -LiteralPath $destination -PathType Leaf) {
            if ((Get-Sha256 $item.Source) -eq (Get-Sha256 $destination)) {
                $state = 'keep'
            } elseif ($item.Relative -eq $Marker -and (Test-ManifestFilesMatch $item.Source $destination)) {
                $state = 'write'
            } else {
                $conflict = "File already exists with different content: $destination"
                break
            }
        }
        $plan += [PSCustomObject]@{ Source = $item.Source; Destination = $destination; State = $state }
    }

    if ($conflict) {
        $skipped += "$label ($conflict)"
        Write-Warning "Skipping profile $label because $conflict. No files in this profile were changed."
        continue
    }

    # Giai doan 2 - ghi. Moi tep ghi ra ban tam roi doi cho, tranh tep ghi do dang.
    $written = @()
    try {
        foreach ($step in $plan) {
            if ($step.State -eq 'keep') { continue }
            if ($WhatIfOnly) { Write-Host "Would install: $($step.Destination)"; continue }
            $parent = Split-Path -Parent $step.Destination
            if (-not (Test-Path -LiteralPath $parent -PathType Container)) {
                New-Item -ItemType Directory -Path $parent -Force | Out-Null
            }
            # Hau to ngan: ten tam dai lam duong dan vuot 260 ky tu tren profile sau.
            $temporary = "$($step.Destination).dpqtmp"
            # Never overwrite an existing temporary file, even if it looks like ours.
            [System.IO.File]::Copy($step.Source, $temporary, $false)
            try {
                Move-Item -LiteralPath $temporary -Destination $step.Destination -Force
            } finally {
                if (Test-Path -LiteralPath $temporary -PathType Leaf) {
                    Remove-Item -LiteralPath $temporary -Force
                }
            }
            # Register newly published files before verification so checksum failure rolls them back.
            # Existing manifest replacement is a separate transaction concern.
            $written += $step.Destination
            if ((Get-Sha256 $step.Source) -ne (Get-Sha256 $step.Destination)) {
                throw "Checksum mismatch after copy: $($step.Destination)"
            }
        }
    } catch {
        foreach ($path in $written) {
            if (Test-Path -LiteralPath $path -PathType Leaf) { Remove-Item -LiteralPath $path -Force }
        }
        $skipped += "$label ($($_.Exception.Message))"
        Write-Warning "Installation failed for profile ${label}: $($_.Exception.Message). Rolled back changes."
        continue
    }

    $installed++
    Write-Host "Installed profile $label"
}

if ($installed -eq 0) {
    throw "Could not install any QGIS profile. Details: $($skipped -join '; ')"
}

Write-Host "Completed: installed $installed QGIS profile(s)."
if ($skipped.Count -gt 0) {
    Write-Host "Skipped $($skipped.Count) profile(s): $($skipped -join '; ')"
}
Write-Host "Restart QGIS, then open Processing Toolbox to use the algorithm."
if ($TranscriptStarted) { Stop-Transcript | Out-Null }
} catch {
    $msg = $_.Exception.Message
    Write-Host "ERROR TYPE: $(Get-ErrorType $msg)"
    Write-Host "ERROR: $msg"
    Write-Host "LOG FILE: $TranscriptPath"
    if ($TranscriptStarted) { Stop-Transcript | Out-Null }
    exit 1
}
