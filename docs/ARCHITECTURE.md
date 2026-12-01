# Architecture and data flow

## Components

```mermaid
flowchart TD
    U[SME operator / local browser] -->|http://127.0.0.1:8000| F[FastAPI :8000]
    F -->|serves built files| R[React dashboard]
    R -->|same-origin /api| F
    F --> C[Configuration and SQLite job log]
    F --> S[APScheduler]
    S --> J[Serialized job executor]
    F --> J
    J -->|subprocess, no shell| E[Restic CLI]
    E -->|reads| D[Selected local source folder]
    E -->|encrypted snapshots| L[(Local repository for testing)]
    E -.->|S3 API or rclone| O[(Free off-site storage: Backblaze B2 / Google Drive)]
    E -->|restore| T[Isolated runtime/restored directory]
```

**Local-first:** UI and API run on one trusted workstation, and the API listens only on the loopback interface. Never deploy this version as an internet-facing service.

**One origin:** FastAPI serves the built dashboard (`frontend/dist`) and the API from the same address. That means one process to start, no separate web server, and no cross-origin requests in normal use. During dashboard development, the Vite server on port 5173 sends `/api` requests to the backend.

**Public demonstration:** GitHub Pages hosts a separate demo build (`npm run build:demo`) that contains bundled sample data and makes no API calls. It shows the interface only. The sample data is compiled out of the normal build.

**Backup:** operator chooses a folder > Restic reads local files > encrypted, deduplicated snapshots are stored in the configured repository > operation results and duration are saved in SQLite.

**Recovery:** operator selects a listed snapshot > FastAPI validates the snapshot ID > free disk space is checked > Restic writes into a unique empty folder with `--verify` > every restored file is compared with the SHA-256 manifest recorded at backup time > the job is marked completed only if all reference files match > operator still inspects the recovered files.

**Passwords:** A Restic password file is generated during setup, excluded from Git, and never sent to the browser. Cloud credentials (Backblaze B2 application key, or the rclone token file for Google Drive), when used, are environment variables. They should eventually be stored in OS-native credential management.

**Scheduling:** APScheduler runs with the backend process. Keep exactly one Uvicorn process; multiple processes could create overlapping schedules. A long-term version should use a Windows Service or Task Scheduler with durable job queue semantics.

## Database (current)

`jobs(id, kind, status, started_at, ended_at, duration_seconds, message, details)` stores measurable execution events; `details` is JSON (backup: snapshot ID and change statistics; restore: snapshot, target and verification result). `snapshot_manifests(snapshot_id, job_id, source_path, created_at, file_count, total_bytes, manifest)` holds the SHA-256 reference for each snapshot. Jobs are initiated on demand or by interval schedule.

`runtime/configuration.json` contains source folder and schedule settings. `runtime/restored/` contains outputs of recovery tests. These directories are excluded from source control.

## Planned architectural improvements

Introduce constrained file-system scope, an authenticated operator account, Windows service packaging, event-based progress, retention policies, immutable/offline recovery copies, notification delivery, integrity manifest comparison, a documented threat model, and a restore drill that simulates workstation replacement.
