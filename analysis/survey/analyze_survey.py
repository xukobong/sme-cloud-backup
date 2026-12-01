"""Descriptive analysis of the SME requirements questionnaire (Chapter 4, section 4.2.2).

  python analysis/survey/analyze_survey.py <questionnaire.xlsx> <output-dir>

Reads the respondent-level sheet ('Raw_Data'), recomputes every statistic from it, cross-checks the
workbook's own summary sheet, and writes aggregate results only (no respondent-level data):
summary.json and figures. Scale: 4 = Strongly Agree, 3 = Agree, 2 = Disagree, 1 = Strongly Disagree.
Decision rule: an item is 'Agreed' when its mean is at least the criterion mean of 2.50.
"""
from __future__ import annotations

import json
import statistics as st
import sys
from collections import Counter
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import openpyxl

PROFILE = ['Business_Sector', 'Business_Size', 'Respondent_Role', 'Years_in_Operation', 'Current_Backup_Method',
           'Backup_Frequency', 'Experienced_Data_Loss_or_Disruption', 'Internet_Reliability', 'Cloud_Service_Use']
ITEMS = [f'Q{i}' for i in range(1, 21)]
# Groupings of items measuring one construct (section 3.7: alpha only for such sets).
CONSTRUCTS = {
    'Current backup practice': ['Q1', 'Q2', 'Q3', 'Q4', 'Q6'],
    'Importance of proposed system features': ['Q7', 'Q8', 'Q9', 'Q10', 'Q11', 'Q12', 'Q13', 'Q14', 'Q15', 'Q16'],
    'Perceived adoption barriers': ['Q17', 'Q18'],
}
CRITERION = 2.5


def load(path: Path):
    wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
    rows = list(wb['Raw_Data'].iter_rows(values_only=True))
    header = list(rows[0])
    data = [dict(zip(header, r)) for r in rows[1:] if any(v is not None for v in r)]
    for r in data:
        for q in ITEMS:
            r[q] = int(r[q])
            assert 1 <= r[q] <= 4, (r['Respondent_ID'], q, r[q])
    statements = {row[0]: row[1] for row in wb['Likert_Summary'].iter_rows(min_row=2, values_only=True) if row[0]}
    sheet_summary = {row[0]: row for row in wb['Likert_Summary'].iter_rows(min_row=2, values_only=True) if row[0]}
    return data, statements, sheet_summary


def item_stats(rows, q):
    values = [r[q] for r in rows]
    c = Counter(values)
    n = len(values)
    mean = st.fmean(values)
    return {'n': n, 'SA': c[4], 'A': c[3], 'D': c[2], 'SD': c[1], 'agree_pct': 100 * (c[4] + c[3]) / n,
            'mean': mean, 'sd': st.stdev(values), 'median': st.median(values),
            'decision': 'Agreed' if mean >= CRITERION else 'Disagreed'}


def cronbach_alpha(rows, items):
    k = len(items)
    item_var = sum(st.variance([r[q] for r in rows]) for q in items)
    total_var = st.variance([sum(r[q] for q in items) for r in rows])
    return k / (k - 1) * (1 - item_var / total_var)


def frequencies(rows, field):
    c = Counter(r[field] for r in rows)
    return [{'category': k, 'n': v, 'pct': 100 * v / len(rows)} for k, v in c.most_common()]


def crosstab(rows, a, b):
    out: dict = {}
    for r in rows:
        out.setdefault(r[a], Counter())[r[b]] += 1
    return {k: dict(v) for k, v in out.items()}


