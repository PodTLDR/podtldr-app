"""Pack importable Python code into zip archives. Run once, while the image is built.

Why: the server imports about a thousand modules before it can listen. On Cloud Run every
file a container touches goes through the sandbox's file system, which costs a few
milliseconds per file, so start-up there is ruled by the number of files, not their size.
Python imports straight from a zip archive (`zipimport`): one file, read in process.

Two archives are written:

* `stdlib.zip`, the standard library. The image puts it on PYTHONPATH, ahead of the library
  directory. The directory stays in place, so anything not in the archive (extension
  modules, data files) is found exactly as before.
* `site-packages.zip`, the third-party packages that are pure Python, put on `sys.path` by a
  `.pth` file. Their directories are removed. Packages that ship compiled extensions or
  are listed in KEEP_ON_DISK stay where they are, as does every `*.dist-info` directory,
  so `importlib.metadata` answers as before.

Archives hold byte-code (`.pyc`) next to the source, stored without compression.
"""

from __future__ import annotations

import compileall
import py_compile
import shutil
import site
import sys
import sysconfig
import zipfile
from pathlib import Path

# Third-party packages that must remain ordinary directories.
KEEP_ON_DISK = {
    "summarizer_mcp",  # serves its static files; keeps tracebacks and paths plain
    "certifi",  # hands out the path of cacert.pem
}

# Standard-library directories that are never imported by a server, or that need real files.
STDLIB_SKIP = {
    "__pycache__",
    "site-packages",
    "lib-dynload",
    "ensurepip",
    "idlelib",
    "tkinter",
    "turtledemo",
    "pydoc_data",
    "test",
    "venv",
    "__phello__",
}

# A fixed timestamp on every entry keeps builds reproducible.
EPOCH = (2020, 1, 1, 0, 0, 0)


def _has_extension(path: Path) -> bool:
    return any(path.rglob("*.so"))


def _compile(path: Path, base: Path, archive: Path) -> None:
    """Write module.pyc beside module.py (the layout zipimport reads) for a file or a tree.

    Byte-code records the file name it will have inside the archive, so tracebacks point there.
    """
    shown = archive / path.relative_to(base)
    common = {
        "quiet": 2,
        "legacy": True,
        "force": True,
        # The archive is never edited, so nothing needs checking against the source at import.
        "invalidation_mode": py_compile.PycInvalidationMode.UNCHECKED_HASH,
    }
    if path.is_dir():
        ok = compileall.compile_dir(str(path), ddir=str(shown), **common)
    else:
        ok = compileall.compile_file(str(path), ddir=str(shown.parent), **common)
    if not ok:
        raise SystemExit(f"{path}: byte-compilation failed")


def _add(archive: zipfile.ZipFile, source: Path, arcname: str) -> None:
    info = zipfile.ZipInfo(arcname, date_time=EPOCH)
    info.compress_type = zipfile.ZIP_STORED
    info.external_attr = 0o644 << 16
    archive.writestr(info, source.read_bytes())


def _add_tree(archive: zipfile.ZipFile, top: Path, base: Path) -> int:
    count = 0
    if top.is_file():
        entries = [top, top.with_suffix(".pyc")]
    else:
        # The directory itself gets an entry too: a namespace package has no __init__.py to mark it.
        entries = [top, *sorted(top.rglob("*"))]
    for path in entries:
        rel = path.relative_to(base)
        if "__pycache__" in rel.parts or not path.exists():
            continue
        if path.is_dir():
            archive.writestr(
                zipfile.ZipInfo(f"{rel.as_posix()}/", date_time=EPOCH), b""
            )
        else:
            _add(archive, path, rel.as_posix())
            count += 1
    return count


def zip_stdlib(target: Path) -> None:
    stdlib = Path(sysconfig.get_path("stdlib"))
    staging = Path("/tmp/zip-stdlib")
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    for entry in sorted(stdlib.iterdir()):
        if entry.name in STDLIB_SKIP or entry.name.startswith("config-"):
            continue
        if entry.is_dir():
            shutil.copytree(
                entry,
                staging / entry.name,
                ignore=shutil.ignore_patterns("__pycache__"),
            )
        elif entry.suffix == ".py":
            shutil.copy(entry, staging / entry.name)
    for top in sorted(staging.iterdir()):
        _compile(top, staging, target)
    with zipfile.ZipFile(target, "w") as archive:
        count = sum(
            _add_tree(archive, top, staging)
            for top in sorted(staging.iterdir())
            if top.suffix != ".pyc"
        )
    shutil.rmtree(staging)
    print(f"{target}: {count} files, {target.stat().st_size / 1e6:.1f} MB")


def zip_site_packages(site: Path, target: Path) -> None:
    zipped: list[Path] = []
    for entry in sorted(site.iterdir()):
        name = entry.name
        if (
            name in KEEP_ON_DISK
            or name == "__pycache__"
            or name.startswith("_virtualenv")
        ):
            continue
        if entry.is_dir():
            if name.endswith(".dist-info") or _has_extension(entry):
                continue
            if not any(entry.rglob("*.py")):
                continue
        elif entry.suffix != ".py":
            continue
        zipped.append(entry)

    for entry in zipped:
        _compile(entry, site, target)
    with zipfile.ZipFile(target, "w") as archive:
        count = sum(_add_tree(archive, entry, site) for entry in zipped)
    for entry in zipped:
        if entry.is_dir():
            shutil.rmtree(entry)
        else:
            entry.unlink()
            entry.with_suffix(".pyc").unlink(missing_ok=True)
            for cache in (site / "__pycache__").glob(f"{entry.stem}.*.pyc"):
                cache.unlink()
    (site / "zipped.pth").write_text(f"{target}\n")
    print(
        f"{target}: {count} files from {len(zipped)} packages, {target.stat().st_size / 1e6:.1f} MB"
    )
    print(
        "left on disk:",
        " ".join(
            sorted(p.name for p in site.iterdir() if not p.name.endswith(".dist-info"))
        ),
    )


if __name__ == "__main__":
    # Run with the virtual environment's own interpreter; the argument is where archives go.
    out = Path(sys.argv[1])
    zip_stdlib(out / "stdlib.zip")
    zip_site_packages(Path(site.getsitepackages()[0]), out / "site-packages.zip")
