"""Dung payload cua bo cai Day phao v11 tu ma nguon trong repo.

Doc ba tep goc, thay khoi nap helper phu thuoc duong dan may phat trien bang
loader tuong doi, roi ghi ra thu muc payload kem manifest SHA-256.

    python installer/build_payload.py --output <thu_muc>

Loi nhan dien khong bi dung toi: chi cac khoi _base_path / _resolve_engine_path
va dong import loader duoc thay the, va moi phep thay the deu co assert.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import json
import re
import shutil
import socket
import stat
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

VERSION = "1.0.0"
ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent

V11_SOURCE = REPO / "scripts" / "processing" / "buoy_line_detector_v11.py"
PRIVATE_SOURCE_DIR = REPO / "scripts" / "processing" / "_dayphao_v11_private"
V8_SOURCE = PRIVATE_SOURCE_DIR / "buoy_line_detector_v8.py.txt"
V3_SOURCE = PRIVATE_SOURCE_DIR / "buoy_line_detector_algorithm_ver3.py.txt"

PRIVATE_DIR = "_dayphao_v11_private"
V8_PRIVATE = "buoy_line_detector_v8.py.txt"
V3_PRIVATE = "buoy_line_detector_algorithm_ver3.py.txt"
MARKER = "dayphao-v11-install-manifest.json"

# Duong dan may phat trien: khong duoc con sot trong payload.
FORBIDDEN = (r"D:\01_Projects", r"D:\00_Inbox", "D:/01_Projects", "D:/00_Inbox")

V11_BASE_PATH = f'''def _base_path() -> Path:
    """Nap helper v8 di kem goi; khong bao gio do tim tren may phat trien."""
    local = Path(__file__).resolve().parent / "{PRIVATE_DIR}" / "{V8_PRIVATE}"
    if local.is_file():
        return local
    raise ImportError(
        "Thiếu helper nội bộ {V8_PRIVATE}. "
        "Hãy cài lại bằng bộ cài Dây phao QGIS."
    )


def _load_base'''

V8_ENGINE_CONSTANTS = f'''LEGACY_ENGINE_NAME = "{V3_PRIVATE}"
VALIDATION_STATUS = "UNVERIFIED_WITHOUT_REFERENCE_LABELS"
_ENGINE_CACHE = None'''

V8_RESOLVE_ENGINE = '''def _resolve_engine_path() -> Path:
    """Engine v3 nội bộ nằm cạnh chính helper này."""
    candidate = Path(__file__).resolve().with_name(LEGACY_ENGINE_NAME)
    if candidate.is_file():
        return candidate
    raise QgsProcessingException(
        "Không tìm thấy engine nội bộ v3 của gói Dây phao. "
        "Hãy cài lại bằng bộ cài Dây phao QGIS."
    )


def _load_engine'''


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git_output(repo: Path, *arguments: str) -> str:
    process = subprocess.Popen(
        ["git", "-C", str(repo), *arguments],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    stdout, stderr = process.communicate()
    if process.returncode != 0:
        raise subprocess.CalledProcessError(
            process.returncode, process.args, output=stdout, stderr=stderr
        )
    return stdout


def build_provenance(repo: Path, allow_dirty: bool = False) -> dict[str, object]:
    repo = Path(repo).resolve()
    if not (repo / ".git").exists():
        raise SystemExit(f"Khong tim thay Git metadata trong: {repo}")
    try:
        git_sha = _git_output(repo, "rev-parse", "HEAD").strip()
        status = _git_output(repo, "status", "--porcelain", "--untracked-files=all")
        tracked = _git_output(repo, "ls-files", "-z")
    except (OSError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Khong doc duoc provenance Git: {exc}") from exc
    tree_hash = hashlib.sha256()
    for relative in sorted(path for path in tracked.split("\0") if path):
        source = repo / Path(relative)
        if not source.is_file():
            continue
        tree_hash.update(relative.replace("\\", "/").encode("utf-8"))
        tree_hash.update(b"\0")
        tree_hash.update(hashlib.sha256(source.read_bytes()).hexdigest().encode("ascii"))
        tree_hash.update(b"\n")
    provenance = {
        "git_sha": git_sha,
        "git_dirty": bool(status.strip()),
        "allow_dirty": bool(allow_dirty),
        "built_at_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "builder_host": socket.gethostname(),
        "source_tree_sha256": tree_hash.hexdigest(),
    }
    require_clean_tree(provenance, allow_dirty=allow_dirty)
    return provenance


def require_clean_tree(provenance: dict[str, object], allow_dirty: bool = False) -> None:
    if bool(provenance.get("git_dirty")) and not allow_dirty:
        raise SystemExit("Git tree dang thay doi; dung --allow-dirty de xay dung co chu y.")


def remove_tree(path: Path) -> None:
    """Xoa thu muc cu. Thu muc du an co desktop.ini read-only/system nen rmtree
    thuong bao Access denied; bo co read-only roi thu lai."""

    def clear_readonly(func, target, _exc):
        os.chmod(target, stat.S_IWRITE)
        func(target)

    shutil.rmtree(path, onexc=clear_readonly)


def replace_once(text: str, pattern: str, replacement: str, label: str, flags=re.S) -> str:
    updated, count = re.subn(pattern, lambda _m: replacement, text, count=1, flags=flags)
    if count != 1:
        raise SystemExit(f"Khong thay the duoc {label}: mau khong khop ma nguon goc.")
    return updated


def use_source_file_loader(text: str, variable: str, label: str) -> str:
    """Ensure .py.txt helpers are loaded with SourceFileLoader.

    Source snapshots may already contain the corrected loader. Keep the
    transformation idempotent so rebuilding a refactored source does not fail.
    """
    loader_expression = f"str({variable})"
    if "SourceFileLoader" in text and loader_expression in text:
        return text

    if "import importlib.machinery" not in text:
        text = replace_once(
            text,
            r"import importlib\.util",
            "import importlib.machinery\nimport importlib.util",
            f"{label}: import loader",
            flags=0,
        )

    return replace_once(
        text,
        rf"spec = importlib\.util\.spec_from_file_location\(module_name, {re.escape(loader_expression)}\)",
        (
            f"loader = importlib.machinery.SourceFileLoader(module_name, {loader_expression})\n"
            "    spec = importlib.util.spec_from_loader(module_name, loader)"
        ),
        f"{label}: loader tu duong dan",
        flags=0,
    )


def build_v11() -> str:
    text = V11_SOURCE.read_text(encoding="utf-8")
    text = replace_once(
        text,
        r"def _base_path\(\) -> Path:\r?\n.*?\r?\n\r?\ndef _load_base",
        V11_BASE_PATH,
        "v11: _base_path",
    )
    return use_source_file_loader(text, "_base_path()", "v11")


def build_v8() -> str:
    text = V8_SOURCE.read_text(encoding="utf-8")
    if "LEGACY_ENGINE_NAME =" not in text or "VALIDATION_STATUS =" not in text:
        text = replace_once(
            text,
            r"LEGACY_ENGINE_ENV = .*?\r?\n_ENGINE_CACHE = None",
            V8_ENGINE_CONSTANTS,
            "v8: hang so engine",
        )
    if "candidate = Path(__file__).resolve().with_name(LEGACY_ENGINE_NAME)" not in text:
        text = replace_once(
            text,
            r"def _resolve_engine_path\(\) -> Path:\r?\n.*?\r?\n\r?\ndef _load_engine",
            V8_RESOLVE_ENGINE,
            "v8: _resolve_engine_path",
        )
    return use_source_file_loader(text, "engine_path", "v8")


def check_clean(name: str, text: str) -> None:
    for token in FORBIDDEN:
        if token in text:
            raise SystemExit(f"{name} con duong dan may phat trien: {token}")


def write_utf8(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, help="thu muc payload dau ra")
    parser.add_argument("--clean", action="store_true", help="xoa thu muc dau ra truoc khi dung")
    parser.add_argument("--allow-dirty", action="store_true", help="cho phep build tu Git tree dang thay doi")
    args = parser.parse_args()

    out = Path(args.output).resolve()
    provenance = build_provenance(REPO, allow_dirty=args.allow_dirty)
    if args.clean and out.exists():
        remove_tree(out)
    out.mkdir(parents=True, exist_ok=True)

    for source in (V11_SOURCE, V8_SOURCE, V3_SOURCE):
        if not source.is_file():
            raise SystemExit(f"Thieu ma nguon: {source}")

    v11 = build_v11()
    v8 = build_v8()
    v3 = V3_SOURCE.read_text(encoding="utf-8")
    for name, text in (("v11", v11), ("v8", v8), ("v3", v3)):
        check_clean(name, text)

    write_utf8(out / "buoy_line_detector_v11.py", v11)
    write_utf8(out / "_private" / V8_PRIVATE, v8)
    write_utf8(out / "_private" / V3_PRIVATE, v3)

    manifest = {
        "package": "DayPhao_QGIS",
        "algorithm": "buoy_line_detector_v11",
        "version": VERSION,
        "ai_runtime_required": False,
        "validation_status": "UNVERIFIED_WITHOUT_REFERENCE_LABELS",
        "files": {
            "buoy_line_detector_v11.py": sha256((out / "buoy_line_detector_v11.py").read_bytes()),
            f"{PRIVATE_DIR}/{V8_PRIVATE}": sha256((out / "_private" / V8_PRIVATE).read_bytes()),
            f"{PRIVATE_DIR}/{V3_PRIVATE}": sha256((out / "_private" / V3_PRIVATE).read_bytes()),
        },
        "source_sha256": {
            V11_SOURCE.name: sha256(V11_SOURCE.read_bytes()),
            V8_SOURCE.name: sha256(V8_SOURCE.read_bytes()),
            V3_SOURCE.name: sha256(V3_SOURCE.read_bytes()),
        },
    }
    manifest.update(provenance)
    write_utf8(out / MARKER, json.dumps(manifest, ensure_ascii=False, indent=1) + "\n")

    for line in sorted(f"{digest}  {name}" for name, digest in manifest["files"].items()):
        print(line)
    print(f"payload: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
