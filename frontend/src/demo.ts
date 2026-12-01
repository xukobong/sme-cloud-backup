/**
 * Read-only sample data for the public GitHub Pages demonstration.
 *
 * Bundled only when building with `npm run build:demo`. The figures follow the shape of the
 * project's 1 December 2026 Backblaze B2 test run, but they are illustrative and must NOT be cited
 * as experiment results. Real results come from the locally running app's Export CSV.
 */
const now = Date.now();
const at = (minutesAgo: number) => new Date(now - minutesAgo * 60_000).toISOString();
const SOURCE = 'C:\\SME\\BusinessRecords';
const SNAPSHOT = '15ad12a2c0b94e7f8d1a3b5c6e7f9012a3b4c5d6e7f8091a2b3c4d5e6f708192';
const RESTORE_TARGET = 'C:\\SME\\Recoverly\\runtime\\restored\\e0b9d86ccf444c8bb386b2f21af23281';

const jobs = [
  {id: 'demo-6', kind: 'verify', status: 'completed', started_at: at(118), ended_at: at(118), duration_seconds: 11.32,
   message: 'Repository structure and a 5% data sample verified (not a full-data check).', details: null},
  {id: 'demo-5', kind: 'restore', status: 'completed', started_at: at(119), ended_at: at(119), duration_seconds: 29.325,
   message: `Restore verified: 1/1 files match the SHA-256 reference, 0 mismatched, 0 missing. Recovered files are in ${RESTORE_TARGET}.`,
   details: {snapshot_id: SNAPSHOT, verification: {expected_files: 1, matched: 1, mismatched: 0, missing: 0, unexpected: 0, passed: true}}},
  {id: 'demo-4', kind: 'backup', status: 'completed', started_at: at(120), ended_at: at(120), duration_seconds: 8.429,
   message: 'Backup completed: snapshot 15ad12a2, 1 new / 0 changed files, 6655 bytes added. Perform a restore test to establish recoverability.',
   details: {snapshot_id: SNAPSHOT, source_path: SOURCE}},
  {id: 'demo-3', kind: 'init', status: 'completed', started_at: at(121), ended_at: at(121), duration_seconds: 15.476,
   message: 'Repository initialized successfully.', details: null},
];

const fixtures: Record<string, unknown> = {
  '/health': {status: 'ok', restic_installed: true, password_configured: true, storage_mode: 'cloud',
              storage_provider: 'Backblaze B2', data_directory: 'C:\\SME\\Recoverly\\runtime'},
  '/config': {source_path: SOURCE, schedule_minutes: 1440, scheduled_enabled: true},
  '/jobs': jobs,
  '/snapshots': [{id: SNAPSHOT, short_id: SNAPSHOT.slice(0, 8), time: at(120), paths: [SOURCE], has_reference_manifest: true}],
  '/metrics': {backup_attempts: 1, backup_success_rate: 100, restore_attempts: 1, restore_verified: 1, restore_success_rate: 100,
               recovery_point_age_seconds: 120 * 60, verified_recovery_point_age_seconds: 120 * 60,
               last_restore_duration_seconds: 29.325,
               repository: {total_size: 4305, total_uncompressed_size: 6943, snapshots_count: 1}},
};

export function demoCall(url: string, options?: RequestInit): unknown {
  if ((options?.method ?? 'GET') !== 'GET') {
    throw new Error('This is a read-only demonstration with sample data. Run Recoverly locally to back up and restore real files.');
  }
  const path = url.split('?')[0];
  if (!(path in fixtures)) throw new Error(`No demonstration data for ${path}`);
  return structuredClone(fixtures[path]);
}
