<#
Kiem tra va hoan thien moi truong truoc khi cai Day phao QGIS.

QGIS/GDAL la thanh phan cua ban cai QGIS. Neu thieu NumPy hoac OpenCV (cv2),
bo cai se dung pip de tai tu PyPI va kiem tra lai; can Internet.

    powershell -File preflight.ps1 [-QgisPython <duong_dan_python-qgis.bat>]
#>
[CmdletBinding()]
param(
    [string]$QgisPython = '',
    [string[]]$SearchRoots = @(),
    [string]$LogPath = '',
    [string]$Wheelhouse = ''
)

$ErrorActionPreference = 'Stop'
$TranscriptStarted = $false
if ($LogPath) {
        Write-Host "Preflight log path: $LogPath"
    try {
        $logParent = Split-Path -Parent $LogPath
        if ($logParent) { New-Item -ItemType Directory -Path $logParent -Force | Out-Null }
        Start-Transcript -LiteralPath $LogPath -Force -ErrorAction Stop | Out-Null
        $TranscriptStarted = $true
    } catch {
        Write-Warning "Failed to write preflight log at '$LogPath': $($_.Exception.Message)"
    }
}

function Stop-PreflightTranscript {
    if ($script:TranscriptStarted) {
        Stop-Transcript | Out-Null
        $script:TranscriptStarted = $false
    }
}

function Find-QgisPython([string[]]$Roots) {
    $found = @()
    foreach ($root in $Roots) {
        if (-not $root) { continue }
        if (-not (Test-Path -LiteralPath $root -PathType Container)) { continue }
        # Bat ca 'QGIS 3.x' lan 'QGIS 4.x' lan OSGeo4W: chi can co python-qgis*.bat.
        $found += @(
            Get-ChildItem -LiteralPath $root -Directory -ErrorAction SilentlyContinue |
                ForEach-Object {
                    Get-ChildItem -Path (Join-Path $_.FullName 'bin\python-qgis*.bat') -File -ErrorAction SilentlyContinue
                }
        )
        $found += @(Get-ChildItem -Path (Join-Path $root 'bin\python-qgis*.bat') -File -ErrorAction SilentlyContinue)
    }
    return @($found | Sort-Object FullName -Descending | Select-Object -ExpandProperty FullName -Unique)
}

function Invoke-QgisPython([string]$Python, [string[]]$Arguments) {
    $code = -1
    $stdout = ''
    $stderr = ''
    try {
        $quotedArguments = @(
            $Arguments | ForEach-Object {
                $value = [string]$_
                if ($value -match '[\s"]') {
                    '"' + $value.Replace('"', '\"') + '"'
                } else {
                    $value
                }
            }
        ) -join ' '

        $startInfo = New-Object System.Diagnostics.ProcessStartInfo
        if ([System.IO.Path]::GetExtension($Python) -match '^\.(bat|cmd)$') {
            # QGIS launchers are batch files; run them through cmd.exe explicitly.
            $startInfo.FileName = $env:ComSpec
            $startInfo.Arguments = '/d /c call "' + $Python + '" ' + $quotedArguments
        } else {
            $startInfo.FileName = $Python
            $startInfo.Arguments = $quotedArguments
        }
        $startInfo.UseShellExecute = $false
        $startInfo.CreateNoWindow = $true
        $startInfo.RedirectStandardOutput = $true
        $startInfo.RedirectStandardError = $true

        $process = New-Object System.Diagnostics.Process
        $process.StartInfo = $startInfo
        if (-not $process.Start()) {
            throw "Could not start QGIS Python: $Python"
        }
        $stdoutTask = $process.StandardOutput.ReadToEndAsync()
        $stderrTask = $process.StandardError.ReadToEndAsync()
        $process.WaitForExit()
        $stdout = $stdoutTask.Result
        $stderr = $stderrTask.Result
        $code = $process.ExitCode
        $process.Dispose()
    } catch {
        $code = -1
        $stderr = ($stderr + [Environment]::NewLine + $_.Exception.Message).Trim()
    }
    return [PSCustomObject]@{ Code = $code; Stdout = $stdout; Stderr = $stderr }
}

