# Free off-site cloud storage setup

This guide connects Recoverly to off-site cloud storage **without paying for anything and without giving any payment details**. It shows where to get every value the backend needs in `.env`.

Complete the local backup-and-restore test in [LOCAL_AND_CLOUD_TESTING.md](LOCAL_AND_CLOUD_TESTING.md) (Part 1) first. Then any cloud problem is clearly a cloud problem.

Provider facts below were checked against the providers' own pages on 1 December 2026. Providers change their free plans and dashboards, so re-check the sign-up page before you start and record what you saw for the dissertation.

## Which provider, and why

The whole stack must be free to use: no subscription and no card on file. The application software already meets that rule:

- Python, FastAPI, React, Vite, SQLite and APScheduler are all open source.
- Restic, Node.js and rclone are open source.

Only the off-site storage needed choosing.

| Provider | Free allowance | Payment details at sign-up? | Decision |
| --- | --- | --- | --- |
| **Backblaze B2** | First 10 GB storage "always free" | Sign-up page: "No credit card required" | **Use this (Option A).** Works with Restic's S3 support, the same way the app was built for R2. |
| **Google Drive** via rclone | 15 GB, shared with Gmail and Photos | No | **Fallback (Option B).** Use it if B2 sign-up or limits become a problem. |
| Cloudflare R2 | 10 GB/month | **Yes.** R2 must be "purchased" with a card or PayPal on file before an API token can be created, even for free use. | Not used. It breaks the no-payment rule. |
| Oracle Cloud, AWS S3, Azure, Wasabi, Scaleway | Trial or Always-Free | Card required, or a time-limited trial | Not used |
| Tigris | 5 GB, no card | No | Not used. Its free operation limits are low for repeated backup experiments. |

**For the dissertation:** the paper's section 3.13 names Cloudflare R2 as the *provisional* repository. Update it to say:

> Backblaze B2 was selected because it is S3-compatible and offers a 10 GB free tier without payment details. Cloudflare R2 requires a payment method on file even within its free allowance, which was outside the project's zero-cost constraint.

Cite the providers' pricing pages with the date you checked them.

**Both options are honest "off-site" storage:**

- The data leaves the workstation.
- Restic encrypts it before upload, so neither Backblaze nor Google can read the backups.

---

## Option A: Backblaze B2 (in use)

You will end up with these four lines in `.env`. They show the project's working configuration: bucket `recoverly` in EU Central. If you create your own account, use your own bucket name and region.

```dotenv
RESTIC_REPOSITORY=s3:https://s3.eu-central-003.backblazeb2.com/recoverly
AWS_ACCESS_KEY_ID=<keyID>
AWS_SECRET_ACCESS_KEY=<applicationKey>
AWS_DEFAULT_REGION=eu-central-003
```

> **Verified on 1 December 2026.** This configuration completed a full cycle through the dashboard:
>
> | Step | Result | Time |
> | --- | --- | --- |
> | Initialize | Completed | 15.5 s |
> | Backup | Completed | 8.4 s |
> | Restore | 1/1 files matched the SHA-256 reference | 29.3 s |
> | Repository check (5% data sample) | Completed | 11.3 s |
>
> The free account showed these daily caps: 10 GB storage, 1 GB download bandwidth, and 2,500 Class B and 2,500 Class C transactions. All caps were set to $0.00, so B2 refuses requests over the free limit rather than billing.

### What each value is

| Value | What it is | Where you get it | Secret? |
| --- | --- | --- | --- |
| Region | The data-centre region of your account, such as `us-west-004` or `eu-central-003` | Part of the bucket's **Endpoint**: Step A3 | No |
| Bucket name | The storage container you create | You choose it: Step A3 | No |
| keyID | The "username" half of an application key | Step A4 | Private |
| applicationKey | The "password" half. **Shown only once.** | Step A4 | **Yes** |

The variable names say `AWS_...` because Restic uses the standard S3 variable names for any S3-compatible service. No Amazon account is involved.

These keys are **different from** the Restic password in `runtime\restic-password.txt`:

- **The B2 key** lets Restic reach the bucket. If you lose it, create a new key.
- **The Restic password** encrypts the backups. If you lose it, the backups are **permanently unreadable**.

### Step A1: Create a free account (no card)

1. Go to https://www.backblaze.com/sign-up/cloud-storage. The page should say **"No credit card required"**. If it now asks for card details, stop and use Option B.
2. Enter your email address and a strong password. A personal email works; a university email also works if it receives external mail.
3. **Choose the region carefully.** The sign-up form has a region choice: US West, US East or EU Central.
   - Select **EU Central**. It is the closest to Nigeria, and keeping data in the EU makes data-protection discussion simpler.
   - The region applies to the whole account and **cannot be changed later**.
