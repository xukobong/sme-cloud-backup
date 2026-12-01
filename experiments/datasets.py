"""Deterministic synthetic SME datasets for the evaluation (paper section 3.19).

No real business or personal data is used. Every dataset is generated from a fixed seed,
so another researcher can regenerate byte-identical files and repeat the trials.

  D1  Office records   text documents and spreadsheets only (highly compressible)
  D2  Mixed small      documents, spreadsheets, photographs and archives
  D3  Mixed large      the same composition as D2 at roughly four times the volume
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import random
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image

WORDS = ('invoice customer payment supplier delivery account balance order receipt quantity '
         'naira transfer branch staff payroll inventory stock warehouse contract service '
         'quotation approval manager office abuja wuse garki client schedule project report '
         'record ledger tax vat month quarter annual meeting minutes policy backup review '
         'outstanding settled pending total discount credit debit purchase sales return').split()


@dataclass(frozen=True)
class Spec:
    name: str
    label: str
    seed: int
    documents: int          # .txt / .md / .docx
    spreadsheets: int       # .csv / .xlsx
    photos: int             # .jpg
    archives: int           # .zip
    doc_kb: tuple[int, int] = (8, 120)
    sheet_rows: tuple[int, int] = (200, 3000)
    photo_px: tuple[int, int] = (480, 900)
    archive_kb: tuple[int, int] = (300, 1500)


SPECS = {
    'D1': Spec('D1', 'Office records (documents and spreadsheets)', 101,
               documents=220, spreadsheets=120, photos=0, archives=0),
    'D2': Spec('D2', 'Mixed small (documents, spreadsheets, photos, archives)', 202,
               documents=260, spreadsheets=140, photos=180, archives=20),
    'D3': Spec('D3', 'Mixed large (documents, spreadsheets, photos, archives)', 303,
               documents=900, spreadsheets=500, photos=720, archives=80),
}

CATEGORY = {'.txt': 'documents', '.md': 'documents', '.docx': 'documents',
            '.csv': 'spreadsheets', '.xlsx': 'spreadsheets',
            '.jpg': 'photos', '.zip': 'archives'}


def _sentence(rng: random.Random) -> str:
    words = [rng.choice(WORDS) for _ in range(rng.randint(6, 18))]
    return ' '.join(words).capitalize() + '.'


def _text(rng: random.Random, kb: int) -> str:
    out, size = [], 0
    while size < kb * 1024:
        para = ' '.join(_sentence(rng) for _ in range(rng.randint(3, 8)))
        out.append(para)
        size += len(para) + 2
    return '\n\n'.join(out)


def _csv(rng: random.Random, rows: int) -> str:
    lines = ['date,reference,customer,description,quantity,unit_price,amount,status']
    for i in range(rows):
        qty, price = rng.randint(1, 40), rng.randint(500, 250000)
        lines.append(f'2026-{rng.randint(1,12):02d}-{rng.randint(1,28):02d},INV-{rng.randint(10000,99999)},'
                     f'CUST-{rng.randint(100,999)},{rng.choice(WORDS)} {rng.choice(WORDS)},{qty},{price},'
                     f'{qty*price},{rng.choice(("paid","pending","overdue"))}')
    return '\n'.join(lines) + '\n'


def _entry(name: str, method: int) -> zipfile.ZipInfo:
    # A fixed timestamp keeps generated archives byte-identical between runs.
    info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
    info.compress_type = method
    return info


def _office_zip(members: dict[str, str]) -> bytes:
    """Office Open XML files are ZIP containers; this reproduces their pre-compressed nature."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, content in members.items():
            archive.writestr(_entry(name, zipfile.ZIP_DEFLATED), content)
    return buffer.getvalue()


def _photo(rng: random.Random, spec: Spec) -> bytes:
    """Photograph-like JPEG: smooth gradient plus sensor-style noise (poorly compressible)."""
    w = rng.randint(*spec.photo_px)
    h = int(w * 0.75)
    noise = Image.frombytes('RGB', (w, h), rng.randbytes(w * h * 3))
    gradient = Image.linear_gradient('L').resize((w, h)).convert('RGB')
    image = Image.blend(gradient, noise, 0.55)
    out = io.BytesIO()
    image.save(out, 'JPEG', quality=rng.randint(80, 92))
    return out.getvalue()


