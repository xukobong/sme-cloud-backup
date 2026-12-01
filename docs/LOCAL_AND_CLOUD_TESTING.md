# Local and cloud backup testing guide

This guide walks through a complete local backup and restore test. It then repeats the trials against a free off-site cloud repository: Backblaze B2, or Google Drive through rclone.

The app is a local-first academic prototype:

- keep the API on `127.0.0.1`;
- use disposable test data;
- do not expose the app to the internet.
## Before you begin

- Complete the [Windows setup and local run instructions](../README.md#windows-setup).
- Install Python 3.11+, Node.js LTS/npm, and Restic. Confirm Restic is on `PATH` with `restic version`.
- Run `scripts/setup.ps1` once. It creates `.env`, the `frontend` dependencies, the Python virtual environment, and `runtime/restic-password.txt`.
- Keep `.env` and `runtime/restic-password.txt` private and out of source control. The Restic password is required to read either repository; losing it makes that repository's data unrecoverable.
- Use a test folder rather than real business records.

Start the backend and frontend in separate PowerShell terminals from the project root. If PowerShell blocks the scripts, follow the temporary execution-policy steps in the README. Keep both terminals open during each test.

## Part 1: Test local backup and recovery

### 1. Prepare disposable test data

From PowerShell in the project root, create a dedicated folder under `runtime` and a small file:

```powershell
$Source = Join-Path (Get-Location) 'runtime\local-test-source'
New-Item -ItemType Directory -Force -Path $Source | Out-Null
Set-Content -Path (Join-Path $Source 'test.txt') -Value 'version A' -NoNewline
Get-FileHash (Join-Path $Source 'test.txt') -Algorithm SHA256
```

Keep the displayed hash and file content as the expected result for the first restore.

### 2. Confirm local mode and configure the source

In the dashboard, open **Backup overview** and set **Source directory** to the absolute path printed by:

```powershell
(Resolve-Path $Source).Path
```

Save the settings. Leave automatic scheduling disabled during the manual test. By default, the local repository is `runtime/repository`; `.env` can override this with `RESTIC_REPOSITORY`.

The API's health route is available at `http://127.0.0.1:8000/api/health`. In local mode it reports `storage_mode: local`. This checks app configuration and Restic availability; it does not prove a backup can be restored.

### 3. Initialize and create snapshot A

1. In **Operations**, select **Initialize repository**. Wait for the job to finish and check **Activity log** for a completed result.
2. Select **Start backup** and wait for it to complete.
3. Open **Recovery points** and confirm that at least one snapshot is listed.

Repository initialization is a one-time operation for this repository. Do not initialize it again after snapshots have been created.

### 4. Change the file and create snapshot B

Change the test file, then start a second backup:

```powershell
Set-Content -Path (Join-Path $Source 'test.txt') -Value 'version B' -NoNewline
Get-FileHash (Join-Path $Source 'test.txt') -Algorithm SHA256
```

Keep this second hash too. The **Recovery points** view should now show two snapshots with different timestamps.

### 5. Restore and compare both versions

1. Restore the older snapshot from **Recovery points**. The app writes into a new app-managed location under `runtime/restored`; it does not overwrite the source folder.
2. Find `test.txt` in the newly created restore directory. Confirm its content is `version A` and its SHA-256 hash matches the first hash.
3. Restore the newer snapshot to another new app-managed directory. Confirm the content is `version B` and its hash matches the second hash.
4. Confirm the source file still contains `version B`.

Do not compare hashes of the Restic repository objects themselves; compare the restored file with the original test-file hashes.

### 6. Run repository verification

Select **Verify repository** and wait for the job to complete. This app runs `restic check --read-data-subset=5%`: it checks repository metadata and samples 5% of stored data. It is not a full-data integrity scan and is not a substitute for restoring and inspecting files.

### Local test pass criteria

- The local API responds and reports local mode.
- Repository initialization, both backup jobs, and the verify job complete successfully.
- Two snapshots appear, and each restored file matches its expected content and SHA-256 hash.
- Restore outputs use separate paths, and the source file remains unchanged by restore.

The optional contract-test command is documented in the README. Those API tests do not replace this Restic end-to-end backup and restore procedure.


## Part 2: Test backup and recovery from the cloud

The cloud repository is separate from the local one. Snapshots are **not** copied when you switch; you back up the source again.

### 1. Connect the cloud repository

Follow [CLOUD_STORAGE_SETUP.md](CLOUD_STORAGE_SETUP.md):

- **Option A:** Backblaze B2. This is the project's working setup: bucket `recoverly` in `eu-central-003`.
- **Option B:** Google Drive through rclone, as a fallback.

Both are free and need no payment details. Finish with the guide's "Connect and run the first cloud backup" section:

1. Health reports `storage_mode: cloud` and the provider name.
2. **Initialize repository** completes once.

If initialization fails, do not keep re-initializing and do not delete objects in the bucket or folder. Read the error in **Activity log** and use the setup guide's troubleshooting table. Keep keys out of any error report or screenshot.

### 2. Back up and verify recovery from the cloud

1. Confirm the source directory still points to the disposable `runtime\local-test-source` folder.
2. Select **Start backup** and wait for a completed job. This writes a new snapshot to the cloud.
3. Open **Recovery points** and confirm the cloud snapshot is listed.
4. Select **Verify repository** and wait for the sampled Restic check to complete.
5. Restore the snapshot. The job should report **Integrity PASSED**. Also confirm `test.txt` content and its SHA-256 hash yourself.
6. Change the file to `version C` and create another backup. Restore both the previous and the new snapshot, and compare contents and hashes.
7. Simulate loss of the working copy (paper scenario T5):
   1. Rename the source folder, for example to `local-test-source.bak`.
   2. Restore the latest snapshot.
   3. Confirm every file is recovered from the cloud.
   4. Rename the folder back.
8. In the provider's web interface, confirm the encrypted Restic objects exist: Backblaze **Browse Files**, or the Drive folder. Never edit or remove them by hand.

### 3. Free-tier awareness

- Keep the total repository size, shown in the **Repository storage** tile, well under the free allowance: 10 GB on Backblaze B2, or your free Google Drive space.
- A job that fails with a cap, quota or rate-limit message is a free-tier constraint, not an application fault.
  - Record it in the experiment log.
  - Retry after the daily reset.
  - Report it in the evaluation (paper scenario T6 covers connectivity failures).

### Cloud test pass criteria

- The bucket is private (B2) or the remote uses the `drive.file` scope (Drive), and the credentials are limited to that bucket or remote.
- The app can initialize the cloud repository, write snapshots, list them, run the sampled check and restore them.
- Restored files match the expected content and hashes, and restores never overwrite the source.
- The local repository stays intact until the cloud restore has been independently checked.

## Switch back to the local repository

1. Stop the backend.
2. In `.env`, comment out the cloud lines: `RESTIC_REPOSITORY`, and any `AWS_...` lines.
3. Restart the backend. With no repository override, the app uses `runtime/repository`.

Cloud data stays where it is. Switching modes never copies or deletes data in either repository.

## Troubleshooting

| Symptom | Checks |
| --- | --- |
| Health reports cloud, but operations fail | Health only reads the configured address; it does not test connectivity. Read the Restic error in **Activity log** and use the troubleshooting table in [CLOUD_STORAGE_SETUP.md](CLOUD_STORAGE_SETUP.md#troubleshooting). |
| No snapshots after switching from local | Local and cloud are separate repositories. Initialize the cloud repository and run a fresh backup. |
| `wrong password` or repository password error | Confirm `runtime/restic-password.txt` still contains the original password. Cloud keys and the Restic password are different secrets. |
| Snapshot listed but restored contents do not match | The restore job reports **Integrity FAILED** with counts of mismatched or missing files. Confirm the intended snapshot was restored, and compare against the hashes saved for that version. |

## References

- [Restic: preparing a repository (S3-compatible and rclone)](https://restic.readthedocs.io/en/stable/030_preparing_a_new_repo.html)
- [Backblaze B2 pricing](https://www.backblaze.com/cloud-storage/pricing)
- [rclone Google Drive backend](https://rclone.org/drive/)