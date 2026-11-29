"""SHA-256 reference manifests and restored-file comparison (paper requirement SEC-02)."""
import hashlib
import os
import re
from pathlib import Path, PurePosixPath

_CHUNK = 1024 * 1024


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for block in iter(lambda: handle.read(_CHUNK), b''):
            digest.update(block)
    return digest.hexdigest()


def build_manifest(root: Path) -> dict[str, dict]:
    """Map each regular file (POSIX-style relative path) to its size and SHA-256."""
    manifest = {}
    for directory, _dirs, files in os.walk(root):
        for name in files:
            path = Path(directory) / name
            if path.is_symlink() or not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            manifest[rel] = {'size': path.stat().st_size, 'sha256': sha256(path)}
    return manifest


def restored_root(target: Path, snapshot_path: str) -> Path:
    """Restic recreates the absolute snapshot path below the restore target.
    Windows paths such as C:\\Data are stored and restored as C/Data."""
    match = re.match(r'^([A-Za-z]):[\\/]*(.*)$', snapshot_path)
    if match:
        parts = [match.group(1), *re.split(r'[\\/]+', match.group(2))]
    else:
        parts = list(PurePosixPath(snapshot_path).parts)
        if parts and parts[0] == '/':
            parts = parts[1:]
    return target.joinpath(*[p for p in parts if p])


def compare(reference: dict[str, dict], root: Path, sample_limit: int = 10) -> dict:
    """Compare restored files with the reference manifest captured at backup time."""
    matched, mismatched, missing = 0, [], []
    for rel, expected in reference.items():
        path = root / PurePosixPath(rel)
        if not path.is_file():
            missing.append(rel)
        elif path.stat().st_size != expected['size'] or sha256(path) != expected['sha256']:
            mismatched.append(rel)
        else:
            matched += 1
    extra = 0
    if root.is_dir():
        for directory, _dirs, files in os.walk(root):
            for name in files:
                if (Path(directory) / name).relative_to(root).as_posix() not in reference:
                    extra += 1
    return {'expected_files': len(reference), 'matched': matched,
            'mismatched': len(mismatched), 'missing': len(missing), 'unexpected': extra,
            'mismatched_examples': mismatched[:sample_limit],
            'missing_examples': missing[:sample_limit],
            'passed': not mismatched and not missing}
