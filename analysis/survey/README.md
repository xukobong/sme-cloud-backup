# Requirements survey analysis (Chapter 4, section 4.2.2)

`analyze_survey.py` recomputes every statistic reported in the paper from the respondent-level questionnaire
workbook (sheet `Raw_Data`), cross-checks the workbook's own summary sheet, and writes **aggregate results only**:

- `results/summary.json`: frequencies, item statistics (counts, % agreement, mean, SD, median, decision),
  small-and-medium-only sensitivity results, Cronbach's alpha per construct, and data-screening checks.
- `results/fig_survey_agreement.png`: Figure 4.1 of the paper.

The respondent-level workbook is not stored in the repository (see `.gitignore`), in line with the
aggregate-reporting commitment in section 3.22 of the paper. To reproduce:

```bash
python analysis/survey/analyze_survey.py <questionnaire.xlsx> analysis/survey/results
```

Requires `openpyxl` and `matplotlib`. Decision rule: an item is "Agreed" when its mean is at least 2.50 on the
4-point scale (4 = strongly agree … 1 = strongly disagree).