4. Complete the captcha and create the account.
5. Open the verification email Backblaze sends and confirm your address. Some B2 features stay locked until you verify.
6. Sign in at https://secure.backblaze.com. Do **not** add a payment method, even if a banner suggests it.

### Step A2: Check the free-account limits

In the left menu, open **Caps & Alerts**. This page shows what your free account may use. An account without payment details cannot be billed: when a limit is reached, the service stops that kind of request (for example, downloads) until the next day.

- Record the daily limits it shows for storage, download bandwidth and transactions (Class B and Class C) **in your experiment log**. They define the maximum test size you can run in one day.
- The project account (1 December 2026) showed: storage 10 GB, download bandwidth 1 GB per day, Class B transactions 2,500 per day, Class C transactions 2,500 per day, all capped at $0.00. Backblaze does not publish these caps on a readable page, so the dashboard is the authority.
- Every Restic backup and restore uses several transactions. If a test fails part-way with a "cap exceeded" or `403` message, that is the daily limit, not an app fault. Wait for the reset and note it as a constraint in the evaluation.
- Keep test datasets small, for example tens to a few hundred megabytes. The total stored across **all** snapshots must stay under 10 GB.

### Step A3: Create a private bucket

1. In the left menu, open **B2 Cloud Storage > Buckets**, then select **Create a Bucket**.
2. **Bucket Unique Name:** bucket names are global across all Backblaze customers.
   - The rules are: 6–50 characters, letters, digits and hyphens only.
   - This project uses `recoverly`. If that name is taken in another account, pick a unique one such as `recoverly-msc-<your-initials>-2026`.
   - Use lowercase. The name goes into `RESTIC_REPOSITORY` exactly as typed.
3. **Files in Bucket are:** choose **Private**. Never choose Public: backups must not be downloadable by anyone with a link.
4. **Default Encryption:** Enable or Disable both work. Restic already encrypts everything before upload, so this would be a second layer.
5. **Object Lock:** choose **Disable**. Restic does not manage B2 object locks itself, and enabling it now complicates retention. You can discuss it in the dissertation as future work on ransomware-resistant (immutable) backups.
6. Select **Create a Bucket**.
7. On the bucket's card, find **Endpoint**, for example `s3.eu-central-003.backblazeb2.com`. **Copy it.**
   - The region is the middle part: `eu-central-003`.
   - The digits differ between accounts, so use **your** value, not the example.

### Step A4: Create a bucket-restricted application key

1. In the left menu, open **Application Keys**.
   - Do not use the **Master Application Key**: it can access and delete everything in the account.
2. Select **Add a New Application Key**.
3. **Name of Key:** for example `recoverly-key` (letters, digits and hyphens). The key name is only a label: it does **not** go into `.env`. Don't confuse it with the bucket name.
4. **Allow access to Bucket(s):** choose **only** the bucket from Step A3. This restriction means a leaked key exposes one bucket, not the account.
5. **Type of Access:** **Read and Write**. Restic must write new backups and delete its temporary lock files.
6. **Allow List All Bucket Names:** leave unticked. If initialization later fails with `AccessDenied` while everything else is correct, create a new key with this ticked. It reveals only bucket *names*, not contents.
7. **File name prefix** and **Duration:** leave empty, so the key has no prefix restriction and does not expire.
8. Select **Create New Key**. The page now shows:
   - **keyID**, which goes in `AWS_ACCESS_KEY_ID`;
   - **applicationKey**, which goes in `AWS_SECRET_ACCESS_KEY`.

   **The applicationKey is displayed only once.** Copy both into a password manager before leaving the page. If you lose it, delete the key and create another.

### Step A5: Fill in `.env`

1. Stop the backend: press `Ctrl+C` in its terminal.
2. Open `.env` in the project root. Edit `.env`, **not** `.env.example`.
3. Add these lines **without** a leading `#`. A line starting with `#` is a comment and is ignored. Use your own endpoint, bucket and keys:

   ```dotenv
   RESTIC_REPOSITORY=s3:https://s3.eu-central-003.backblazeb2.com/recoverly
   AWS_ACCESS_KEY_ID=<keyID>
   AWS_SECRET_ACCESS_KEY=<applicationKey>
   AWS_DEFAULT_REGION=eu-central-003
   ```

   - The address is `s3:https://` + your endpoint + `/` + your bucket name, with no `/` at the end.
   - The bucket name must **exactly match** the bucket the key was restricted to in Step A4. For example, use `recoverly`, not `recoverly-backup`. Copy it from the bucket card rather than typing it from memory.
   - `AWS_DEFAULT_REGION` is the region from the endpoint.
   - Don't add quotes or spaces around `=`.
   - Leave `RESTIC_PASSWORD_FILE` unset, so the app keeps using `runtime\restic-password.txt`.
