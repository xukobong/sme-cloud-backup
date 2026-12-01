# Security and test checklist

## Before using the prototype

- [ ] Keep API bound to `127.0.0.1`; do not port-forward or expose the service.
- [ ] Install Restic from a trusted publisher and confirm `restic version`.
- [ ] Keep `runtime/restic-password.txt` confidential and make an offline protected copy.
- [ ] Keep `.env`, `runtime/`, and credentials out of Git and screenshots.
- [ ] Use only project test data initially.
- [ ] Do not assume that successful backup means successful restoration.
- [ ] Restore into a separate directory and validate the recovered files.
- [ ] Do not interpret a 5% sampled data check as full repository verification.
- [ ] Document when source and repository are on the same device; this is not off-site recovery.
- [ ] Do not store sensitive personal data without authorization, processing safeguards and a legal review.

## Manual end-to-end test procedure

1. Create `sample-data/test.txt` with version A.
2. Save `sample-data` as source and initialize the local repository.
3. Start backup; confirm completed status.
4. Change `test.txt` to version B and start a second backup.
5. Confirm two distinct snapshots in Recovery points.
6. Restore the older snapshot and compare the recovered `test.txt` against version A.
7. Restore the newer snapshot and compare against version B.
8. Check that source files are not overwritten and that each restore path is separate.
9. Run the verify operation and note that data-check is a sample.
10. Record errors, timing and file sizes accurately, and preserve screenshots for dissertation appendices.

## Known risks in version 0.1

- No application authentication; safe only as a locally trusted prototype.
- The data source path can be any existing directory accessible to the backend user. Add source-directory allowlisting before deployment.
- The app config and job log are not encrypted; they can contain path metadata.
- Restic stores snapshots securely, but without a separate protected credential / storage policy, an attacker with full backup-account access may still delete backups.
- Scheduler works only when backend remains running and does not currently backfill missed runs. Runs skipped because another job was active are logged as `skipped`.
- Reference hashes are taken just before each backup; files edited during a backup can be reported as mismatches on restore. Hashing roughly doubles source read time for large datasets.
- Cloud credentials in `.env` (and the rclone token in `rclone.conf`) are an educational convenience, not hardened key management.
- No complete recovery drill has been executed in this bundled release.
