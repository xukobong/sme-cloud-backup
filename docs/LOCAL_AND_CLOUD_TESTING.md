# Local testing and Cloudflare R2 guide

This guide walks through a complete local backup and restore test, then configures the app to use a Cloudflare R2 bucket through its S3-compatible API. The app is a local-first academic prototype: keep the API on `127.0.0.1`, use disposable test data, and do not expose it to the internet.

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

## Part 2: Create and configure Cloudflare R2

This app uses Restic's S3-compatible backend. R2 supplies an S3 API endpoint and credentials; Restic encrypts repository data before sending it. R2 is a separate repository from the local test repository. Existing local snapshots are not copied or made visible by changing the endpoint; the source must be backed up again after switching.

### 1. Create a private R2 bucket

1. Sign in to the Cloudflare dashboard and open **Storage & databases > R2 > Overview**.
2. Create a bucket with a unique name. Record the exact bucket name and location. Leave public access disabled; this app connects using the S3 API and does not need a public bucket or `r2.dev` URL.
3. If you created a jurisdiction-specific bucket, record its jurisdiction because it requires a matching endpoint hostname.

### 2. Create bucket-scoped S3 credentials

1. In R2 **Overview**, open **Manage** in the API Tokens section.
2. Create an R2 API token (account or user token) with **Object Read & Write** permission, scoped to this bucket only.
3. Copy the Access Key ID and Secret Access Key when displayed, and store them securely. Cloudflare does not show the secret again later.
4. Record the S3 API endpoint. For a standard bucket it is `https://<ACCOUNT_ID>.r2.cloudflarestorage.com`. Use the jurisdiction-specific endpoint for a jurisdictional bucket, as documented by Cloudflare.

These are R2 S3 credentials, not a general Cloudflare API token. Do not paste them into the React frontend, commit them, or include them in screenshots or support logs.

### 3. Set the backend environment

Stop the backend with `Ctrl+C` in its terminal. In the project root, edit the local `.env` file (not `.env.example`) and set:

```dotenv
RESTIC_REPOSITORY=s3:https://<ACCOUNT_ID>.r2.cloudflarestorage.com/<BUCKET_NAME>
AWS_ACCESS_KEY_ID=<R2_ACCESS_KEY_ID>
AWS_SECRET_ACCESS_KEY=<R2_SECRET_ACCESS_KEY>
AWS_DEFAULT_REGION=auto
```

Replace the placeholders with your account ID, exact bucket name, and the R2 credentials. For a jurisdictional bucket, replace the hostname with its required jurisdiction-specific endpoint. R2's S3 region is `auto`.

Leave `RESTIC_PASSWORD_FILE` unset unless you deliberately need a different location. The app defaults to `runtime/restic-password.txt`; retaining that file keeps the same Restic password available for local and R2 repositories. Do not regenerate or replace it. `.env` is loaded when the backend starts, so restart the backend after editing it.

### 4. Initialize a new R2 repository

1. Start the backend and frontend again using the README's two-terminal instructions.
2. Check `http://127.0.0.1:8000/api/health`. The dashboard/API should report `storage_mode: cloud` and a configured password file.
3. Treat this as a configuration check only: cloud mode is inferred from the `s3:` repository URL and does not prove the credentials or bucket are reachable.
4. In **Operations**, select **Initialize repository** once for the R2 repository. Wait for a successful job in **Activity log**.

If the initialization fails, do not repeatedly initialize or delete bucket objects. Check the endpoint, bucket spelling, R2 token scope, credentials, network access, and Restic error in the job log. Keep credentials out of any error report.

### 5. Back up to R2 and verify recovery

1. Confirm the source directory still points to the disposable `runtime/local-test-source` folder.
2. Select **Start backup** and wait for a completed job. This writes a new snapshot to R2; it does not transfer snapshots from `runtime/repository`.
3. Open **Recovery points** and confirm the R2 snapshot is listed.
4. Select **Verify repository** and wait for the sampled Restic check to complete.
5. Restore the R2 snapshot to a new app-managed folder under `runtime/restored`. Confirm `test.txt` content and SHA-256 match the source.
6. Change the file to `version C`, create another R2 backup, then restore both the previous and new snapshots and compare their contents/hashes.
7. In the Cloudflare dashboard, confirm that objects have appeared in the intended bucket. Restic object names are internal repository data; do not edit or remove them manually.

### R2 test pass criteria

- The Cloudflare bucket remains private and the token is scoped to that bucket.
- The app can initialize the R2 repository, write snapshots, list them, run the sampled check, and restore them.
- Restored files match the expected content and hashes; restores do not overwrite the source.
- The local repository remains intact until the R2 restore has been independently checked.

## Switch back to the local repository

Stop the backend. In `.env`, comment out or remove `RESTIC_REPOSITORY`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, and `AWS_DEFAULT_REGION`, then restart the backend. With no repository override, the app uses `runtime/repository`. R2 data remains in the R2 bucket; switching modes does not copy or delete either repository.

## Troubleshooting

| Symptom | Checks |
| --- | --- |
| `AccessDenied` or signature/authentication error | Confirm both R2 credentials, that they were copied without extra spaces, token expiration/revocation, and Object Read & Write scope for the correct bucket. |
| `NoSuchBucket` or bucket not found | Confirm the exact bucket name and account endpoint; a jurisdiction-specific bucket must use its jurisdiction endpoint. |
| Health reports cloud, but operations fail | Health reports the configured `s3:` mode; it does not test R2 connectivity. Review the Restic job error and validate credentials, endpoint, bucket, network and Restic password. |
| R2 shows no snapshots after switching from local | Local and R2 are separate repositories. Initialize R2 and run a fresh backup from the source. |
| `wrong password` or repository password error | Confirm `runtime/restic-password.txt` still contains the original password. R2 API credentials and the Restic repository password are different secrets. |
| Snapshot is listed but restored contents do not match | Restore the intended snapshot, find the file under that job's new restore directory, and compare file content/hash with the saved expected values. |

## References

- [Cloudflare R2 S3 getting started](https://developers.cloudflare.com/r2/get-started/s3/)
- [Cloudflare R2 authentication and token permissions](https://developers.cloudflare.com/r2/api/tokens/)
- [Cloudflare R2 S3 API compatibility and region](https://developers.cloudflare.com/r2/api/s3/api/)
- [Restic: preparing a repository and S3-compatible storage](https://restic.readthedocs.io/en/stable/030_preparing_a_new_repo.html)
