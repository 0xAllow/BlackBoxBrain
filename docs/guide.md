# BlackBoxBrain 1.0 user guide

[Back to the project](../README.md)

## Trash

Use **Trash** at the bottom of the left sidebar, or open it from Explorer or the map toolbar. Removing a note or map card moves it there, including its content and eligible card connections. Trash survives a reload, lock, and restart and is part of encrypted backups. A card from a trashed sub-map is recoverable after the sub-map is restored. The root Idea Map remains protected. For saved PDFs, use **Move to Trash** in the PDF reader; the original and its indexed pages can be restored from the same Trash. Immediately after a move, **Undo** restores that item without opening Trash. If the notice disappears, use Trash. Permanent deletion cannot be undone.

**Delete permanently** requires confirmation and removes the item from the current encrypted workspace and applicable map history. SQLite secure deletion is enabled and a journal checkpoint is attempted after a permanent deletion. This does not securely erase SSD blocks, pre-existing encrypted backups or recovery points, external exports, shared library attachments, or other copies. For sensitive data also use encrypted storage and apply your own backup retention policy. Previous AI conversations can still contain quoted or reviewed material; manage those separately. Idea Map exports only share map data, not separate notes or Trash. To export notes, use the individual note export or the Markdown Library.

## Vault identity

On Windows and Linux the launcher checks **is this the vault registered to this installation, and do you have its password or active recovery code?** A random installation key is stored outside SQLite and protected by the current Windows user's [Data Protection API (DPAPI)](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata). The application uses it to authenticate the vault's security metadata. A different database does not become trusted by using the same password.

- **New workspace:** create and confirm a password. The installer binds the new vault as part of setup and shows the active offline recovery code. Save the code separately.
- **Existing workspace:** make and verify a password-protected backup in the working version before upgrading if you have not already done so. At the first launch after this upgrade, select **Trust this existing vault on this installation** only after you know the file is your original workspace, then choose **Pair and unlock** with your current password. The app cannot determine who supplied an unpaired legacy file. It does not silently trust one or use a recovery code to pair it.
- **Password changes or recovery:** keep the same vault identity. Use the current password to change it, or use **Forgot password?** with the active recovery code for the trusted vault. Save the replacement code when shown.
- **New Windows profile, reinstall, or a new PC:** create a workspace in a clean installation, save its new recovery code, then explicitly restore a verified `.backup` file with its own backup password. The portable backup does not carry the old installation's identity. Do not copy the SQLite file over the new workspace or remove protection files to try to bypass a mismatch.

If identity protection is unavailable or the vault does not match, BlackBoxBrain refuses to unlock it. If this happens unexpectedly, keep the files untouched; reopen the original trusted copy in its original installation, or restore a verified backup into a new workspace.

This protects against substituting a foreign SQLite database on the Windows installation. It is not a hardware-backed or tamper-proof system: malware running as your Windows user or an administrator can act with your access, and replacing the database with an exact older copy of the same, already-paired vault is not detected. Keep verified backups outside the application folder. Linux uses an independent 32-byte key for each resolved installation path under ~/.local/state/blackboxbrain with private folder and file permissions (0700 and 0600). It depends on your Linux account and file permissions. Keep the installation path and profile stable. A process running as you can read the key. Windows keeps its existing DPAPI binding.

**Moving from 1.0** — Before changing anything, use Backup & Restore in your working copy to create and verify a password-protected .backup file. Retain the original installation and your passwords. Extract this release into a new empty directory. Create a new local vault, save the new recovery code and use Prepare Restore. Check notes, PDFs, maps, Trash and attachments after unlocking again. Older indexed text remains readable. Keep your original files until you have verified the move. Previous Python environments and model caches are outside this archive. The installer leaves them alone.

## Offline password recovery

On a new workspace, confirm your new password and choose **Create Password**. The app enables offline recovery at the same time and shows a random local recovery code once. Save it separately from the SQLite file. You can also enable or replace a code later in **Settings → Security**, using your current password. An unlocked workspace that predates the feature can enable recovery in the same way. The app cannot add recovery to an already locked workspace without its password.

From the login screen, choose **Forgot password?** and enter the recovery code and a new password. On a successful reset, existing sessions are revoked, the database key is rotated, and the previous code is replaced. A normal password change also rotates the data key and replaces an enabled code. Save the new code when shown. Old external copies are not re-encrypted. Treat the code as a secret that can recover your data. Recovery on a paired installation still requires the matched installation identity; store the recovery code separately from the SQLite file and your backup password. Keep and test an independently password-protected backup for disk loss.

