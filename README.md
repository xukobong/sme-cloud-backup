# Recoverly — SME Cloud Backup & Disaster Recovery System

**MSc project:** Cloud-Based Backup and Disaster Recovery System for Small and Medium-Sized Enterprises in Abuja, Nigeria.

Recoverly is a **local-first academic prototype** that wraps the open-source Restic backup engine in a FastAPI service and React dashboard. The project is configured to test encrypted backups locally before connecting a free off-site cloud repository (Backblaze B2, or Google Drive through rclone). The whole stack is free and open source; no paid service or payment details are needed.

## Current functionality (v0.1)

- Register a backup source directory and select a backup frequency.
- Initialize a Restic repository, create encrypted incremental backup snapshots and list recovery points.
- Restore a chosen snapshot into an **isolated, new directory** under `runtime/restored/<job-id>`, after checking free disk space.
- Record a SHA-256 reference manifest of the source at every backup, and automatically compare restored files against it (`restic restore --verify` plus per-file hash comparison). A restore is reported as successful only when every reference file matches.
- Report evaluation measures from the paper (section 3.20): backup and verified-restore success rates, recovery point age (RPO), last restore duration and repository storage use (`/api/metrics`).
- Export every job attempt, including failures, as CSV for the experiment record (`/api/jobs/export.csv`).
- Check repository metadata and sample stored data (`restic check --read-data-subset=5%`).
- Schedule backup jobs while the local API process runs; jobs are serialized to prevent overlaps.
- View actual job status, duration, timestamps, errors, backup change statistics and restore verification results recorded in SQLite. Jobs left running by a stopped backend are marked as interrupted on the next start, and skipped scheduled runs are logged.
- Switch between local testing and free off-site storage (Backblaze B2 through its S3-compatible API, or Google Drive through rclone) via environment variables.

### Safety and maturity

This is **not production-ready**. The local API has no login and must remain bound to `127.0.0.1`. It is **not** suitable for multi-user network deployment or sensitive business records. Do not expose port 8000 to the internet. There is currently no Windows-service installer, backup notifications, retention enforcement, key rotation, automated restart, full-data verification or complete disaster recovery simulation. Repository passwords and S3 keys must not be committed to Git.

A backup returning success is **not** proof that recovery will work. Perform an independent restoration, inspect recovered contents and compare test file checksums. The Restic repository password is essential: **losing it can make backups unrecoverable**.

## Windows setup

### Prerequisites

1. Windows 10/11 and **Python 3.11+**.
2. **Node.js LTS** with npm.
3. **Restic** in your PATH. You can install it using `winget install --id restic.restic -e`, or download it from https://restic.net/.

### Extract into the requested folder

The intended path is:

`C:\sme-cloud-backup`

Extract the ZIP archive into that path, so that `backend`, `frontend`, `scripts` and `README.md` are directly inside `sme-cloud-backup`. Alternatively, extract anywhere and run `scripts\create-project-folder.ps1` from the extracted folder.

### Installation

Open PowerShell in the project folder:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup.ps1
```

This creates a Python virtual environment, installs backend and frontend dependencies, and generates `runtime/restic-password.txt` if absent. Store an offline copy of the generated password in a secure location. Do not share it publicly.

### Start the application

Open two PowerShell terminals in the project root. If the terminal is not already there, run this in each window:

```powershell
cd "C:\...\sme-cloud-backup"
```

**Terminal 1 - Backend**

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\scripts\start-backend.ps1"
```

**Terminal 2 - Frontend**

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\scripts\start-frontend.ps1"
```

The frontend terminal should show a Vite address, usually `http://localhost:5173/`. Open it in your browser. The local API documentation is at **http://127.0.0.1:8000/docs**.

### Troubleshooting PowerShell script execution

If PowerShell reports that a `.ps1` script cannot run because script execution is disabled or the script is unsigned, this is a PowerShell execution-policy restriction. It does not by itself indicate a Recoverly application error. Use a temporary bypass for the process that starts the script:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ".\scripts\start-frontend.ps1"
```

For the complete application, run the backend and frontend commands above in separate terminals. Both commands assume the terminal is in the project root.

Alternatively, allow scripts only in the current PowerShell terminal session, then start the scripts normally:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
.\scripts\start-backend.ps1
```

