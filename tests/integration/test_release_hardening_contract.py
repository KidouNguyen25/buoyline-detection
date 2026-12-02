"""Release-installer contracts for the audit blocker fixes."""

from __future__ import annotations

from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
DAYPHAO_ISS = ROOT / "installer" / "DayPhaoQGIS.iss"
SPOT6_ISS = ROOT.parent / "SPOT6CageDetection" / "installer" / "SPOT6CageDetection.iss"


def test_dayphao_profile_install_is_preinstall_and_extracts_all_inputs():
    source = DAYPHAO_ISS.read_text(encoding="utf-8")
    for relative in (
        "buoy_line_detector_v11.py",
        "dayphao-v11-install-manifest.json",
        r"_private\buoy_line_detector_v8.py.txt",
        r"_private\buoy_line_detector_algorithm_ver3.py.txt",
    ):
        line = next(
            line for line in source.splitlines()
            if f'Source: "{{#PayloadDir}}\\{relative}";' in line
        )
        assert "Flags: dontcopy" in line
    assert 'Source: "install_profiles.ps1"; Flags: dontcopy' in source
    preinstall = source.split("procedure CurStepChanged", 1)[0]
    assert "ExtractTemporaryFile('install_profiles.ps1')" in preinstall
    assert "RunProfileInstall" in preinstall
    assert "InstallerLogsHint" in preinstall
    assert "PreflightLogPath" in preinstall
    assert "-LogPath" in preinstall


def test_spot6_post_install_failure_exits_nonzero_and_cleans_registration():
    if not SPOT6_ISS.is_file():
        pytest.skip("SPOT6 installer is maintained in a separate repository.")
    source = SPOT6_ISS.read_text(encoding="utf-8")
    assert "PostInstallFailed" in source
    assert "DeinitializeSetup" in source
    assert "ExitProcess(1)" in source
    assert "RegDeleteKeyIncludingSubkeys" in source
    assert "{app}" in source
    deinit = source.split("procedure DeinitializeSetup", 1)[1]
    assert "MsgBox(" not in deinit


def test_dayphao_profile_scripts_do_not_require_optional_hash_cmdlet():
    for name in ("install_profiles.ps1", "uninstall_profiles.ps1"):
        source = (ROOT / "installer" / name).read_text(encoding="utf-8")
        assert "Get-FileHash" not in source
        assert "Start-Transcript" in source


def test_dayphao_qgis_root_is_validated_and_normalized():
    source = DAYPHAO_ISS.read_text(encoding="utf-8")
    assert "TrimTrailingSeparators" in source
    assert "DirExists(GetQgisRoot)" in source


def test_dayphao_preflight_installs_missing_python_packages_from_internet():
    preflight = (ROOT / "installer" / "preflight.ps1").read_text(encoding="utf-8")
    guide = (ROOT / "docs" / "HUONG_DAN_SU_DUNG.md").read_text(encoding="utf-8")
    assert "python-qgis" in preflight
    assert "--only-binary=:all:" in preflight
    assert "opencv-python-headless" in preflight
    assert "Failed to install packages from Internet" in preflight
    assert "pip" in preflight
    assert "Internet" in guide
    assert "quyền quản trị" in guide or "elevation" in guide.lower()


def test_dayphao_preflight_returns_declared_dependency_failure_code():
    source = (ROOT / "installer" / "preflight.ps1").read_text(encoding="utf-8")
    assert "Write-Error -ErrorAction Continue" in source
    assert "LogPath" in source
    assert "Start-Transcript" in source


def test_dayphao_error_and_log_sources_are_ascii_english():
    for path in (
        ROOT / "installer" / "preflight.ps1",
        ROOT / "installer" / "install_profiles.ps1",
        ROOT / "installer" / "uninstall_profiles.ps1",
        ROOT / "installer" / "qgis_guard.issinc",
    ):
        source = path.read_text(encoding="utf-8").lstrip("\ufeff")
        assert all(ord(char) < 128 for char in source), path
    code = DAYPHAO_ISS.read_text(encoding="utf-8").split("[Code]", 1)[1]
    assert all(ord(char) < 128 for char in code)


def test_both_installers_have_pe_version_metadata():
    paths = [DAYPHAO_ISS]
    if SPOT6_ISS.is_file():
        paths.append(SPOT6_ISS)
    for path in paths:
        source = path.read_text(encoding="utf-8")
        for key in (
            "VersionInfoVersion",
            "VersionInfoProductVersion",
            "VersionInfoCompany",
            "VersionInfoDescription",
        ):
            assert key in source


def test_dayphao_build_script_uses_available_hashing_api():
    source = (ROOT / "installer" / "make_setup.ps1").read_text(encoding="utf-8")
    assert "Get-FileHash" not in source
    assert "SHA256" in source


def test_dayphao_persists_unicode_qgis_root_without_ansi_loss():
    source = DAYPHAO_ISS.read_text(encoding="utf-8")
    assert "RegWriteStringValue" in source
    assert "RegQueryStringValue" in source
    assert "QgisRoot" in source


def test_make_setup_has_no_machine_specific_tool_paths():
    source = (ROOT / "installer" / "make_setup.ps1").read_text(encoding="utf-8")
    assert r"D:\01_Projects\GIS_QGIS\SPOT6CageDetection" not in source
    assert r"D:\06_Tools\Miniconda3" not in source


def test_dayphao_registry_root_is_removed_by_uninstaller():
    source = DAYPHAO_ISS.read_text(encoding="utf-8")
    assert "[Registry]" in source
    assert "uninsdeletekey" in source
    assert "Type: registry" not in source
