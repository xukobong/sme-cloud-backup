"""Summarise experiment records into the tables and figures used in chapter 4.

  python experiments/analyze.py experiments/results/2026-12-01
Writes summary.json, tables.md and figures/*.png into the results directory.
"""
from __future__ import annotations

import json
import math
import statistics as st
import sys
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

T95 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262}
MB = 1_000_000


def load(path: Path, name: str) -> list[dict]:
    f = path / f'{name}.jsonl'
    return [json.loads(l) for l in f.read_text().splitlines() if l.strip()] if f.exists() else []


def describe(values: list[float]) -> dict:
    values = [v for v in values if v is not None]
    n = len(values)
    if not n:
        return {'n': 0}
    mean = st.fmean(values)
    sd = st.stdev(values) if n > 1 else 0.0
    half = T95.get(n - 1, 1.96) * sd / math.sqrt(n) if n > 1 else 0.0
    return {'n': n, 'mean': mean, 'sd': sd, 'min': min(values), 'max': max(values),
            'ci_low': mean - half, 'ci_high': mean + half}


def wilson(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (float('nan'), float('nan'))
    p = successes / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (max(0.0, centre - half) * 100, min(1.0, centre + half) * 100)


def rate(successes: int, n: int) -> dict:
    lo, hi = wilson(successes, n)
    return {'successes': successes, 'attempts': n, 'percent': 100 * successes / n if n else None,
            'wilson_low': lo, 'wilson_high': hi}


def fmt(d: dict, digits: int = 2, scale: float = 1.0) -> str:
    if not d.get('n'):
        return '–'
    return (f"{d['mean']/scale:.{digits}f} ± {d['sd']/scale:.{digits}f} "
            f"[{d['min']/scale:.{digits}f}–{d['max']/scale:.{digits}f}]")


def analyse(out: Path) -> dict:
    core = load(out, 'core')
    datasets = sorted({r['dataset'] for r in core})
    s: dict = {'environment': json.loads((out / 'environment.json').read_text()), 'datasets': {}}
    for name in datasets:
        p = out / f'profile-{name}.json'
        s['datasets'][name] = json.loads(p.read_text()) if p.exists() else {}

    per = {}
    for name in datasets:
        rows = [r for r in core if r['dataset'] == name]
        g = lambda k: [r.get(k) for r in rows]
        per[name] = {
            'n': len(rows),
            'source_mb': describe([r['source_bytes'] / MB for r in rows]),
            't1_seconds': describe(g('t1_seconds')),
            't1_throughput_mb_s': describe([r['source_bytes'] / MB / r['t1_seconds'] for r in rows if r.get('t1_seconds')]),
            't2_seconds': describe(g('t2_seconds')),
            't2_changed_files': describe([r['t2_changes']['changed_files'] for r in rows]),
            't2_changed_mb': describe([r['t2_changes']['changed_bytes'] / MB for r in rows]),
            't2_data_added_mb': describe([r['t2_data_added'] / MB for r in rows]),
            'repo_t1_mb': describe([r['repo_after_t1']['total_size'] / MB for r in rows]),
            'repo_t2_mb': describe([r['repo_after_t2']['total_size'] / MB for r in rows]),
            'repo_growth_t2_mb': describe([(r['repo_after_t2']['total_size'] - r['repo_after_t1']['total_size']) / MB for r in rows]),
            'compression_ratio_t1': describe([r['repo_after_t1']['compression_ratio'] for r in rows]),
            'efficiency_t2': describe([2 * r['source_bytes'] / r['repo_after_t2']['total_size'] for r in rows]),
            'baseline_storage_mb': describe([r['baseline_storage_bytes'] / MB for r in rows]),
            'baseline_full1_seconds': describe(g('baseline_full1_seconds')),
            'baseline_full2_seconds': describe(g('baseline_full2_seconds')),
            'baseline_restore_seconds': describe(g('baseline_restore_seconds')),
            't3_seconds': describe(g('t3_seconds')),
            't5_seconds': describe(g('t5_seconds')),
            't5_elapsed': describe(g('t5_elapsed')),
            't4_seconds': describe(g('t4_seconds')),
            't4_damage_mb': describe([r['t4_damage_data_added'] / MB for r in rows]),
            't8_seconds': describe(g('t8_seconds')),
            't8_full_read_seconds': describe(g('t8_full_read_seconds')),
            't5_rpo_seconds': describe(g('t5_rpo_seconds')),
            'init_seconds': describe(g('init_seconds')),
            't1_peak_rss_mb': describe([r['t1_resources']['peak_rss_mb'] for r in rows]),
            't1_cpu_seconds': describe([r['t1_resources']['cpu_seconds'] for r in rows]),
            't5_peak_rss_mb': describe([r['t5_resources']['peak_rss_mb'] for r in rows]),
            'repo_final_mb': describe([r['repo_final']['total_size'] / MB for r in rows]),
        }
    s['per_dataset'] = per

    backups = [(r.get('t1_status'), r.get('t2_status'), r.get('t4_backup_of_damage_status')) for r in core]
    backup_ok = sum(x == 'completed' for b in backups for x in b)
    restores = [(r.get('t3_status') == 'completed' and r.get('t3_app_verified') and r.get('t3_file_recovered'),
                 r.get('t5_status') == 'completed' and r.get('t5_app_verified') and r.get('t5_files_matched') == r.get('t5_files_expected'),
                 r.get('t4_status') == 'completed' and r.get('t4_app_verified') and r.get('t4_files_recovered') == r.get('t4_files_corrupted'))
                for r in core]
    s['rates'] = {
        'backup': rate(backup_ok, 3 * len(core)),
        'restore_verified': rate(sum(x for t in restores for x in t), 3 * len(core)),
        'restore_t3': rate(sum(t[0] for t in restores), len(core)),
        'restore_t5': rate(sum(t[1] for t in restores), len(core)),
        'restore_t4': rate(sum(t[2] for t in restores), len(core)),
        'files_t5': {'matched': sum(r.get('t5_files_matched', 0) for r in core),
                     'expected': sum(r.get('t5_files_expected', 0) for r in core),
                     'unexpected': sum(r.get('t5_unexpected_files', 0) for r in core)},
        'files_t4': {'recovered': sum(r.get('t4_files_recovered', 0) for r in core),
                     'corrupted': sum(r.get('t4_files_corrupted', 0) for r in core)},
        'repository_check': rate(sum(r.get('t8_status') == 'completed' for r in core), len(core)),
        'full_read_check': rate(sum(bool(r.get('t8_full_read_ok')) for r in core), len(core)),
        'baseline_restore': rate(sum(bool(r.get('baseline_restore_verified')) for r in core), len(core)),
    }

    t6 = load(out, 't6')
    s['t6'] = {}
    for variant in ('transient', 'sustained'):
        every = [r for r in t6 if r['variant'] == variant]
        # A trial only tests interruption if the backup was still running when the connection was cut.
        # (The harness waits for the job outcome straight after the cut in the sustained variant, so an
        # outcome within half a second means the job had already finished.)
        not_exercised = [r for r in every if variant == 'sustained' and r['interrupted_status'] == 'completed'
                         and r['seconds_after_cut'] < 0.5]
        rows = [r for r in every if r not in not_exercised]
        s['t6'][variant] = {
            'runs': len(every), 'not_exercised': len(not_exercised),
            'n': len(rows),
            'interrupted_completed': sum(r['interrupted_status'] == 'completed' for r in rows),
            'interrupted_failed': sum(r['interrupted_status'] == 'failed' for r in rows),
            'seconds_to_outcome': describe([r['interrupted_seconds'] for r in rows]),
            'retry_completed': sum(r.get('retry_status') == 'completed' for r in rows),
            'check_completed': sum(r.get('check_status') == 'completed' for r in rows),
            'check_messages': sorted({(r.get('check_message') or '')[-160:] for r in rows if r.get('check_status') != 'completed'}),
            'restore_verified': sum(bool(r.get('restore_verified')) for r in rows),
            'failure_messages': sorted({r['message'][-120:] for r in rows if r['interrupted_status'] == 'failed'}),
        }
    t7 = load(out, 't7')
    s['t7'] = {
        'n': len(t7),
        'wrong_password_rejected': sum(r.get('a_backup_status') == 'failed' and r.get('a_snapshots_http') == 409 for r in t7),
        'wrong_credentials_rejected': sum(r.get('b_init_status') == 'failed' for r in t7),
        'secret_leaks': sum(bool(r.get('a_secret_leaked')) + bool(r.get('b_secret_leaked')) for r in t7),
        'controls_ok': sum(r.get('a_control_backup') == 'completed' and r.get('b_control_backup') == 'completed' for r in t7),
        'messages': sorted({r.get('a_message', '') for r in t7} | {r.get('b_message', '') for r in t7}),
        'binding': load(out, 't7_binding'),
    }
    t8b = load(out, 't8b')
    s['t8b'] = {
        'n': len(t8b),
        'sampled_checks': sum(r['sampled_checks'] for r in t8b),
        'sampled_detected': sum(r['sampled_detected'] for r in t8b),
        'restore_failed': sum(r['restore_status'] == 'failed' for r in t8b),
        'full_read_detected': sum(bool(r['full_read_detected']) for r in t8b),
        'pack_count': describe([r['pack_count'] for r in t8b]),
    }
    t8c = load(out, 't8c')
    s['t8c'] = {}
    for kind in ('tree', 'data'):
        rows = [r for r in t8c if r['damaged_type'] == kind]
        s['t8c'][kind] = {
            'n': len(rows),
            'sampled_checks': sum(r['sampled_checks'] for r in rows),
            'sampled_detected': sum(r['sampled_detected'] for r in rows),
            'app_restore_failed': sum(r['app_restore_status'] == 'failed' for r in rows),
            'app_restore_verified': sum(bool(r['app_restore_verified']) for r in rows),
            'nocache_restore_failed': sum(bool(r['nocache_restore_failed']) for r in rows),
            'full_read_detected': sum(bool(r['full_read_detected']) for r in rows),
            'false_success': sum(r['app_restore_status'] == 'completed' and not r['app_restore_verified'] for r in rows),
        }
    sched = load(out, 'schedule')
    if sched:
        rec = sched[0]
        from datetime import datetime
        starts = [datetime.fromisoformat(b['started_at']) for b in rec['backups']]
        enabled = datetime.fromisoformat(rec['enabled_at'])
        gaps = [(b - a).total_seconds() / 60 for a, b in zip([enabled] + starts, starts)]
        s['schedule'] = {'interval_minutes': rec['interval_minutes'], 'observed_minutes': rec['observed_minutes'],
                         'backups': len(rec['backups']),
                         'completed': sum(b['status'] == 'completed' for b in rec['backups']),
                         'gaps_minutes': gaps, 'durations': describe([b['duration_seconds'] for b in rec['backups']]),
                         'max_rpo_minutes': max((x['rpo_seconds'] or 0) for x in rec['rpo_samples']) / 60
                         if any(x['rpo_seconds'] for x in rec['rpo_samples']) else None}
    return s


def figures(out: Path, s: dict):
    fig_dir = out / 'figures'
    fig_dir.mkdir(exist_ok=True)
    plt.rcParams.update({'font.family': 'DejaVu Serif', 'font.size': 10, 'axes.spines.top': False,
                         'axes.spines.right': False})
    names = list(s['per_dataset'])
    per = s['per_dataset']
    x = range(len(names))
    blue, grey, orange = '#2a5a8a', '#9aa5b1', '#c26a2a'

    # Figure 4.4 backup duration, initial vs incremental
    fig, ax = plt.subplots(figsize=(6.4, 3.6), dpi=200)
    w = 0.36
    for off, key, colour, label in ((-w/2, 't1_seconds', blue, 'T1 initial backup'), (w/2, 't2_seconds', grey, 'T2 repeat backup after ~5% changes')):
        means = [per[n][key]['mean'] for n in names]
        errs = [per[n][key]['ci_high'] - per[n][key]['mean'] for n in names]
        ax.bar([i + off for i in x], means, w, yerr=errs, capsize=3, color=colour, label=label)
    ax.set_xticks(list(x), [f"{n}\n({per[n]['source_mb']['mean']:.0f} MB)" for n in names])
    ax.set_ylabel('Job duration (s)')
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout(); fig.savefig(fig_dir / 'fig4_4_backup_duration.png'); plt.close(fig)

    # Figure 4.5 storage: two full copies vs restic repository after two snapshots
    fig, ax = plt.subplots(figsize=(6.4, 3.6), dpi=200)
    for off, key, colour, label in ((-w/2, 'baseline_storage_mb', grey, 'Manual baseline: two full copies'),
                                    (w/2, 'repo_t2_mb', blue, 'Recoverly repository: two snapshots')):
        ax.bar([i + off for i in x], [per[n][key]['mean'] for n in names], w, color=colour, label=label)
    ax.set_xticks(list(x), names)
    ax.set_ylabel('Storage consumed (MB)')
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout(); fig.savefig(fig_dir / 'fig4_5_storage.png'); plt.close(fig)

    # Figure 4.6 restore duration per scenario
    fig, ax = plt.subplots(figsize=(6.4, 3.6), dpi=200)
    w = 0.26
    for off, key, colour, label in ((-w, 't3_seconds', '#6b8fb3', 'T3 deleted file'),
                                    (0, 't4_seconds', grey, 'T4 earlier version'),
                                    (w, 't5_seconds', blue, 'T5 whole directory')):
        means = [per[n][key]['mean'] for n in names]
        errs = [per[n][key]['ci_high'] - per[n][key]['mean'] for n in names]
        ax.bar([i + off for i in x], means, w, yerr=errs, capsize=3, color=colour, label=label)
    ax.set_xticks(list(x), names)
    ax.set_ylabel('Restore job duration incl. verification (s)')
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout(); fig.savefig(fig_dir / 'fig4_6_restore_duration.png'); plt.close(fig)


def tables(out: Path, s: dict):
    per = s['per_dataset']
    lines = ['| Measure | ' + ' | '.join(per) + ' |', '|---|' + '---|' * len(per)]
    rows = [('Initial backup T1 (s)', 't1_seconds', 2), ('Repeat backup T2 (s)', 't2_seconds', 2),
            ('Restore T3 (s)', 't3_seconds', 2), ('Restore T4 (s)', 't4_seconds', 2), ('Restore T5 (s)', 't5_seconds', 2),
            ('Repository after T2 (MB)', 'repo_t2_mb', 1), ('Baseline storage (MB)', 'baseline_storage_mb', 1)]
    for label, key, d in rows:
        lines.append(f'| {label} | ' + ' | '.join(fmt(per[n][key], d) for n in per) + ' |')
    (out / 'tables.md').write_text('\n'.join(lines) + '\n')


if __name__ == '__main__':
    out = Path(sys.argv[1])
    summary = analyse(out)
    (out / 'summary.json').write_text(json.dumps(summary, indent=2, default=str))
    figures(out, summary)
    tables(out, summary)
    print(json.dumps(summary['rates'], indent=1))
