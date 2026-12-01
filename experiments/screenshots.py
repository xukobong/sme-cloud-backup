"""Produce dashboard screenshots for chapter 4 from a real session (not mocked data).

The session: initialise, back up dataset D2, apply the T2 changes, back up again, restore and
verify the earlier snapshot, run the sampled repository check, then attempt a backup while the
source folder is unavailable (e.g. an unplugged external drive), which must fail visibly.

  python experiments/screenshots.py <output-dir>     (requires `npm run build` in frontend/)
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

import datasets as ds
from harness import App


def main(out: Path):
    out.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix='recoverly-shots-'))
    ds.generate(ds.SPECS['D2'], work / 'datasets')
    src = work / 'Records'
    shutil.copytree(work / 'datasets' / 'D2', src)
    app = App(work / 'app')
    try:
        app.configure(src, schedule_minutes=1440, scheduled=True)
        app.run('POST', '/repository/init')
        first = app.run('POST', '/backup')
        ds.apply_changes(src, seed=1, dataset='D2')
        app.run('POST', '/backup')
        app.run('POST', '/restore', json={'snapshot_id': first['details']['snapshot_id']})
        app.run('POST', '/verify')
        src.rename(work / 'Records-unplugged')          # source becomes unavailable
        app.run('POST', '/backup')
        (work / 'Records-unplugged').rename(src)
        base = f'http://127.0.0.1:{app.port}/'
        with sync_playwright() as p:
            # Use a pre-installed Chromium when one is provided (e.g. CHROMIUM_PATH=/opt/.../chrome).
            path = os.environ.get('CHROMIUM_PATH')
            browser = p.chromium.launch(executable_path=path) if path else p.chromium.launch()
            page = browser.new_page(viewport={'width': 1300, 'height': 900}, device_scale_factor=2)
            page.goto(base)
            page.wait_for_timeout(2500)
            page.set_viewport_size({'width': 1300, 'height': 1000})
            page.screenshot(path=str(out / 'screen_overview.png'))
            page.click('text=Recovery points')
            page.wait_for_timeout(1500)
            page.screenshot(path=str(out / 'screen_recovery_points.png'))
            page.set_viewport_size({'width': 1300, 'height': 1420})
            page.click('text=Activity log')
            page.wait_for_timeout(1500)
            page.screenshot(path=str(out / 'screen_activity_log.png'))
            page.locator('section.panel', has_text='Execution history').screenshot(
                path=str(out / 'screen_activity_history.png'))
            browser.close()
    finally:
        app.stop()
        shutil.rmtree(work, ignore_errors=True)


if __name__ == '__main__':
    main(Path(sys.argv[1]))