def main(path: Path, out: Path):
    out.mkdir(parents=True, exist_ok=True)
    rows, statements, sheet = load(path)
    s = {'n': len(rows), 'criterion_mean': CRITERION, 'statements': statements,
         'profile': {f: frequencies(rows, f) for f in PROFILE},
         'items': {q: item_stats(rows, q) for q in ITEMS}}

    # Cross-check the workbook's own summary sheet against the recomputed values.
    mismatches = []
    for q in ITEMS:
        _, _, sa, a, d, sd, pct, mean, decision = sheet[q]
        x = s['items'][q]
        if (sa, a, d, sd) != (x['SA'], x['A'], x['D'], x['SD']) or abs(mean - x['mean']) > 0.006 \
                or abs(pct - x['agree_pct']) > 0.5 or decision != x['decision']:
            mismatches.append(q)
    s['summary_sheet_mismatches'] = mismatches

    s['alpha'] = {name: {'items': items, 'alpha': cronbach_alpha(rows, items)} for name, items in CONSTRUCTS.items()}
    s['construct_means'] = {name: st.fmean(st.fmean(r[q] for q in items) for r in rows)
                            for name, items in CONSTRUCTS.items()}

    # Sensitivity: small and medium enterprises only (the SMEDAN SME bands of section 1.8).
    sme = [r for r in rows if r['Business_Size'] in ('Small', 'Medium')]
    s['sme_only'] = {'n': len(sme), 'items': {q: item_stats(sme, q) for q in ITEMS}}
    s['decision_changes_sme_only'] = [q for q in ITEMS if s['items'][q]['decision'] != s['sme_only']['items'][q]['decision']]

    # Selected cross-tabulations, reported descriptively (purposive sample; no inferential tests).
    s['crosstabs'] = {
        'method_by_frequency': crosstab(rows, 'Current_Backup_Method', 'Backup_Frequency'),
        'internet_by_Q17': {k: {'n': sum(v.values()), 'agree': v.get(3, 0) + v.get(4, 0)}
                            for k, v in ((k, Counter(r['Q17'] for r in rows if r['Internet_Reliability'] == k))
                                         for k in {r['Internet_Reliability'] for r in rows})},
        'loss_by_Q6': {k: {'n': sum(v.values()), 'agree': v.get(3, 0) + v.get(4, 0)}
                       for k, v in ((k, Counter(r['Q6'] for r in rows if r['Experienced_Data_Loss_or_Disruption'] == k))
                                    for k in {r['Experienced_Data_Loss_or_Disruption'] for r in rows})},
        'cloud_use_by_Q19': {k: {'n': sum(v.values()), 'agree': v.get(3, 0) + v.get(4, 0)}
                             for k, v in ((k, Counter(r['Q19'] for r in rows if r['Cloud_Service_Use'] == k))
                                          for k in {r['Cloud_Service_Use'] for r in rows})},
    }
    # Data screening (section 3.7): agreement between profile answers and the Likert items that ask
    # about the same behaviour, and the average correlation between items.
    agree = lambda rs, q: sum(1 for r in rs if r[q] >= 3)
    never_irregular = [r for r in rows if r['Backup_Frequency'] in ('Never', 'Irregularly')]
    daily = [r for r in rows if r['Backup_Frequency'] == 'Daily']
    never = [r for r in rows if r['Backup_Frequency'] == 'Never']
    reliable = [r for r in rows if r['Internet_Reliability'] == 'Reliable']
    unreliable = [r for r in rows if r['Internet_Reliability'] in ('Sometimes unreliable', 'Frequently unreliable')]
    pairs = [(a_, b_) for i, a_ in enumerate(ITEMS) for b_ in ITEMS[i + 1:]]
    corr = [st.correlation([r[a_] for r in rows], [r[b_] for r in rows]) for a_, b_ in pairs]
    s['screening'] = {
        'missing_values': sum(1 for r in rows for q in ITEMS if r[q] is None),
        'distinct_patterns': len({tuple(r[q] for q in ITEMS) for r in rows}),
        'straightliners': sum(1 for r in rows if len({r[q] for q in ITEMS}) == 1),
        'mean_inter_item_r': st.fmean(corr), 'min_inter_item_r': min(corr), 'max_inter_item_r': max(corr),
        'Q2_regular_among_never_or_irregular': [agree(never_irregular, 'Q2'), len(never_irregular)],
        'Q2_regular_among_daily': [agree(daily, 'Q2'), len(daily)],
        'Q3_separate_among_never': [agree(never, 'Q3'), len(never)],
        'Q17_internet_hinders_among_reliable': [agree(reliable, 'Q17'), len(reliable)],
        'Q17_internet_hinders_among_unreliable': [agree(unreliable, 'Q17'), len(unreliable)],
    }
    s['no_offsite_or_irregular'] = sum(1 for r in rows if r['Backup_Frequency'] in ('Irregularly', 'Never'))
    (out / 'summary.json').write_text(json.dumps(s, indent=2, ensure_ascii=False))

    # Figure: agreement by item, ordered as in the questionnaire
    plt.rcParams.update({'font.family': 'DejaVu Serif', 'font.size': 9, 'axes.spines.top': False,
                         'axes.spines.right': False})
    fig, ax = plt.subplots(figsize=(6.4, 5.2), dpi=200)
    qs = ITEMS[::-1]
    vals = [s['items'][q]['agree_pct'] for q in qs]
    colours = ['#2a5a8a' if s['items'][q]['decision'] == 'Agreed' else '#c26a2a' for q in qs]
    ax.barh(qs, vals, color=colours)
    for y, v in enumerate(vals):
        ax.text(v + 1, y, f'{v:.0f}%', va='center', fontsize=7.5)
    ax.axvline(50, color='#888', lw=0.8, ls='--')
    ax.set_xlim(0, 108)
    ax.set_xlabel('Respondents agreeing or strongly agreeing (%)')
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color='#2a5a8a', label='Agreed (mean ≥ 2.50)'),
                       Patch(color='#c26a2a', label='Disagreed (mean < 2.50)')],
              frameon=False, fontsize=8, loc='upper right')
    fig.tight_layout()
    fig.savefig(out / 'fig_survey_agreement.png')
    plt.close(fig)
    print(json.dumps({'n': s['n'], 'mismatches': mismatches, 'alpha': {k: round(v['alpha'], 3) for k, v in s['alpha'].items()},
                      'sme_only_n': len(sme), 'decision_changes_sme_only': s['decision_changes_sme_only']}, indent=1))


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]))