def _archive(rng: random.Random, spec: Spec) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_STORED) as archive:
        for i in range(rng.randint(2, 5)):
            archive.writestr(_entry(f'scan_{i:03d}.bin', zipfile.ZIP_STORED),
                             rng.randbytes(rng.randint(*spec.archive_kb) * 1024 // 3))
    return buffer.getvalue()


def write_file(path: Path, data: bytes | str):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data.encode('utf-8') if isinstance(data, str) else data)


def generate(spec: Spec, root: Path) -> Path:
    """Create the dataset under root/<name>; returns the dataset directory."""
    rng = random.Random(spec.seed)
    target = root / spec.name
    folders = ['Finance', 'Sales', 'HR', 'Operations', 'Admin']
    for i in range(spec.documents):
        folder = target / 'Documents' / rng.choice(folders)
        kind = rng.choice(('txt', 'md', 'docx'))
        body = _text(rng, rng.randint(*spec.doc_kb))
        if kind == 'docx':
            write_file(folder / f'letter_{i:04d}.docx', _office_zip({'word/document.xml': f'<w:document>{body}</w:document>'}))
        else:
            write_file(folder / f'memo_{i:04d}.{kind}', body)
    for i in range(spec.spreadsheets):
        folder = target / 'Spreadsheets' / rng.choice(folders)
        rows = rng.randint(*spec.sheet_rows)
        if rng.random() < 0.5:
            write_file(folder / f'ledger_{i:04d}.csv', _csv(rng, rows))
        else:
            write_file(folder / f'workbook_{i:04d}.xlsx', _office_zip({'xl/worksheets/sheet1.xml': _csv(rng, rows)}))
    for i in range(spec.photos):
        write_file(target / 'Photos' / f'IMG_{i:05d}.jpg', _photo(rng, spec))
    for i in range(spec.archives):
        write_file(target / 'Archives' / f'scans_{i:03d}.zip', _archive(rng, spec))
    return target


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def manifest(root: Path) -> dict[str, str]:
    """Independent reference hashes, computed by the harness rather than the application."""
    return {p.relative_to(root).as_posix(): sha256(p)
            for p in sorted(root.rglob('*')) if p.is_file()}


def profile(root: Path) -> dict:
    """File count and logical bytes per category (the 'recorded dataset profile' of section 3.19)."""
    stats: dict[str, dict] = {}
    for p in root.rglob('*'):
        if p.is_file():
            cat = CATEGORY.get(p.suffix, 'other')
            entry = stats.setdefault(cat, {'files': 0, 'bytes': 0})
            entry['files'] += 1
            entry['bytes'] += p.stat().st_size
    return {'files': sum(v['files'] for v in stats.values()),
            'bytes': sum(v['bytes'] for v in stats.values()),
            'by_category': stats}


def apply_changes(root: Path, seed: int, fraction: float = 0.05, dataset: str | None = None) -> dict:
    """Scenario T2: controlled edits to about `fraction` of the files.

    Text and CSV files receive appended content (typical record updates), a share of
    photos is replaced with new images, and new files are added. Returns what changed."""
    rng = random.Random(seed)
    files = sorted(p for p in root.rglob('*') if p.is_file())
    target = max(1, int(len(files) * fraction))
    editable = [p for p in files if p.suffix in ('.txt', '.md', '.csv')]
    photos = [p for p in files if p.suffix == '.jpg']
    modified, replaced, added, changed_bytes = [], [], [], 0
    for p in rng.sample(editable, min(len(editable), int(target * 0.6) or 1)):
        extra = ('\n' + _text(rng, rng.randint(2, 10))) if p.suffix != '.csv' else _csv(rng, rng.randint(20, 120)).split('\n', 1)[1]
        with p.open('a', encoding='utf-8') as handle:
            handle.write(extra)
        modified.append(p.relative_to(root).as_posix())
        changed_bytes += len(extra.encode())
    spec = SPECS[dataset or root.name]
    for p in rng.sample(photos, min(len(photos), int(target * 0.2))):
        data = _photo(rng, spec)
        p.write_bytes(data)
        replaced.append(p.relative_to(root).as_posix())
        changed_bytes += len(data)
    for i in range(max(1, int(target * 0.2))):
        p = root / 'Documents' / 'New' / f'new_record_{seed}_{i:03d}.txt'
        body = _text(rng, rng.randint(4, 40))
        write_file(p, body)
        added.append(p.relative_to(root).as_posix())
        changed_bytes += len(body.encode())
    return {'files_modified': len(modified), 'photos_replaced': len(replaced), 'files_added': len(added),
            'changed_files': len(modified) + len(replaced) + len(added), 'changed_bytes': changed_bytes,
            'total_files_before': len(files)}


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Generate the synthetic evaluation datasets.')
    parser.add_argument('out', type=Path)
    parser.add_argument('--only', nargs='*', default=list(SPECS))
    args = parser.parse_args()
    for name in args.only:
        path = generate(SPECS[name], args.out)
        print(name, json.dumps(profile(path)))
