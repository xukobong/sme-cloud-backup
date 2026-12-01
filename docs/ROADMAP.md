# Implementation plan and MSc evaluation roadmap

## Milestone 1 — working local backup (included)

- Working dashboard and local FastAPI API
- SQLite job logs
- Encrypted Restic backup and snapshot retrieval
- Isolated restoration mechanism
- Repository structure and sample-data verification
- Local scheduling while API process is active

**Acceptance test:** backup a folder containing a controlled dataset, delete an independent working copy (not original), restore a snapshot to the isolated recovery directory and verify expected contents.

## Milestone 2 — offsite cloud connectivity

- **Done:** a private Backblaze B2 bucket (`recoverly`, EU Central) with a bucket-restricted application key, free with no payment details. Google Drive through rclone remains the fallback.
- **Done:** a separate Restic repository initialized on the B2 S3-compatible endpoint.
- **Done (1 December 2026):** backup and restore tested under normal connectivity. The restore matched the SHA-256 reference.
- Simulate network interruption and capture accurate failures
- Add bounded retries with exponential backoff and operation progress

**Acceptance test:** restore a test file to the local machine from the remote cloud repository, including after removing the local working copy.

## Milestone 3 — functionality and security improvements

- Safely persist scheduling using Windows Task Scheduler or a service
- Add meaningful alerts, retention policies with confirmation and periodic restore drills
- Add operation-level authentication before any multi-user deployment
- Store secrets using Windows DPAPI / OS credentials rather than plain text file
- Add full integrity checks, auditable access controls, and key-management plan

## Milestone 4 — research evaluation

Test with synthetic datasets of several sizes and file types. Collect at least three repeated observations per scenario, ideally more when variability is substantial.

- **Backup success rate** = successful completed backup jobs / attempted jobs × 100.
- **Restore success rate** = validated recovery attempts / restore attempts × 100.
- **Backup time** = end timestamp − start timestamp.
- **Observed restore time** = end time of verified service/data restoration − start time of restoration, with boundary defined before testing.
- **Achieved RPO** = simulated incident time − timestamp of latest verified recoverable data.
- **Storage efficiency** = raw source data bytes / repository bytes (report exclusions and metadata overhead).
- **Integrity** = restored file hash compared with original reference hash (SHA-256).
- **Cloud cost** = recorded consumption × provider pricing, with free-tier considerations.

Compare manual full-copy baseline with encrypted incremental Restic backups only if experimental conditions are comparable. Report dataset size, distribution, file churn, bandwidth, OS, machine, storage backend, measurement method and confidence intervals or observed range.

## Requirements collection

Before generalizing to Abuja SMEs, seek ethical clearance where required, recruit eligible SMEs, document sampling decisions, and obtain informed consent. Use non-sensitive or synthetic data in the technical prototype. Do not invent questionnaire responses, performance logs or participant quotes.
