"""Hop dong cua bo cai DayPhao QGIS v1.0.1.

Chay bang python thuong (khong can QGIS):
    python installer/tests/test_installer.py

Cac test goi thang build_payload.py va hai script PowerShell tren mot cay thu muc
QGIS gia lap trong thu muc tam, nen khong dung toi profile that cua may.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent          # installer/
REPO = ROOT.parent                                     # BuoyLineDetection/
BUILD_PAYLOAD = ROOT / "build_payload.py"
INSTALL_PS1 = ROOT / "install_profiles.ps1"
UNINSTALL_PS1 = ROOT / "uninstall_profiles.ps1"
ISS = ROOT / "DayPhaoQGIS.iss"
POWERSHELL = shutil.which("powershell") or shutil.which("powershell.exe")

PRIVATE_DIR = "_dayphao_v11_private"
V8_PRIVATE = "buoy_line_detector_v8.py.txt"
V3_PRIVATE = "buoy_line_detector_algorithm_ver3.py.txt"
MARKER = "dayphao-v11-install-manifest.json"
DEV_PATH_PATTERNS = (r"D:\\01_Projects", r"D:\\00_Inbox", "D:/01_Projects", "D:/00_Inbox")

_PAYLOAD_CACHE: Path | None = None


# --------------------------------------------------------------- tien ich
def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_powershell(script: Path, *args: str):
    """PowerShell 5.1 xuat theo codepage console; ep UTF-8 de doc duoc tieng Viet."""
    assert POWERSHELL, "can Windows PowerShell de chay test nay"
    quoted = " ".join(f"'{a}'" if not a.startswith("-") else a for a in args)
    command = (
        "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
        f"& '{script}' {quoted}; exit $LASTEXITCODE"
    )
    completed = subprocess.run(
        [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command],
        capture_output=True,
    )
    return subprocess.CompletedProcess(
        completed.args,
        completed.returncode,
        completed.stdout.decode("utf-8", errors="replace"),
        completed.stderr.decode("utf-8", errors="replace"),
    )


def build_payload_once() -> Path:
    """Dung payload mot lan roi dung lai cho moi test."""
    global _PAYLOAD_CACHE
    if _PAYLOAD_CACHE is None:
        out = Path(tempfile.mkdtemp(prefix="dayphao-payload-"))
        completed = subprocess.run(
            [sys.executable, str(BUILD_PAYLOAD), "--output", str(out), "--allow-dirty"],
            capture_output=True,
            text=True,
        )
        assert completed.returncode == 0, completed.stdout + completed.stderr
        _PAYLOAD_CACHE = out
    return _PAYLOAD_CACHE


def make_qgis_root(base: Path, profiles=(("QGIS3", "default"), ("QGIS3", "field"), ("QGIS4", "default"))) -> Path:
    """Cay thu muc QGIS gia lap: mot profile = mot thu muc con da ton tai."""
    root = base / "QGIS"
    for family, name in profiles:
        (root / family / "profiles" / name / "processing" / "scripts").mkdir(parents=True, exist_ok=True)
    # profile cua ban QGIS khong ho tro: khong duoc dung toi
    (root / "QGIS" / "profiles" / "portable" / "processing" / "scripts").mkdir(parents=True, exist_ok=True)
    return root


def scripts_dir(qgis_root: Path, family: str, profile: str) -> Path:
    return qgis_root / family / "profiles" / profile / "processing" / "scripts"


def owned_files(scripts: Path):
    return [
        scripts / "buoy_line_detector_v11.py",
        scripts / PRIVATE_DIR / V8_PRIVATE,
        scripts / PRIVATE_DIR / V3_PRIVATE,
        scripts / MARKER,
    ]


def install(payload: Path, qgis_root: Path, *extra: str):
    return run_powershell(INSTALL_PS1, "-PayloadRoot", str(payload), "-QgisRoot", str(qgis_root), *extra)


def uninstall(payload: Path, qgis_root: Path, *extra: str):
    return run_powershell(UNINSTALL_PS1, "-PayloadRoot", str(payload), "-QgisRoot", str(qgis_root), *extra)


def make_fake_qgis_python(base: Path) -> tuple[Path, Path, Path]:
    """QGIS Python toi thieu co numpy, nhung thieu cv2; pip duoc gia lap."""
    python = Path(sys.executable)
    site = base / "site-packages"
    site.mkdir(parents=True)
    (site / "qgis").mkdir()
    (site / "qgis" / "__init__.py").write_text("from . import core\n", encoding="utf-8")
    (site / "qgis" / "core.py").write_text(
        "class Qgis:\n    QGIS_VERSION = 'test-qgis'\n", encoding="utf-8"
    )
    (site / "numpy").mkdir()
    (site / "numpy" / "__init__.py").write_text("__version__ = '2.0.0'\n", encoding="utf-8")

    shim = base / "qgis_python_shim.py"
    shim.write_text(
        """import os, pathlib, subprocess, sys