4. Confirm Git ignores the file. This should print `.gitignore:1:.env  .env`:

   ```powershell
   git check-ignore -v .env
   ```

5. Start the backend again. `.env` is read only at startup.

Then continue with [Connect and run the first cloud backup](#connect-and-run-the-first-cloud-backup).

#### Optional: test the key from the command line first

Run this in a **new** PowerShell window from the project root, and close the window afterwards so the key doesn't stay in that session:

```powershell
$env:RESTIC_REPOSITORY = 's3:https://s3.eu-central-003.backblazeb2.com/recoverly'
$env:AWS_ACCESS_KEY_ID = '<keyID>'
$env:AWS_SECRET_ACCESS_KEY = '<applicationKey>'
$env:AWS_DEFAULT_REGION = 'eu-central-003'
$env:RESTIC_PASSWORD_FILE = (Resolve-Path 'runtime\restic-password.txt').Path
restic cat config
```

The result tells you what to do next:

- **"Is there a repository at the following location?"** The key works and the bucket is empty. Initialize the repository from the dashboard.
- **JSON printed.** A repository already exists. Do **not** initialize it again.
- **`AccessDenied`, `NoSuchBucket` or a signature error.** See [Troubleshooting](#troubleshooting).

---

## Option B: Google Drive through rclone (fallback)

Use this option if Backblaze is unavailable or its daily limits block your experiments. Restic cannot talk to Google Drive directly. It uses **rclone**, a free open-source tool, as the bridge.

You will end up with one line in `.env` and **no** `AWS_...` lines:

```dotenv
RESTIC_REPOSITORY=rclone:gdrive:recoverly-backups
```

### Step B1: Install rclone

```powershell
winget install --id Rclone.Rclone -e
```

Close and reopen PowerShell, then check that it runs:

```powershell
rclone version
```

If you see "rclone is not recognized", winget did not add rclone to `PATH`. The same thing happened with Restic on this machine. Find the folder that contains `rclone.exe` under `%LOCALAPPDATA%\Microsoft\WinGet\Packages\`, then add that folder to your user `PATH`.

### Step B2: Use a personal Google account

Use a personal Gmail account rather than a school Google Workspace account. School accounts often block third-party apps such as rclone.

The 15 GB free storage is shared with Gmail and Google Photos. Check the space you have free at https://one.google.com/storage.

### Step B3: Create the rclone remote

Run `rclone config` and answer the prompts as shown:

| Prompt | Answer |
| --- | --- |
| `n) New remote` | `n` |
| `name>` | `gdrive` (this name appears in `RESTIC_REPOSITORY`) |
| `Storage>` | `drive` (Google Drive) |
| `client_id>` / `client_secret>` | Press Enter to leave blank and use rclone's shared client. That is fine for tests; heavy use can be slowed by Google's rate limits. |
| `scope>` | Choose **`drive.file`**: rclone then only sees files it created itself, not the rest of your Drive. |
| `service_account_file>` | Press Enter (blank) |
| `Edit advanced config?` | `n` |
| `Use web browser to automatically authenticate?` | `y`. A browser opens: sign in with the Google account and select **Allow**. |
| `Configure this as a Shared Drive (Team Drive)?` | `n` |
| `Keep this "gdrive" remote?` | `y`, then `q` to quit |

rclone stores the Google sign-in token in `%APPDATA%\rclone\rclone.conf`. Treat that file as a secret, the same as an API key. It is outside the project folder, so Git never sees it.

Check the remote works. An empty listing with no error is success:

```powershell
rclone lsd gdrive:
```

### Step B4: Fill in `.env`

1. Stop the backend.
2. Add this line to `.env` without a `#`:

   ```dotenv
   RESTIC_REPOSITORY=rclone:gdrive:recoverly-backups
   ```

   Restic creates the `recoverly-backups` folder in your Drive when you initialize.
3. Leave the `AWS_...` lines commented out.
4. Start the backend again.

---

## Connect and run the first cloud backup

These steps apply to both options.

1. Open http://127.0.0.1:8000/api/health. Check that it shows:
   - `"storage_mode": "cloud"`;
   - `"storage_provider"`: `"Backblaze B2"` or `"Google Drive (rclone)"`.

   This only proves the address was read, not that the provider is reachable.
2. In the dashboard (http://127.0.0.1:8000), check that **Repository mode** shows **Cloud** and the provider name.
3. In **Operations**, select **Initialize repository** once.
   - A completed job in **Activity log** proves the credentials, address and bucket or folder all work.
   - The cloud repository is new and empty. Local snapshots are **not** copied across.
4. Select **Start backup**. Then open **Recovery points** and **Restore** the new snapshot. The restore job should show **Integrity PASSED**.
5. Look in the provider's web interface:
   - **Backblaze:** Browse Files.
   - **Google Drive:** the `recoverly-backups` folder.

   You should see `config`, `data`, `index`, `keys` and `snapshots`. These are encrypted Restic objects. **Never edit or delete them by hand.**

For the full set of cloud recovery trials (several versions, deleted source and so on), follow Part 2 of [LOCAL_AND_CLOUD_TESTING.md](LOCAL_AND_CLOUD_TESTING.md).

## Switching back to local mode

Put `#` in front of the cloud lines in `.env` and restart the backend. Cloud data stays where it is. Switching modes never copies or deletes data in any repository.

## Cost evaluation notes (paper section 3.21)

For the free plan, the licensing and storage cost in this study is **₦0**. Report the real costs that remain:

- **Internet data** for uploads and restores. Measure the bytes transferred: the backup job's `data_added` and the restore size are in the CSV export. Convert using your mobile or broadband data tariff and its date.
- **Electricity and the workstation itself.**
- **The free-plan ceiling.** Record repository size from the dashboard's **Repository storage** tile.
  - Backblaze: beyond 10 GB, an SME would need a paid account. Quote the per-GB price from https://www.backblaze.com/cloud-storage/pricing with the date checked.
  - Google Drive: the next step is a paid Google One plan.

  Present those as *scenario* costs for a real SME, not costs incurred in this study.

## Security checklist

- [ ] The B2 bucket is **Private**, or the Drive remote uses the `drive.file` scope.
- [ ] The B2 key is restricted to one bucket with Read and Write access. The Master Application Key is not used.
- [ ] The applicationKey and `rclone.conf` are never put in Git, screenshots, chat messages or the dissertation.
- [ ] `git check-ignore -v .env` confirms `.env` is ignored.
- [ ] An offline copy of `runtime\restic-password.txt` is kept separately from the cloud credentials.
- [ ] If a key may have leaked:
  - **Backblaze:** delete it under **Application Keys** and create a new one.
  - **Google Drive:** remove rclone's access at https://myaccount.google.com/permissions and rerun `rclone config`.

  Then update `.env` and restart the backend. The backups stay safe because they are encrypted with the Restic password.
- [ ] Remember that the key can also **delete** backups. Protecting backups from deletion (Object Lock) is not configured. Do not claim immutable or ransomware-proof storage (paper section 3.18).

## Troubleshooting

| Symptom in the Activity log | Likely cause and fix |
| --- | --- |
| `AccessDenied` / `SignatureDoesNotMatch` / `InvalidAccessKeyId` | The keyID or applicationKey was mistyped, swapped, or copied with a space. The key may also be restricted to a different bucket or deleted. Re-copy the values, or create a new key (see Step A4.6 about "List All Bucket Names"). |
| `client.MakeBucket: not entitled` during initialization | The bucket name in `RESTIC_REPOSITORY` is not the bucket the key is restricted to, so Restic can't see it and tries to create a new one, which the key isn't allowed to do. Change the name after the last `/` to the exact bucket name from Step A3, then restart the backend. |
| `NoSuchBucket` / bucket not found | Bucket name misspelled, or the endpoint region doesn't match your account's region. Copy the **Endpoint** from the bucket card again. |
| `403` / "cap exceeded" / transaction limit | The free account's daily cap was reached. Wait for the daily reset. Record it in the experiment log as a free-tier constraint. |
| Health still shows `local` | The `.env` lines still start with `#`, the wrong file was edited, or the backend was not restarted. |
| `config file already exists` when initializing | The repository is already initialized. Just run backups. |
| `wrong password or no key found` | `runtime\restic-password.txt` is not the file used to initialize this repository. Restore the original password file. |
| `rclone: executable file not found` (Option B) | rclone is not on `PATH` for the backend process. Fix `PATH` (Step B1), then open a new terminal and restart the backend. |
| `couldn't find section in config file` (Option B) | The rclone remote name in `RESTIC_REPOSITORY` doesn't match the name created in `rclone config` (`gdrive`). |
| `dial tcp` / `no such host` / timeout | No internet, DNS trouble or a firewall. Restore connectivity and retry. This is a T6 interruption trial if it is part of the experiment. |

## References

- Backblaze B2 sign-up ("No credit card required"): https://www.backblaze.com/sign-up/cloud-storage
- Backblaze B2 pricing ("First 10GB storage is always free"): https://www.backblaze.com/cloud-storage/pricing
- Restic: preparing a repository (S3-compatible storage and rclone): https://restic.readthedocs.io/en/stable/030_preparing_a_new_repo.html
- rclone Google Drive backend: https://rclone.org/drive/
- Cloudflare R2 API tokens ("You must purchase R2 before you can generate an API token"): https://developers.cloudflare.com/r2/api/tokens/