function Test-QgisImports([string]$Python) {
    $probeFile = [System.IO.Path]::Combine([System.IO.Path]::GetTempPath(), "dayphao-preflight-$([guid]::NewGuid().ToString('N')).py")
    [System.IO.File]::WriteAllText($probeFile, @'
import qgis.core, numpy, cv2
print("QGIS=" + qgis.core.Qgis.QGIS_VERSION)
print("NUMPY=" + numpy.__version__)
print("CV2=" + cv2.__version__)
'@, [System.Text.UTF8Encoding]::new($false))
    try {
        return Invoke-QgisPython -Python $Python -Arguments @($probeFile)
    } finally {
        Remove-Item -LiteralPath $probeFile -Force -ErrorAction SilentlyContinue
    }
}

function Failure-Reason($Result) {
    $lines = @((($Result.Stderr + [Environment]::NewLine + $Result.Stdout) -split "`r?`n") | Where-Object { $_ })
    if ($lines.Count -gt 0) { return $lines[-1] }
    return "exit code $($Result.Code)"
}

function Get-ErrorType([string]$Message) {
    switch -Regex ($Message) {
        'No QGIS installation found'                    { return 'QGIS installation not found' }
        'No module named .*qgis'                        { return 'QGIS Python unavailable' }
        'No module named .*numpy|No module named .*cv2'  { return 'Required Python package missing' }
        'Failed to install packages from Internet'      { return 'Internet package installation failed' }
        'file does not exist'                           { return 'QGIS Python launcher missing' }
        default                                         { return 'Unexpected preflight error' }
    }
}

if (-not $SearchRoots -or $SearchRoots.Count -eq 0) {
    $SearchRoots = @(
        $env:ProgramFiles,
        ${env:ProgramFiles(x86)},
        'C:\OSGeo4W',
        'C:\OSGeo4W64',
        (Join-Path $env:LOCALAPPDATA 'Programs')
    )
}

$candidates = if ($QgisPython) { @($QgisPython) } else { Find-QgisPython $SearchRoots }
if ($candidates.Count -eq 0) {
    $message = "No QGIS installation found. Install QGIS (version 3.x or 4.x), then run the Buoy Line installer again."
    Write-Host "ERROR TYPE: QGIS installation not found"
    Write-Host "ERROR: $message"
    Write-Host "LOG FILE: $LogPath"
    Write-Error $message
    Stop-PreflightTranscript
    exit 2
}

$failures = @()
$passed = @()
foreach ($python in $candidates) {
    if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
        $failures += "$python : file does not exist"
        continue
    }
    $result = Test-QgisImports $python
    for ($attempt = 0; $attempt -lt 2 -and $result.Code -ne 0; $attempt++) {
        $detail = $result.Stderr + [Environment]::NewLine + $result.Stdout
        $packages = @()
        if (
            $detail.IndexOf("No module named 'numpy'", [System.StringComparison]::OrdinalIgnoreCase) -ge 0 -or
            $detail.IndexOf('No module named "numpy"', [System.StringComparison]::OrdinalIgnoreCase) -ge 0
        ) {
            $packages += 'numpy'
        }
        if (
            $detail.IndexOf("No module named 'cv2'", [System.StringComparison]::OrdinalIgnoreCase) -ge 0 -or
            $detail.IndexOf('No module named "cv2"', [System.StringComparison]::OrdinalIgnoreCase) -ge 0
        ) {
            $packages += 'opencv-python-headless'
        }
        if ($packages.Count -eq 0) {
            $failures += "$python : $(Failure-Reason $result)"
            break
        }
        # Build the complete argument array before invoking the .bat launcher.
        # Passing `+ $packages` after the command call leaves package names out of
        # Start-Process, causing pip to receive no requirement at all.
        $baseInstallArgs = @(
            '-m', 'pip', 'install', '--disable-pip-version-check', '--only-binary=:all:',
            '--upgrade'
        )

        # Prefer a bundled wheel. During normal use it is a sibling directory of
        # this script; the Inno Setup bootstrap passes its temporary extraction
        # directory via -Wheelhouse. Internet remains a fallback for a missing
        # dependency that was not bundled (for example NumPy on a damaged QGIS).
        $wheelCandidates = @($Wheelhouse, (Join-Path $PSScriptRoot 'wheelhouse'), $PSScriptRoot) |
            Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Container) }
        $wheelDirectory = @(
            $wheelCandidates | Where-Object {
                @(Get-ChildItem -LiteralPath $_ -Filter '*.whl' -File -ErrorAction SilentlyContinue).Count -gt 0
            }
        ) | Select-Object -First 1

        $install = $null
        if ($wheelDirectory) {
            $offlineArgs = $baseInstallArgs + @('--no-index', '--find-links', $wheelDirectory) + $packages
            $install = Invoke-QgisPython -Python $python -Arguments $offlineArgs
            if ($install.Code -eq 0) {
                Write-Host "Installed packages from bundled wheelhouse: $python ($($packages -join ', '))"
            }
        }
        if ($null -eq $install -or $install.Code -ne 0) {
            $onlineArgs = $baseInstallArgs + $packages
            $install = Invoke-QgisPython -Python $python -Arguments $onlineArgs
            if ($install.Code -eq 0) {
                Write-Host "Installed packages from Internet: $python ($($packages -join ', '))"
            }
        }
        if ($install.Code -ne 0) {
            $failures += "$python : Failed to install packages from Internet ($($packages -join ', ')): $(Failure-Reason $install)"
            break
        }
        $result = Test-QgisImports $python
    }
    if ($result.Code -eq 0) {
        $passed += [PSCustomObject]@{ Python = $python; Output = $result.Stdout }
    } elseif (-not ($failures -match [regex]::Escape($python))) {
        $failures += "$python : $(Failure-Reason $result)"
    }
}

if ($failures.Count -gt 0 -or $passed.Count -ne $candidates.Count) {
    $failureText = $failures -join '; '
    Write-Host "ERROR TYPE: $(Get-ErrorType $failureText)"
    Write-Host "ERROR: $failureText"
    Write-Host "LOG FILE: $LogPath"
    Write-Error -ErrorAction Continue (
        "QGIS is missing required libraries (qgis.core, numpy, cv2), or the Python environment could not run.`n" +
        ($failures -join "`n")
    )
    Stop-PreflightTranscript
    exit 3
}

foreach ($item in $passed) {
    Write-Host "Requirements met: $($item.Python)"
    ($item.Output -split "`r?`n") | Where-Object { $_ } | ForEach-Object { Write-Host "  $_" }
}
Stop-PreflightTranscript
exit 0