site = pathlib.Path(__file__).with_name('site-packages')
args = sys.argv[1:]
if args[:3] == ['-m', 'pip', 'install']:
    if os.environ.get('DAYPHAO_TEST_PIP_FAIL') == '1':
        print('pip install failed: simulated network error')
        raise SystemExit(42)
    (site / 'cv2').mkdir(exist_ok=True)
    (site / 'cv2' / '__init__.py').write_text(\"__version__ = 'internet-test'\\n\")
    print('pip install opencv-python-headless')
    raise SystemExit(0)
env = os.environ.copy()
env['PYTHONPATH'] = str(site) + os.pathsep + env.get('PYTHONPATH', '')
env['PYTHONNOUSERSITE'] = '1'
raise SystemExit(subprocess.call([sys.executable] + args, env=env))
""",
        encoding="utf-8",
    )
    qgis_python = base / "python-qgis-test.bat"
    qgis_python.write_text(f'@echo off\r\n"{python}" "{shim}" %*\r\n', encoding="utf-8")
    return qgis_python, python, site


# --------------------------------------------------------------- payload
def test_payload_khong_con_duong_dan_may_phat_trien():
    payload = build_payload_once()
    v11 = (payload / "buoy_line_detector_v11.py").read_text(encoding="utf-8")
    v8 = (payload / "_private" / V8_PRIVATE).read_text(encoding="utf-8")
    v3 = (payload / "_private" / V3_PRIVATE).read_text(encoding="utf-8")
    for name, text in (("v11", v11), ("v8", v8), ("v3", v3)):
        for pattern in DEV_PATH_PATTERNS:
            assert pattern not in text, f"{name} con duong dan may phat trien: {pattern}"
    assert "BUOY_LINE_V3_ENGINE" not in v8, "v8 con doc engine tu bien moi truong"


def test_payload_nap_helper_bang_duong_dan_tuong_doi():
    payload = build_payload_once()
    v11 = (payload / "buoy_line_detector_v11.py").read_text(encoding="utf-8")
    v8 = (payload / "_private" / V8_PRIVATE).read_text(encoding="utf-8")
    assert PRIVATE_DIR in v11 and V8_PRIVATE in v11
    assert "SourceFileLoader" in v11, "QGIS khong nap duoc .py.txt qua spec_from_file_location"
    assert V3_PRIVATE in v8
    assert "SourceFileLoader" in v8


def test_payload_giu_nguyen_dinh_danh_thuat_toan():
    payload = build_payload_once()
    v11 = (payload / "buoy_line_detector_v11.py").read_text(encoding="utf-8")
    assert 'return "buoy_line_detector_v11"' in v11
    assert "UNVERIFIED_WITHOUT_REFERENCE_LABELS" in v11


def test_payload_co_manifest_sha256_day_du():
    payload = build_payload_once()
    manifest = json.loads((payload / MARKER).read_text(encoding="utf-8"))
    assert manifest["version"] == "1.0.0"
    assert manifest["algorithm"] == "buoy_line_detector_v11"
    files = manifest["files"]
    assert set(files) == {
        "buoy_line_detector_v11.py",
        f"{PRIVATE_DIR}/{V8_PRIVATE}",
        f"{PRIVATE_DIR}/{V3_PRIVATE}",
    }
    assert files["buoy_line_detector_v11.py"] == sha256(payload / "buoy_line_detector_v11.py")
    for key in ("git_sha", "git_dirty", "built_at_utc", "builder_host", "source_tree_sha256"):
        assert key in manifest


# --------------------------------------------------------------- cai dat
def test_cai_moi_vao_moi_profile_qgis3_va_qgis4():
    payload = build_payload_once()
    with tempfile.TemporaryDirectory() as tmp:
        qgis_root = make_qgis_root(Path(tmp))
        result = install(payload, qgis_root)
        assert result.returncode == 0, result.stdout + result.stderr
        for family, profile in (("QGIS3", "default"), ("QGIS3", "field"), ("QGIS4", "default")):
            for path in owned_files(scripts_dir(qgis_root, family, profile)):
                assert path.is_file(), f"thieu {path}"
        untouched = scripts_dir(qgis_root, "QGIS", "portable")
        assert not any(untouched.iterdir()), "khong duoc dung toi thu muc QGIS/profiles"


def test_cai_lai_cung_phien_ban_khong_bao_loi_va_khong_doi_noi_dung():
    payload = build_payload_once()
    with tempfile.TemporaryDirectory() as tmp:
        qgis_root = make_qgis_root(Path(tmp))
        assert install(payload, qgis_root).returncode == 0
        scripts = scripts_dir(qgis_root, "QGIS3", "default")
        before = {p: sha256(p) for p in owned_files(scripts)}
        second = install(payload, qgis_root)
        assert second.returncode == 0, second.stdout + second.stderr
        for path, digest in before.items():
            assert sha256(path) == digest


def test_manifest_cu_cua_chinh_goi_duoc_cap_nhat_du_provenance_khac():
    payload = build_payload_once()
    with tempfile.TemporaryDirectory() as tmp:
        qgis_root = make_qgis_root(Path(tmp), profiles=(("QGIS3", "default"),))
        assert install(payload, qgis_root).returncode == 0
        marker = scripts_dir(qgis_root, "QGIS3", "default") / MARKER
        old = json.loads(marker.read_text(encoding="utf-8"))
        old["built_at_utc"] = "2000-01-01T00:00:00Z"
        old["source_tree_sha256"] = "old-build"
        marker.write_text(json.dumps(old), encoding="utf-8")

        result = install(payload, qgis_root)

        assert result.returncode == 0, result.stdout + result.stderr
        assert json.loads(marker.read_text(encoding="utf-8")) == json.loads(
            (payload / MARKER).read_text(encoding="utf-8")
        )


def test_xung_dot_tep_giu_nguyen_ban_cua_nguoi_dung_va_khong_cai_do_dang():
    """Mot profile co tep khac noi dung: bo qua ca profile do, khong ghi tep nao."""
    payload = build_payload_once()
    with tempfile.TemporaryDirectory() as tmp:
        qgis_root = make_qgis_root(Path(tmp))
        conflict_scripts = scripts_dir(qgis_root, "QGIS3", "field")
        (conflict_scripts / PRIVATE_DIR).mkdir(parents=True, exist_ok=True)
        foreign = conflict_scripts / PRIVATE_DIR / V8_PRIVATE
        foreign.write_text("# tep cua nguoi dung\n", encoding="utf-8")
        foreign_hash = sha256(foreign)

        result = install(payload, qgis_root)
        assert result.returncode == 0, result.stdout + result.stderr
        assert sha256(foreign) == foreign_hash, "da ghi de tep khac noi dung"
        assert not (conflict_scripts / "buoy_line_detector_v11.py").exists(), "cai do dang"
        assert not (conflict_scripts / MARKER).exists(), "cai do dang"
        for path in owned_files(scripts_dir(qgis_root, "QGIS3", "default")):
            assert path.is_file(), "profile khong xung dot van phai cai duoc"


def test_install_failure_preserves_existing_temporary_file():
    payload = build_payload_once()
    with tempfile.TemporaryDirectory() as tmp:
        qgis_root = make_qgis_root(Path(tmp), profiles=(("QGIS3", "default"),))
        scripts = scripts_dir(qgis_root, "QGIS3", "default")
        (scripts / PRIVATE_DIR).mkdir()
        foreign = scripts / PRIVATE_DIR / (V8_PRIVATE + ".dpqtmp")
        foreign.write_bytes(b"user-owned temporary file")
        result = install(payload, qgis_root)
        assert result.returncode != 0, result.stdout + result.stderr
        assert foreign.read_bytes() == b"user-owned temporary file"
        assert not any(p.exists() for p in owned_files(scripts))


def test_checksum_failure_rolls_back_newly_published_file():
    payload = build_payload_once()
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        qgis_root = make_qgis_root(base, profiles=(("QGIS3", "default"),))
        scripts = scripts_dir(qgis_root, "QGIS3", "default")
        # Inject a deterministic checksum failure in a disposable script copy.
        source = INSTALL_PS1.read_text(encoding="utf-8-sig")
        anchor = "if ((Get-Sha256 $step.Source) -ne (Get-Sha256 $step.Destination)) {"
        assert source.count(anchor) == 1
        injected = source.replace(anchor, "if ($true) {")
        script = base / "install_fixture.ps1"
        script.write_text(injected, encoding="utf-8-sig")
        result = run_powershell(script, "-PayloadRoot", str(payload),
                                "-QgisRoot", str(qgis_root))
        assert result.returncode != 0
        assert "Checksum mismatch" in result.stdout + result.stderr
        assert not any(p.exists() for p in owned_files(scripts))


def test_moi_profile_deu_xung_dot_thi_bao_loi():
    payload = build_payload_once()
    with tempfile.TemporaryDirectory() as tmp:
        qgis_root = make_qgis_root(Path(tmp), profiles=(("QGIS3", "default"),))
        scripts = scripts_dir(qgis_root, "QGIS3", "default")
        (scripts / "buoy_line_detector_v11.py").write_text("# khac\n", encoding="utf-8")
        result = install(payload, qgis_root)
        assert result.returncode != 0, "khong cai duoc profile nao ma van bao thanh cong"


def test_no_profiles_reports_an_english_error():
    payload = build_payload_once()
    with tempfile.TemporaryDirectory() as tmp:
        empty_root = Path(tmp) / "QGIS"
        empty_root.mkdir()
        result = install(payload, empty_root)
        assert result.returncode != 0
        message = result.stdout + result.stderr
        assert "No QGIS profiles found" in message
        assert not re.search(r"[àáâãèéêìíòóôõùúýăđĩũơưạảấầẩậắằẳặẹẻẽếềểệỉịọỏốồổộớờởợụủứừửữựỳỵỷỹ]", message, re.I)


# --------------------------------------------------------------- thu vien QGIS
def test_preflight_tu_cai_cv2_tu_internet_va_kiem_tra_lai():
    """Mat cv2 phai duoc cai qua pip Internet roi import lai thanh cong."""
    with tempfile.TemporaryDirectory() as tmp:
        qgis_python, python, site = make_fake_qgis_python(Path(tmp))
        env = os.environ.copy()
        env["PYTHONPATH"] = str(site) + os.pathsep + env.get("PYTHONPATH", "")
        before = subprocess.run(
            [str(python), "-c", "import cv2"], capture_output=True, text=True, env=env
        )
        assert before.returncode != 0, "fixture phai bat dau khong co cv2"

        result = run_powershell(
            ROOT / "preflight.ps1",
            "-QgisPython",
            str(qgis_python),
        )

        assert result.returncode == 0, result.stdout + result.stderr
        assert "Installed packages from Internet" in result.stdout
        assert "(opencv-python-headless)" in result.stdout
        after = subprocess.run(
            [str(python), "-c", "import cv2; print(cv2.__version__)"],
            capture_output=True,
            text=True,
            env=env,
        )
        assert after.returncode == 0, after.stdout + after.stderr
        assert after.stdout.strip() == "internet-test"


def test_preflight_that_bai_hien_va_luu_duong_dan_log():
    with tempfile.TemporaryDirectory() as tmp:
        qgis_python, python, site = make_fake_qgis_python(Path(tmp))
        log_path = Path(tmp) / "logs" / "preflight.log"
        previous = os.environ.get("DAYPHAO_TEST_PIP_FAIL")
        os.environ["DAYPHAO_TEST_PIP_FAIL"] = "1"
        try:
            result = run_powershell(
                ROOT / "preflight.ps1",
                "-QgisPython",
                str(qgis_python),
                "-LogPath",
                str(log_path),
            )
        finally:
            if previous is None:
                os.environ.pop("DAYPHAO_TEST_PIP_FAIL", None)
            else:
                os.environ["DAYPHAO_TEST_PIP_FAIL"] = previous

        assert result.returncode == 3
        message = result.stdout + result.stderr
        assert str(log_path) in message
        assert "ERROR TYPE: Internet package installation failed" in message
        assert "ERROR:" in message and "Failed to install packages from Internet" in message
        assert log_path.is_file()
        assert "simulated network error" in log_path.read_text(encoding="utf-8")


# --------------------------------------------------------------- go cai dat
def test_go_cai_dat_sach_moi_profile():
    payload = build_payload_once()
    with tempfile.TemporaryDirectory() as tmp:
        qgis_root = make_qgis_root(Path(tmp))
        assert install(payload, qgis_root).returncode == 0
        result = uninstall(payload, qgis_root)
        assert result.returncode == 0, result.stdout + result.stderr
        for family, profile in (("QGIS3", "default"), ("QGIS3", "field"), ("QGIS4", "default")):
            scripts = scripts_dir(qgis_root, family, profile)
            for path in owned_files(scripts):
                assert not path.exists(), f"con sot {path}"
            assert not (scripts / PRIVATE_DIR).exists(), "con sot thu muc private"


def test_go_cai_dat_giu_tep_nguoi_dung_da_sua():
    payload = build_payload_once()
    with tempfile.TemporaryDirectory() as tmp:
        qgis_root = make_qgis_root(Path(tmp), profiles=(("QGIS3", "default"),))
        assert install(payload, qgis_root).returncode == 0
        scripts = scripts_dir(qgis_root, "QGIS3", "default")
        edited = scripts / "buoy_line_detector_v11.py"
        edited.write_text(edited.read_text(encoding="utf-8") + "\n# nguoi dung sua\n", encoding="utf-8")
        result = uninstall(payload, qgis_root)
        assert result.returncode == 0, result.stdout + result.stderr
        assert edited.is_file(), "da xoa tep nguoi dung da sua"
        assert not (scripts / MARKER).exists(), "marker cua goi phai bi xoa"


def test_cai_dat_that_bai_luu_log_profile_o_duong_dan_duoc_chi_dinh():
    payload = build_payload_once()
    with tempfile.TemporaryDirectory() as tmp:
        qgis_root = make_qgis_root(Path(tmp), profiles=(("QGIS3", "default"),))
        scripts = scripts_dir(qgis_root, "QGIS3", "default")
        (scripts / "buoy_line_detector_v11.py").write_text("# khac\n", encoding="utf-8")
        log_dir = Path(tmp) / "logs"
        result = install(payload, qgis_root, "-LogDirectory", str(log_dir))
        assert result.returncode != 0
        assert "ERROR TYPE: All QGIS profiles blocked (file conflict)" in result.stdout + result.stderr
        assert "LOG FILE:" in result.stdout + result.stderr
        logs = list(log_dir.glob("install_profiles-*.log"))
        assert logs, "thieu log profile khi cai that bai"
        assert "File already exists with different content" in logs[0].read_text(encoding="utf-8")


# --------------------------------------------------------------- bo cai EXE
def test_cau_hinh_inno_cai_theo_user():
    text = ISS.read_text(encoding="utf-8")
    assert "PrivilegesRequired=admin" in text
    assert r"{localappdata}\Programs\DayPhaoQGIS" in text
    version = re.search(r'#define\s+AppVersion\s+"([^"]+)"', text).group(1)
    base = re.search(r"OutputBaseFilename=(.+)", text).group(1).strip()
    assert base.replace("{#AppVersion}", version) == "DayPhao_QGIS_Setup_v1.0.2", base
    assert "ArchitecturesAllowed=x64compatible" in text
    assert "preflight.ps1" in text


def test_inno_sources_and_includes_resolve_against_built_payload():
    """Check actual compiler inputs, not just expected strings in the ISS."""
    payload = build_payload_once()
    source = ISS.read_text(encoding="utf-8-sig")
    defines = dict(re.findall(r'^#define\s+(\w+)\s+"([^"]+)"', source, re.M))
    assert defines["PayloadDir"] == r"build\payload"
    files_section = source.split("[Files]", 1)[1].split("\n[", 1)[0]
    sources = re.findall(r'^\s*Source:\s*"([^"]+)"', files_section, re.M)
    assert sources
    for relative in sources:
        if relative.startswith("{#PayloadDir}\\"):
            base = payload
            relative = relative[len("{#PayloadDir}\\"):]
        else:
            base = ISS.parent
        assert "{#" not in relative, relative
        relative = relative.replace("\\", "/")
        if relative == "*":
            assert any(p.is_file() for p in base.rglob("*"))
        else:
            assert (base / relative).is_file(), relative
    includes = re.findall(r'^\s*#include\s+"([^"]+)"', source, re.M)
    assert includes
    for relative in includes:
        assert (ISS.parent / relative.replace("\\", "/")).is_file(), relative


def test_payload_manifest_matches_all_packaged_files():
    payload = build_payload_once()
    manifest = json.loads((payload / MARKER).read_text(encoding="utf-8"))
    # Manifest keys describe installed paths, not staging paths.
    expected = {
        name.replace(PRIVATE_DIR + "/", "_private/", 1)
        if name.startswith(PRIVATE_DIR + "/") else name: digest
        for name, digest in manifest["files"].items()
    }
    actual = {
        p.relative_to(payload).as_posix(): sha256(p)
        for p in payload.rglob("*")
        if p.is_file() and p != payload / MARKER
    }
    assert actual == expected


if __name__ == "__main__":
    failures = 0
    for key, fn in sorted(globals().items()):
        if not (key.startswith("test_") and callable(fn)):
            continue
        try:
            fn()
            print("ok:", key)
        except AssertionError as exc:
            failures += 1
            print("FAIL:", key, "->", exc)
        except Exception as exc:  # loi ha tang cung phai lo ra
            failures += 1
            print("ERROR:", key, "->", type(exc).__name__, exc)
    if _PAYLOAD_CACHE is not None:
        shutil.rmtree(_PAYLOAD_CACHE, ignore_errors=True)
    print(("FAILED " + str(failures)) if failures else "ALL PASS")
    sys.exit(1 if failures else 0)
