<#
Dung bo cai DayPhao_QGIS_Setup_v1.0.2.exe tu ma nguon trong repo.

    powershell -File installer\make_setup.ps1 [-Python <python.exe>] [-InnoCompiler <ISCC.exe>]

Quy trinh: build_payload.py -> ISCC -> SHA-256 -> quet chuoi duong dan may phat trien.
Khong co buoc nao nhap tay, chay lai cho cung ket qua neu ma nguon khong doi.
#>
[CmdletBinding()]
param(
    [string]$Python = '',
    [string]$InnoCompiler = '',
    [string]$OutputDir = '',
    [switch]$AllowDirty
)

$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
$repo = Split-Path $here -Parent
$payload = Join-Path $here 'build\payload'
if (-not $OutputDir) { $OutputDir = Join-Path $here 'build\installer' }

function Get-Sha256([string]$Path) {
    $algorithm = [System.Security.Cryptography.SHA256]::Create()
    try {
        $stream = [System.IO.File]::OpenRead($Path)
        try {
            return ([System.BitConverter]::ToString($algorithm.ComputeHash($stream))).Replace('-', '').ToLowerInvariant()
        } finally {
            $stream.Dispose()
        }
    } finally {
        $algorithm.Dispose()
    }
}

if (-not $Python) {
    foreach ($candidate in @('D:\06_Tools\Miniconda3\python.exe', 'python.exe', 'python')) {
        $command = Get-Command $candidate -ErrorAction SilentlyContinue
        if ($command) { $Python = $command.Source; break }
    }
}
if (-not $Python) { throw 'Không tìm thấy Python để chạy build_payload.py.' }

if (-not $InnoCompiler) {
    $known = @(
        (Join-Path $here 'toolchain\InnoSetup-6.7.3\ISCC.exe'),
        'D:\01_Projects\GIS_QGIS\SPOT6CageDetection\installer\toolchain\InnoSetup-6.7.3\ISCC.exe',
        (Join-Path ${env:ProgramFiles(x86)} 'Inno Setup 6\ISCC.exe'),
        (Join-Path $env:ProgramFiles 'Inno Setup 6\ISCC.exe')
    )
    foreach ($candidate in $known) {
        if ($candidate -and (Test-Path -LiteralPath $candidate -PathType Leaf)) { $InnoCompiler = $candidate; break }
    }
    if (-not $InnoCompiler) {
        $command = Get-Command iscc.exe -ErrorAction SilentlyContinue
        if ($command) { $InnoCompiler = $command.Source }
    }
}
if (-not $InnoCompiler -or -not (Test-Path -LiteralPath $InnoCompiler -PathType Leaf)) {
    throw 'Không tìm thấy Inno Setup Compiler (ISCC.exe). Truyền -InnoCompiler <đường dẫn>.'
}

Write-Host "Python       : $Python"
Write-Host "Inno Compiler: $InnoCompiler"

# 1 - payload tu ma nguon
$payloadArgs = @('--output', $payload, '--clean')
if ($AllowDirty) { $payloadArgs += '--allow-dirty' }
& $Python (Join-Path $here 'build_payload.py') @payloadArgs
if ($LASTEXITCODE -ne 0) { throw 'build_payload.py thất bại.' }

# 2 - kiem thu hop dong bo cai truoc khi dong goi
& $Python (Join-Path $here 'tests\test_installer.py')
if ($LASTEXITCODE -ne 0) { throw 'Kiểm thử bộ cài thất bại; không đóng gói.' }

# 3 - bien dich EXE
New-Item -ItemType Directory -Path $OutputDir -Force | Out-Null
& $InnoCompiler /Qp ("/O" + $OutputDir) (Join-Path $here 'DayPhaoQGIS.iss')
if ($LASTEXITCODE -ne 0) { throw 'Inno Setup biên dịch thất bại.' }

$exe = Join-Path $OutputDir 'DayPhao_QGIS_Setup_v1.0.2.exe'
if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) { throw "Không thấy artefact: $exe" }

# 4 - checksum
$hash = Get-Sha256 $exe
[System.IO.File]::WriteAllText(
    "$exe.sha256",
    "$hash  $(Split-Path $exe -Leaf)`n",
    [System.Text.UTF8Encoding]::new($false)
)

# 5 - quet chuoi duong dan may phat trien trong chinh EXE
$bytes = [System.IO.File]::ReadAllBytes($exe)
$ascii = [System.Text.Encoding]::ASCII.GetString($bytes)
$utf16 = [System.Text.Encoding]::Unicode.GetString($bytes)
$leaks = @()
foreach ($needle in @('D:\01_Projects', 'D:\00_Inbox', 'D:/01_Projects', 'D:/00_Inbox')) {
    if ($ascii.Contains($needle) -or $utf16.Contains($needle)) { $leaks += $needle }
}
if ($leaks.Count -gt 0) { throw "EXE còn chuỗi đường dẫn máy phát triển: $($leaks -join ', ')" }

Write-Host ''
Write-Host "Artefact : $exe"
Write-Host "SHA-256  : $hash"
Write-Host 'Đã quét: không còn đường dẫn máy phát triển trong EXE.'
