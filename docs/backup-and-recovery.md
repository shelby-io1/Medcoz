# Offline Backup & Recovery — Pharmacy Manager

## 1. How Offline Backups Work

All pharmacy data is stored in a single local SQLite database file (`pharmacy_manager.db`) running in WAL (Write-Ahead Logging) mode.

When an authorized user (`OWNER`, `MANAGER`, or `ACCOUNTANT` with `backup.manage` permission) taps **Export Backup** in **Reports & Accounting**:

1. `BackupService.exportAndShareBackup()` records an immutable `backup.exported` audit entry.
2. Executes `PRAGMA wal_checkpoint(FULL)` to flush all pending WAL frames into `pharmacy_manager.db` for a consistent point-in-time snapshot.
3. Copies the database to a timestamped file (`pharmacy_manager_backup_YYYY-MM-DDTHH-MM-SS.db`).
4. Opens the OS share sheet so the owner can save the backup to local storage, USB OTG, SD card, or an external backup folder.

## 2. Recommended Daily Backup Routine

- Export a backup at the end of every business day after closing the register.
- Keep at least 30 days of rolling daily backups on a separate storage medium (e.g., SD card, USB drive, or secondary computer).

## 3. Disaster Recovery / Restore Procedure

1. Install Pharmacy Manager on the replacement or reset Android device.
2. Complete initial setup or sign in as an `OWNER` account.
3. Navigate to **More → Reports & Accounting → Restore**.
4. Select the `.db` backup file.
5. `BackupService.restoreFromFile()` verifies the 16-byte `SQLite format 3\0` header, closes the active database, cleans stale `-wal`/`-shm` sidecar files, replaces `pharmacy_manager.db`, and reinitializes the app cleanly.
