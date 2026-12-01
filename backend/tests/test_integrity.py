from pathlib import Path
from app import integrity


def test_manifest_and_compare(tmp_path: Path):
    source = tmp_path / 'source'
    (source / 'sub').mkdir(parents=True)
    (source / 'a.txt').write_text('version A')
    (source / 'sub' / 'b.bin').write_bytes(b'\x00\x01')
    manifest = integrity.build_manifest(source)
    assert set(manifest) == {'a.txt', 'sub/b.bin'}
    assert integrity.compare(manifest, source)['passed']

    (source / 'a.txt').write_text('version B')
    (source / 'sub' / 'b.bin').unlink()
    result = integrity.compare(manifest, source)
    assert not result['passed']
    assert result['mismatched'] == 1 and result['missing'] == 1


def test_snapshot_subpath_mapping():
    assert integrity.snapshot_subpath('/home/u/data') == '/home/u/data'
    assert integrity.snapshot_subpath(r'C:\Users\Op\Records') == '/C/Users/Op/Records'
    assert integrity.snapshot_subpath('C:/Users/Op/Records/') == '/C/Users/Op/Records'
