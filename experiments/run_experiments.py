"""Run the controlled evaluation of chapter 3 (scenarios T1-T8) against the real application.

Every trial starts a fresh backend process with its own repository, password and Restic cache,
drives it only through the HTTP API that the dashboard uses, and checks each recovery
independently with SHA-256 hashes computed by this harness (not by the application).

Examples
  python experiments/run_experiments.py --out experiments/results/run1
  python experiments/run_experiments.py --scenarios core --datasets D1 --reps 1 --out /tmp/smoke
  # Off-site repository (one sub-path per trial; requires AWS_* variables for B2):
  python experiments/run_experiments.py --scenarios core --datasets D1 \\
      --repository-template "s3:https://s3.eu-central-003.backblazeb2.com/recoverly/{trial}" --out ...
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import random
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path

import datasets as ds
from harness import App, ResourceSampler, RestServer, copytree, du, parse_time, utcnow


class Recorder:
    def __init__(self, out: Path):
        self.out = out
        self.out.mkdir(parents=True, exist_ok=True)

    def write(self, scenario: str, record: dict):
        with (self.out / f'{scenario}.jsonl').open('a', encoding='utf-8') as handle:
            handle.write(json.dumps(record) + '\n')
        print(scenario, json.dumps({k: v for k, v in record.items() if not isinstance(v, (dict, list))})[:300],
              flush=True)


def environment() -> dict:
    restic = subprocess.run(['restic', 'version'], capture_output=True, text=True).stdout.strip()
    rclone = (subprocess.run(['rclone', 'version'], capture_output=True, text=True).stdout.splitlines() or [''])[0]
    import psutil
    return {'os': platform.platform(), 'python': platform.python_version(), 'restic': restic, 'rclone': rclone,
            'cpu_count': os.cpu_count(), 'cpu_model': _cpu_model(),
            'memory_gb': round(psutil.virtual_memory().total / 2**30, 1),
            'disk_free_gb': round(shutil.disk_usage('/').free / 2**30, 1), 'started_at': utcnow().isoformat()}


def _cpu_model() -> str:
    try:
        for line in Path('/proc/cpuinfo').read_text().splitlines():
            if line.startswith('model name'):
                return line.split(':', 1)[1].strip()
    except OSError:
        pass
    return 'unknown'


def pristine(name: str, cache: Path) -> Path:
    path = cache / name
    if not path.exists():
        ds.generate(ds.SPECS[name], cache)
    return path


def restored_manifest(job: dict) -> tuple[Path, dict]:
    root = Path(job['details']['restored_root'])
    return root, ds.manifest(root)


# ---------------------------------------------------------------- core trial: T1-T5, T8, baseline
def core_trial(name: str, rep: int, cache: Path, work: Path, rec: Recorder, repo_template: str | None):
    trial = f'{name}-r{rep}'
    tdir = work / trial
    src = tdir / 'source' / name
    shutil.copytree(pristine(name, cache), src)
    profile0 = ds.profile(src)
    repository = repo_template.format(trial=f'{trial}-{int(time.time())}') if repo_template else None
    app = App(tdir, repository=repository)
    local_repo = None if repository else Path(app.repository)
    r: dict = {'trial': trial, 'dataset': name, 'rep': rep, 'source_files': profile0['files'],
               'source_bytes': profile0['bytes'], 'repository': 'local' if local_repo else 'remote'}
    try:
        app.configure(src)
        init = app.run('POST', '/repository/init')
        r['init_status'], r['init_seconds'] = init['status'], init['duration_seconds']

        # T1 initial backup of the known dataset
        with ResourceSampler(app) as sampler:
            t1 = app.run('POST', '/backup')
        r.update(t1_status=t1['status'], t1_seconds=t1['duration_seconds'],
                 t1_data_added=t1['details']['data_added'], t1_files_new=t1['details']['files_new'],
                 t1_resources=sampler.result(), t1_snapshot=t1['details']['snapshot_id'])
        r['repo_after_t1'] = app.metrics()['repository']
        r['repo_disk_after_t1'] = du(local_repo) if local_repo else None
        r['baseline_full1_seconds'] = copytree(src, tdir / 'baseline' / 'full1')

        # T2 repeat backup after controlled changes
        r['t2_changes'] = ds.apply_changes(src, seed=ds.SPECS[name].seed * 100 + rep)
        ref2 = ds.manifest(src)
        t2 = app.run('POST', '/backup')
        r.update(t2_status=t2['status'], t2_seconds=t2['duration_seconds'], t2_data_added=t2['details']['data_added'],
                 t2_files_new=t2['details']['files_new'], t2_files_changed=t2['details']['files_changed'],
                 t2_snapshot=t2['details']['snapshot_id'])
        r['repo_after_t2'] = app.metrics()['repository']
        r['repo_disk_after_t2'] = du(local_repo) if local_repo else None
        r['baseline_full2_seconds'] = copytree(src, tdir / 'baseline' / 'full2')
        r['baseline_storage_bytes'] = du(tdir / 'baseline')
        snapshot_time = {s['id']: parse_time(s['time']) for s in app.snapshots()}

        # T3 delete an original file, recover it
        rng = random.Random(rep)
        victim = rng.choice(sorted(k for k in ref2 if k.endswith(('.csv', '.xlsx'))))
        (src / victim).unlink()
        t3 = app.run('POST', '/restore', json={'snapshot_id': r['t2_snapshot']})
        root = Path(t3['details']['restored_root'])
        t3_ok = (root / victim).is_file() and ds.sha256(root / victim) == ref2[victim]
        r.update(t3_status=t3['status'], t3_seconds=t3['duration_seconds'], t3_elapsed=t3['elapsed_seconds'],
                 t3_app_verified=bool((t3['details'] or {}).get('verification', {}).get('passed')),
                 t3_file_recovered=t3_ok)
        shutil.copy2(root / victim, src / victim)
        shutil.rmtree(t3['details']['target'], ignore_errors=True)

        # T5 remove the whole source directory (simulated workstation data loss), recover everything
        shutil.rmtree(src)
        incident = utcnow()
        with ResourceSampler(app) as sampler:
            t5 = app.run('POST', '/restore', json={'snapshot_id': r['t2_snapshot']})
        verify_start = time.perf_counter()
        root, recovered = restored_manifest(t5)
        independent_seconds = time.perf_counter() - verify_start
        mismatched = sum(1 for k, v in ref2.items() if recovered.get(k) != v)
        r.update(t5_status=t5['status'], t5_seconds=t5['duration_seconds'], t5_elapsed=t5['elapsed_seconds'],
                 t5_app_verified=bool((t5['details'] or {}).get('verification', {}).get('passed')),
                 t5_files_expected=len(ref2), t5_files_matched=len(ref2) - mismatched,
                 t5_unexpected_files=len(set(recovered) - set(ref2)),
                 t5_independent_verify_seconds=round(independent_seconds, 3),
                 t5_resources=sampler.result(),
                 t5_rpo_seconds=round((incident - snapshot_time[r['t2_snapshot']]).total_seconds(), 1))
        # Baseline recovery: copy the second full copy back and verify by hand-equivalent hashing
        base_start = time.perf_counter()
        copytree(tdir / 'baseline' / 'full2', tdir / 'baseline-restore')
        base_ok = ds.manifest(tdir / 'baseline-restore') == ref2
        r['baseline_restore_seconds'] = round(time.perf_counter() - base_start, 3)
        r['baseline_restore_verified'] = base_ok
        shutil.rmtree(tdir / 'baseline-restore')
        shutil.copytree(root, src)  # recovered data become the working copy again

        # T4 corrupt files (simulated ransomware-style encryption), back up the damaged state,
        # then recover the earlier good version
        corrupt = rng.sample(sorted(ref2), 10)
        for rel in corrupt:
            size = (src / rel).stat().st_size
            (src / rel).write_bytes(os.urandom(size))
        t4b = app.run('POST', '/backup')
        t4 = app.run('POST', '/restore', json={'snapshot_id': r['t2_snapshot']})
        root4 = Path(t4['details']['restored_root'])
        good = sum(1 for rel in corrupt if ds.sha256(root4 / rel) == ref2[rel])
        r.update(t4_backup_of_damage_status=t4b['status'], t4_damage_data_added=t4b['details']['data_added'],
                 t4_status=t4['status'], t4_seconds=t4['duration_seconds'],
                 t4_app_verified=bool((t4['details'] or {}).get('verification', {}).get('passed')),
                 t4_files_corrupted=len(corrupt), t4_files_recovered=good)

        # T8 repository integrity: the application's sampled check, plus a full read-data check
        t8 = app.run('POST', '/verify')
        r.update(t8_status=t8['status'], t8_seconds=t8['duration_seconds'])
        if local_repo:
            env = {**os.environ, 'RESTIC_REPOSITORY': app.repository, 'RESTIC_PASSWORD_FILE': str(app.password_file),
                   'RESTIC_CACHE_DIR': str(tdir / 'restic-cache')}
            start = time.perf_counter()
            full = subprocess.run(['restic', 'check', '--read-data'], env=env, capture_output=True, text=True)
            r.update(t8_full_read_ok=full.returncode == 0, t8_full_read_seconds=round(time.perf_counter() - start, 3))
        r['repo_final'] = app.metrics()['repository']
        r['app_metrics'] = {k: v for k, v in app.metrics().items() if k != 'repository'}
        app.export_csv(rec.out / f'jobs-{trial}.csv')
    finally:
        app.stop()
        rec.write('core', r)
        shutil.rmtree(tdir, ignore_errors=True)


# ---------------------------------------------------------------- T6 connectivity interruption
def t6_trial(variant: str, rep: int, cache: Path, work: Path, rec: Recorder, outage: float):
    tdir = work / f't6-{variant}-r{rep}'
    src = tdir / 'source' / 'D2'
    shutil.copytree(pristine('D2', cache), src)
    server = RestServer(tdir / 'remote')
    app = App(tdir, repository=server.url())
    r = {'trial': tdir.name, 'variant': variant, 'rep': rep, 'outage_seconds': outage if variant == 'transient' else None}
    try:
        app.configure(src)
        r['init_status'] = app.run('POST', '/repository/init')['status']
        job_id = app.submit('POST', '/backup')
        while app.job(job_id)['status'] != 'running':
            time.sleep(0.02)
        time.sleep(1.0)
        server.stop()
        cut = time.perf_counter()
        if variant == 'transient':
            time.sleep(outage)
            server.start()  # same port, so the repository URL is unchanged
        job = app.wait(job_id, timeout=1800)
        r.update(interrupted_status=job['status'], interrupted_seconds=job['duration_seconds'],
                 seconds_after_cut=round(time.perf_counter() - cut, 1),
                 message=job['message'][-300:])
        if variant == 'sustained':
            server.start()
        retry = app.run('POST', '/backup')
        r.update(retry_status=retry['status'], retry_seconds=retry['duration_seconds'])
        check = app.run('POST', '/verify')
        r.update(check_status=check['status'], check_message=check['message'][-400:])
        latest = app.snapshots()[0]['id']
        restore = app.run('POST', '/restore', json={'snapshot_id': latest})
        r.update(restore_status=restore['status'],
                 restore_verified=bool((restore['details'] or {}).get('verification', {}).get('passed')),
                 snapshots=len(app.snapshots()))
        r['app_metrics'] = {k: v for k, v in app.metrics().items() if k != 'repository'}
        app.export_csv(rec.out / f'jobs-{tdir.name}.csv')
    finally:
        app.stop()
        server.stop()
        rec.write('t6', r)
        shutil.rmtree(tdir, ignore_errors=True)


# ---------------------------------------------------------------- T7 invalid repository access
def t7_trial(rep: int, cache: Path, work: Path, rec: Recorder):
    tdir = work / f't7-r{rep}'
    src = tdir / 'source' / 'D1'
    shutil.copytree(pristine('D1', cache), src)
    r = {'trial': tdir.name, 'rep': rep}
    # (a) wrong Restic repository password
    good = App(tdir / 'a', password_file=tdir / 'good-password.txt')
    good.configure(src)
    good.run('POST', '/repository/init')
    r['a_control_backup'] = good.run('POST', '/backup')['status']
    good.stop()
    wrong_pw = tdir / 'wrong-password.txt'
    wrong_pw.write_text('not-the-repository-password-' + os.urandom(6).hex())
    bad = App(tdir / 'a', repository=str(tdir / 'a' / 'repository'), password_file=wrong_pw)
    try:
        bad.configure(src)
        job = bad.run('POST', '/backup')
        snaps = bad.client.get('/snapshots')
        secret = wrong_pw.read_text()
        r.update(a_backup_status=job['status'], a_message=job['message'][-200:], a_snapshots_http=snaps.status_code,
                 a_secret_leaked=secret in job['message'] or secret in snaps.text)
    finally:
        bad.stop()
    # (b) wrong credentials for the remote repository server
    correct = 'correct-' + os.urandom(6).hex()
    wrong = 'wrong-' + os.urandom(6).hex()
    server = RestServer(tdir / 'remote', user='recoverly', password=correct)
    try:
        bad = App(tdir / 'b-bad', repository=server.url('recoverly', wrong))
        try:
            bad.configure(src)
            job = bad.run('POST', '/repository/init')
            r.update(b_init_status=job['status'], b_message=job['message'][-200:],
                     b_secret_leaked=wrong in job['message'] or wrong in (tdir / 'b-bad' / 'appdata' / 'jobs.sqlite3').read_bytes().decode('latin-1'))
        finally:
            bad.stop()
        ok = App(tdir / 'b-ok', repository=server.url('recoverly', correct))
        try:
            ok.configure(src)
            r['b_control_init'] = ok.run('POST', '/repository/init')['status']
            r['b_control_backup'] = ok.run('POST', '/backup')['status']
        finally:
            ok.stop()
    finally:
        server.stop()
    rec.write('t7', r)
    shutil.rmtree(tdir, ignore_errors=True)


def t7_binding(work: Path, rec: Recorder):
    """The management API must not be reachable through a non-loopback interface."""
    app = App(work / 't7-binding')
    try:
        addresses = [a for a in subprocess.run(['hostname', '-I'], capture_output=True, text=True).stdout.split()
                     if ':' not in a and not a.startswith('127.')]
        results = {}
        for address in addresses:
            with socket.socket() as s:
                s.settimeout(2)
                results[address] = 'connected' if s.connect_ex((address, app.port)) == 0 else 'refused'
        with socket.socket() as s:
            results['127.0.0.1'] = 'connected' if s.connect_ex(('127.0.0.1', app.port)) == 0 else 'refused'
        rec.write('t7_binding', {'port': app.port, 'results': results})
    finally:
        app.stop()
        shutil.rmtree(work / 't7-binding', ignore_errors=True)


# ---------------------------------------------------------------- T8b repository corruption detection
def t8b_trial(rep: int, cache: Path, work: Path, rec: Recorder, sampled_checks: int = 5):
    tdir = work / f't8b-r{rep}'
    src = tdir / 'source' / 'D2'
    shutil.copytree(pristine('D2', cache), src)
    app = App(tdir)
    r = {'trial': tdir.name, 'rep': rep}
    try:
        app.configure(src)
        app.run('POST', '/repository/init')
        snapshot = app.run('POST', '/backup')['details']['snapshot_id']
        packs = sorted((Path(app.repository) / 'data').rglob('*'), key=lambda p: p.stat().st_size if p.is_file() else 0)
        packs = [p for p in packs if p.is_file()]
        rng = random.Random(rep)
        victim = rng.choice(packs)
        r.update(pack_count=len(packs), damaged_pack_bytes=victim.stat().st_size)
        victim.chmod(0o644)
        data = bytearray(victim.read_bytes())
        offset = rng.randint(len(data) // 4, len(data) // 2)
        data[offset:offset + 4096] = os.urandom(min(4096, len(data) - offset))
        victim.write_bytes(bytes(data))
        outcomes = [app.run('POST', '/verify')['status'] for _ in range(sampled_checks)]
        r.update(sampled_checks=sampled_checks, sampled_detected=outcomes.count('failed'))
        restore = app.run('POST', '/restore', json={'snapshot_id': snapshot})
        r.update(restore_status=restore['status'], restore_message=restore['message'][-240:])
        env = {**os.environ, 'RESTIC_REPOSITORY': app.repository, 'RESTIC_PASSWORD_FILE': str(app.password_file),
               'RESTIC_CACHE_DIR': str(tdir / 'restic-cache')}
        full = subprocess.run(['restic', 'check', '--read-data'], env=env, capture_output=True, text=True)
        r['full_read_detected'] = full.returncode != 0
    finally:
        app.stop()
        rec.write('t8b', r)
        shutil.rmtree(tdir, ignore_errors=True)


def pack_types(env: dict) -> dict[str, set]:
    """Map each repository pack file to the blob types it holds (from Restic's own index)."""
    out: dict[str, set] = {}
    ids = subprocess.run(['restic', 'list', 'index'], env=env, capture_output=True, text=True).stdout.split()
    for index_id in ids:
        index = json.loads(subprocess.run(['restic', 'cat', 'index', index_id], env=env,
                                          capture_output=True, text=True).stdout)
        for pack in index['packs']:
            out[pack['id']] = {b['type'] for b in pack['blobs']}
    return out


def t8c_trial(rep: int, cache: Path, work: Path, rec: Recorder, sampled_checks: int = 5):
    """Follow-up to T8b: damage a metadata (tree) pack and a data pack separately, and also restore
    without the local cache, as a replacement computer would after losing the workstation."""
    for target in ('tree', 'data'):
        tdir = work / f't8c-r{rep}-{target}'
        src = tdir / 'source' / 'D2'
        shutil.copytree(pristine('D2', cache), src)
        app = App(tdir)
        r = {'trial': tdir.name, 'rep': rep, 'damaged_type': target}
        try:
            app.configure(src)
            app.run('POST', '/repository/init')
            snapshot = app.run('POST', '/backup')['details']['snapshot_id']
            env = {**os.environ, 'RESTIC_REPOSITORY': app.repository, 'RESTIC_PASSWORD_FILE': str(app.password_file),
                   'RESTIC_CACHE_DIR': str(tdir / 'restic-cache')}
            types = pack_types(env)
            rng = random.Random(rep)
            candidates = sorted(pid for pid, t in types.items() if t == {target})
            victim = next((Path(app.repository) / 'data').rglob(rng.choice(candidates)))
            victim.chmod(0o644)
            data = bytearray(victim.read_bytes())
            offset = rng.randint(len(data) // 4, len(data) // 2)
            data[offset:offset + 4096] = os.urandom(min(4096, len(data) - offset))
            victim.write_bytes(bytes(data))
            r['damaged_pack_bytes'] = len(data)
            outcomes = [app.run('POST', '/verify')['status'] for _ in range(sampled_checks)]
            r.update(sampled_checks=sampled_checks, sampled_detected=outcomes.count('failed'))
            restore = app.run('POST', '/restore', json={'snapshot_id': snapshot})
            verification = (restore['details'] or {}).get('verification') or {}
            r.update(app_restore_status=restore['status'], app_restore_verified=bool(verification.get('passed')))
            fresh = subprocess.run(['restic', 'restore', snapshot, '--target', str(tdir / 'fresh'), '--verify',
                                    '--no-cache'], env=env, capture_output=True, text=True)
            r['nocache_restore_failed'] = fresh.returncode != 0
            full = subprocess.run(['restic', 'check', '--read-data'], env=env, capture_output=True, text=True)
            r['full_read_detected'] = full.returncode != 0
        finally:
            app.stop()
            rec.write('t8c', r)
            shutil.rmtree(tdir, ignore_errors=True)


# ---------------------------------------------------------------- scheduled backups and achieved RPO
def schedule_trial(cache: Path, work: Path, rec: Recorder, minutes: int, duration_minutes: float,
                   edit_every: float = 300):
    tdir = work / 'schedule'
    src = tdir / 'source' / 'D1'
    shutil.copytree(pristine('D1', cache), src)
    app = App(tdir)
    start = utcnow()
    try:
        app.configure(src)
        app.run('POST', '/repository/init')
        app.configure(src, schedule_minutes=minutes, scheduled=True)
        enabled_at = utcnow()
        samples, i = [], 0
        while (utcnow() - start).total_seconds() < duration_minutes * 60:
            time.sleep(60)
            i += 1
            if i % max(1, int(edit_every // 60)) == 0:
                with (src / 'Documents' / 'daily_log.txt').open('a') as handle:
                    handle.write(f'{utcnow().isoformat()} sales entry\n')
            m = app.metrics()
            samples.append({'t': utcnow().isoformat(), 'rpo_seconds': m['recovery_point_age_seconds']})
        jobs = sorted(app.client.get('/jobs', params={'limit': 1000}).json(), key=lambda j: j['started_at'])
        backups = [{'started_at': j['started_at'], 'status': j['status'], 'duration_seconds': j['duration_seconds']}
                   for j in jobs if j['kind'] == 'backup']
        rec.write('schedule', {'interval_minutes': minutes, 'enabled_at': enabled_at.isoformat(),
                               'observed_minutes': duration_minutes, 'backups': backups, 'rpo_samples': samples})
        app.export_csv(rec.out / 'jobs-schedule.csv')
    finally:
        app.stop()
        shutil.rmtree(tdir, ignore_errors=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--scenarios', default='core,t6,t7,t8b')
    parser.add_argument('--datasets', nargs='*', default=['D1', 'D2', 'D3'])
    parser.add_argument('--reps', type=int, default=5)
    parser.add_argument('--work', type=Path, default=None, help='scratch directory (default: system temp)')
    parser.add_argument('--repository-template', default=None)
    parser.add_argument('--outage', type=float, default=15.0)
    parser.add_argument('--schedule-minutes', type=int, default=15)
    parser.add_argument('--schedule-duration', type=float, default=64)
    args = parser.parse_args()
    work = args.work or Path(tempfile.mkdtemp(prefix='recoverly-exp-'))
    cache = work / 'datasets'
    rec = Recorder(args.out)
    (args.out / 'environment.json').write_text(json.dumps(environment(), indent=2))
    scenarios = args.scenarios.split(',')
    for name in args.datasets:
        (args.out / f'profile-{name}.json').write_text(json.dumps(ds.profile(pristine(name, cache)), indent=2))
    if 'schedule' in scenarios:
        schedule_trial(cache, work, rec, args.schedule_minutes, args.schedule_duration)
    if 'core' in scenarios:
        for rep in range(1, args.reps + 1):          # interleave datasets to spread any drift
            for name in args.datasets:
                core_trial(name, rep, cache, work, rec, args.repository_template)
    if 't6' in scenarios:
        for rep in range(1, args.reps + 1):
            t6_trial('transient', rep, cache, work, rec, args.outage)
            t6_trial('sustained', rep, cache, work, rec, args.outage)
    if 't7' in scenarios:
        t7_binding(work, rec)
        for rep in range(1, args.reps + 1):
            t7_trial(rep, cache, work, rec)
    if 't8c' in scenarios:
        for rep in range(1, args.reps + 1):
            t8c_trial(rep, cache, work, rec)
    if 't8b' in scenarios:
        for rep in range(1, args.reps + 1):
            t8b_trial(rep, cache, work, rec)
    (args.out / 'finished.txt').write_text(utcnow().isoformat())


if __name__ == '__main__':
    main()