In the second terminal, run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass -Force
.\scripts\start-frontend.ps1
```

The process-scoped policy ends when that PowerShell session closes; it does not permanently change the computer's execution policy. If a managed computer's Group Policy blocks either temporary method, follow the organization's approved process instead of changing machine-wide policy.

If the terminal instead reports `npm is not recognized`, install Node.js LTS and reopen PowerShell. For `Missing script` or `Module not found` errors, confirm you are starting the frontend from the project root and rerun `npm install` in the `frontend` directory. When sharing an error for help, include the full terminal output.

### First backup test

1. Use the included `sample-data` folder as your source (paste its **absolute Windows path** into the dashboard).
2. Click **Save settings**.
3. Click **Initialize repository**; check Activity log for completion.
4. Click **Start backup**; check the execution log for completion.
5. Open **Recovery points** to view the created snapshot.
6. Click **Restore**; find the new restored folder within `runtime/restored/<job-id>/`.
7. Check the restore job in **Activity log**: it should show `Integrity PASSED`. Still inspect the restored files yourself and compare file contents/hashes for the dissertation record. Do not overwrite or delete source data for the first test.

The first local Restic repository will be stored at `runtime/repository`. This is a **functional laboratory test only**; backups on the same hard drive are not protection against device failure.

### Free off-site cloud storage (after successful local restore)

Cloudflare R2 was the original provisional choice, but it requires a payment method on file even for free use, so this project uses free services that need no payment details:

- **Backblaze B2** (recommended): 10 GB free, S3-compatible.
- **Google Drive through rclone** (fallback): 15 GB shared free storage.

Follow **[docs/CLOUD_STORAGE_SETUP.md](docs/CLOUD_STORAGE_SETUP.md)** for step-by-step account, bucket and key creation. For Backblaze B2, `.env` ends up like this:

```dotenv
RESTIC_REPOSITORY=s3:https://s3.<REGION>.backblazeb2.com/<BUCKET_NAME>
AWS_ACCESS_KEY_ID=<keyID>
AWS_SECRET_ACCESS_KEY=<applicationKey>
AWS_DEFAULT_REGION=<REGION>
```

After editing `.env`, restart the backend.

- The cloud repository is **different from** the local one and must be initialized separately.
- Do **not** delete or replace the saved Restic password file.
- Verify a successful cloud backup and restore before relying on it.
- Protect the cloud keys, expect occasional network failures and free-tier daily limits, and confirm data-location and privacy obligations for your use case.
Do not store real SME personal or financial data in a cloud prototype without authorization and appropriate safeguards.

## Test the API

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run-tests.ps1
```

The contract and integrity tests do not require Restic. `tests/test_end_to_end.py` runs real backup, restore and verification trials (scenarios T1–T5, T8 and a tampered-restore check) in a temporary directory when Restic is on `PATH`, and is skipped otherwise.

## Structure

```text
sme-cloud-backup/
├── backend/
│   ├── app/
│   │   ├── main.py       # FastAPI routes and scheduling
│   │   ├── jobs.py       # Serialized background operations
│   │   ├── restic.py     # Protected Restic subprocess wrapper
│   │   ├── integrity.py  # SHA-256 manifests and restore comparison
│   │   ├── settings.py   # Environment and runtime locations
│   │   ├── models.py     # Request/response validation
│   │   └── store.py      # SQLite job logs and local config
│   └── tests/
├── frontend/
│   ├── src/main.tsx     # React dashboard
│   └── src/styles.css   # Styling and responsive layout
├── scripts/             # Windows setup, start, test scripts
├── docs/                # System architecture, research and roadmap
├── sample-data/         # Harmless test file
├── .env.example
└── README.md
```

## Research contribution and boundaries

The MSc contribution is not the invention of a new encryption or deduplication algorithm. It is an integrated backup and recovery management artefact, contextualized by Abuja SME requirements and evaluated in controlled tests for success rates, RTO, achieved recovery points, integrity, resource demands and affordability. No survey findings, performance results or claims about Abuja SMEs are prefilled into the prototype.

## Technical documentation

- [Architecture and data flow](docs/ARCHITECTURE.md)
- [Implementation phases and research evaluation](docs/ROADMAP.md)
- [Security and testing checklist](docs/SECURITY_TESTING.md)
<<<<<<< HEAD
- [Local and cloud backup/restore testing](docs/LOCAL_AND_CLOUD_TESTING.md)
- [Free cloud storage setup: Backblaze B2 or Google Drive, getting the values for `.env`](docs/CLOUD_STORAGE_SETUP.md)
=======
- [Local testing and Cloudflare R2 setup, integration, and recovery flow](docs/LOCAL_AND_CLOUD_TESTING.md)
>>>>>>> ec084d72b1745c3b0aad12e4273c5908b586b98a

## Official documentation

- Restic: https://restic.readthedocs.io/
- Backblaze B2: https://www.backblaze.com/docs/cloud-storage
- rclone Google Drive: https://rclone.org/drive/
- FastAPI: https://fastapi.tiangolo.com/