## Start

Use a writable folder on a local disk. Extract the entire ZIP into its final location. The application uses a browser and a local Python service. Docker, WSL and Node.js are unnecessary for normal use.

| System | Install | Check | Start |
| --- | --- | --- | --- |
| Windows 11 x64 | `INSTALL_Windows.bat` | `CHECK_Windows.bat` | `START_BlackBoxBrain.bat` |
| Debian / Ubuntu x64 | `sh install.sh` | `sh check.sh` | `sh start.sh` |

Use CPython 3.11, 3.12 or 3.13 (64-bit). If only a newer interpreter is available, install 3.13 alongside it. The Windows installer offers a per-user WinGet installation of 3.13 when no supported version is found. You can also install it via python.org. Linux needs the venv and ensurepip modules for that interpreter. On Debian 12/13 and Ubuntu 24.04 with the default interpreter, install `python3` and `python3-venv` through the package manager.

Run the commands from the extracted BlackBoxBrain directory using your normal account. Open the installed shortcut for normal use. Pass `--no-shortcuts` to the installer to skip shortcuts. The first run downloads binary wheels from PyPI into a local environment. A normal restart reuses the environment. The check command reads the package versions, tests password derivation, and reads a synthetic PDF. It never opens your vault.

The browser opens [the local workspace](http://127.0.0.1:4176). Use **Settings → Quit BlackBoxBrain** to save the editor and stop the service. Lock other open tabs first. Save tool drafts and finish active imports, exports and AI requests before quitting. Closing a browser tab or locking the workspace leaves the service running. The launchers support `--check`, `--prepare`, `--repair` and `--no-browser`. The last option runs in the foreground for troubleshooting. Press Ctrl+C in that terminal to stop it. Close the running service before repair. Repair reinstalls application dependencies and preserves an unusable previous environment in a separate folder if necessary.

### Shortcuts and tray

The installer creates a shortcut in the Windows Start menu and on the desktop, or a Linux application entry and a launcher in the configured Desktop folder if it exists. Some Linux desktops require **Allow Launching** or hide desktop icons. Install into the final directory. If you have an older shortcut pointing to another location, keep the old installation until its vault has been backed up and verified. Remove the obsolete shortcut before reinstalling.

The tray uses the Windows notification area or system Python with GTK 3 and PyGObject on Linux. An AppIndicator panel or a compatible status icon host is needed for Linux. If unavailable, open the shortcut again and use Settings. Set `BBB_NO_TRAY=1` before launch to skip the tray. The tray's **Backup & Restore** command opens the backup panel after unlock. **Lock Vault** requests a save in each connected tab and revokes remaining sessions after ten seconds. **Quit** asks connected tabs to save and lock. If a tab cannot respond, the service stays running until you resolve the problem and quit again.

See `.venv/launcher.log` for timestamped startup events. If it reports `port-busy`, close the other service using port 4176. If it reports `environment-mismatch`, run the installer. The launcher omits command lines, vault content and credentials from this log.

### Scheduled encrypted backups

Under **Settings → Backup & Restore → Automatic backups**, select 1, 6, 12, 24 or 168 hours and keep 1–30 copies. Set a separate password and choose **Save and back up**. An immediate backup must succeed before the new schedule takes effect. Use **Run now** for another copy. Use **Disable** to remove the schedule and preserve all existing files.

The service checks roughly every 30 seconds while a session is unlocked. Overdue changes are covered after the next unlock. Each file in `data/automatic-backups/` is reread, decrypted and validated before the oldest tracked copies are removed. A password change for backups starts a separate retention set. Disabling and re-enabling also starts a new set. Manage earlier sets separately. **Verify Backup** and **Prepare Restore** accept these files.

The device-local schedule contains the backup password encrypted with a key derived from the unlocked vault. Anyone with vault access may be able to recover it. The schedule itself is excluded from portable backups. Record the backup password elsewhere. A local copy cannot protect against loss of the device.

### Offline installation

This source ZIP does not bundle Python or dependency wheels. On a connected machine using the same operating system, CPU architecture and Python minor version, use a trusted Python installation to prepare the wheels.

~~~sh
python -m pip download --only-binary=:all: --dest wheelhouse pip==26.3 -r backend/requirements.txt
~~~

Transfer the complete directory and verify its integrity. Use `sh install.sh --wheelhouse ./wheelhouse` on Linux or `INSTALL_Windows.bat --wheelhouse .\wheelhouse` on Windows with Python already installed. This option disables package indexes. The launcher checks package versions and runs a functional self-test. Only use wheels from a trusted source.

### Embedded PDF text

Select PDF on the original toolbar, choose up to ten files and select Extract. Each PDF may be up to 20 MiB. The reader runs locally in a separate process with a 45-second timeout per document. It reads embedded text only, up to 300 pages and 500,000 characters per file. After extraction, the first PDF can show a local first-page thumbnail. Use Open original to see the full document. Image-only files cannot be indexed. Mixed documents show a partial result. Save as Note uses the edited text. Save PDF to Search reads the original file again and stores the original with its searchable text. The PDF library accepts up to 100 documents and 30 MiB of originals including Trash. Image attachments in notes remain available.

## Use the workspace

- **Notes:** write and organize rich-text notes, search saved notes, and export an individual note.
- **Idea Maps:** create and connect cards, link them to notes, and open sub-maps. Export a sub-map as JSON, PNG, SVG or PDF. The file contains only the selected map. The main JSON export includes its active sub-maps.
- **PDF Search:** in the PDF workspace, extract a document, then select **Save PDF to Search**. Global Search finds literal words and phrases on indexed PDF pages and in saved notes. Open a match to read the indexed page or download the original PDF. Only embedded PDF text can be indexed. Partial indexes do not represent every page. The library stores up to 100 PDFs and 30 MiB of originals, subject to the 20 MiB per-file limit. Unsaved PDF drafts are session-only. This does not index files that were never saved to Search.
- **Markdown Library:** select a folder, review the detected files, and confirm the import. Export downloads a ZIP with Markdown files and supported attachments. Import does not write into the source folder. Use a current browser with folder selection support. Input is limited to 500 selected Markdown and supported attachment files, 8 MiB per import, 256 KiB for each UTF-8 note, and 8 MiB of stored library attachments. Hidden and unsupported files are skipped. The preview resolves common relative and wiki-style links; it is not a full Markdown extension renderer. Unchanged imported Markdown is exported verbatim when its links can still use their original paths. Idea maps, the PDF Search library, AI conversations and settings are not included in this ZIP; use the encrypted backup for those.
- **AI Assistant:** open it only when needed. Configure a compatible provider first. The model sees only the context you include; cloud assistant requests require review and confirmation. A local endpoint that forwards requests elsewhere is not made private by its local address.

## Data and backups

The BlackBoxBrain launcher always uses its own `data/` folder. This edition does not replace or migrate an older workspace automatically. Saved notes, maps, indexed PDFs and extracted page text are stored in encrypted SQLite records. The app reopens the most recently saved note or map after unlock. A **Saved** status is shown after the SQLite commit. Drafts and edits not committed before power loss cannot be guaranteed to survive. Keep the application bound to its default loopback address. This is a personal workspace, not a public server or a multi-user deployment. Login does not store a plaintext password; Argon2id derives a wrapping key for the encrypted workspace key. Use a long, unique passphrase. A stolen database can still be subjected to password guesses, and malware on an unlocked computer can bypass application-level protections.

Use **Backup & Restore** for a password-protected backup. This edition exports `BlackBoxBrain.backup`. Older `.bbbbackup` backups are incompatible, including if renamed. Keep the edition that created any old backup if you still need it. **Verify Backup** checks a file with its own backup password without replacing the current workspace. Use **Restore Backup** only when you intend to replace its contents. Keep the backup password separate and keep a verified recovery copy on another drive. The encrypted backup includes the PDF Search library; the current backup limit is 96 MiB of unencrypted JSON with 8 KiB reserved for export overhead. Large exports and restores require additional RAM for several copies and extra disk space for a recovery point. This is not a substitute for testing that you can restore. **Markdown ZIP exports are unencrypted**, and are intended for portability, not as a full workspace backup. Store or share them accordingly.

### Restore and rollback

1. Select Settings → Backup & Restore. Create an encrypted backup using a separate password and save it outside the project. Verify the downloaded file with Verify Backup.
2. On the destination, unlock and choose Prepare Restore. Check the counts before confirming. The restore replaces saved data and API credentials. The destination login and recovery code remain active. The preview expires after five minutes. Any intervening record change requires a fresh preview.
3. Before replacement, the app verifies an encrypted recovery snapshot under data/recovery. The restore reads back its writes within a single SQLite transaction. If a local file cannot be created or verified, replacement stops. Reopen the vault and check the restored content. Use Recover previous workspace to return to a previous local snapshot.
4. Keep a portable, verified backup on another device. Local recovery points depend on this installation and may contain older sensitive material. File verification cannot establish that the copy includes edits that were never saved.

