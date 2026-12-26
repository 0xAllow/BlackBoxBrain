# BlackBoxBrain 1.0 verification

All checks used synthetic data on Linux x64 with Python 3.12 and PyMuPDF 1.26.6. The release requirements specify PyMuPDF 2.2. The runtime environment check passed. The 12 original unittest cases and the Node.js HTTP test passed. The large restore check below was completed on the original 1.0 build.

- Vault checks covered password changes, recovery, session revocation, rejection of a substituted database and API credentials bound to their destination.
- Backup checks covered a different destination, stale previews, wrong passwords, corruption, simulated write failure and rollback. A 68,510,931-byte backup restored successfully with both PDF hashes matching.
- The HTTP test exercised bundled browser assets, setup, PDF extraction and download, backup verification and lock. Boundary tests covered untrusted origins, invalid hosts, unauthenticated access, protected local files and security headers.
- WebKitGTK displayed the notes editor, map and backup panel at 1360 × 900. Screenshots use an example field journal. The lock action hid the workspace. Automated map tests checked isolated sub-map exports in four formats.
- The release removes obsolete demo messages, protects note titles from interface translation in the command palette, checks host and origin headers, handles invalid preference types and rejects redirected recovery directories.

## AI integration checks

Five further unittest cases use an isolated vault and mock HTTP transports. They cover OpenAI, Anthropic, Gemini, Ollama, DeepSeek, Kimi, OpenRouter and Hermes request formats, credentials, explicit agent selection, review replay protection, redaction, truncated answers, authentication failures and scope changes. A restore test removes the chat and connection, restores them from the encrypted backup and checks the page reference and credential on a subsequent simulated request.

WebKitGTK on Linux connected to the running application using mock upstream services. The OpenRouter flow covered preset switching, model listing, a response test, a note plus a sub-map and a saved page, reviewed generation and navigation to the PDF. The Ollama flow covered model selection, streaming, citations, confirmed insertion, No Context and locking. These checks do not establish remote availability, account permissions, provider pricing, model quality or agent behavior.

The test client emits a Starlette deprecation warning about its HTTP transport. The live test uses a separate client. Windows, Chromium, a clean online install with the exact pins and live AI providers were not exercised in this release pass. No independent penetration test or physical power-loss test was performed.

## Desktop pass

The desktop build passed 20 unittest cases and the live HTTP test on Linux x64. New coverage includes authenticated shutdown, a second session, automatic backup rotation, restoring an automatic copy, failed writes, corrupt schedules and a vault password change. The CI workflow adds an installed-launcher smoke test on Windows and Linux.

On Linux, two concurrent launches used the same service. The generated desktop entry passed desktop-file-validate. WebKitGTK exercised enabling automatic backups, creating another copy and quitting through Settings. Programmatic activation of GTK menu items exercised backup navigation, locking, unlocking and shutdown. A physical panel click and native Windows behavior were not verified here.

PyPI access returned HTTP 403. The Linux installer check used an isolated project copy with locally available packages and a temporary PyMuPDF 1.26.6 requirement. The distributed requirements still specify 2.2. A clean download with the pinned versions and the hosted CI run remain unverified.

## Immediate restart

A Linux shortcut launch during the brief interval after Quit could reopen a backend that was about to exit. The status endpoint now reports shutdown and the launcher waits for the previous worker to release its process lock before starting another instance. The desktop smoke test now requests an immediate restart, verifies the new instance ID, unlocks the existing vault and shuts down again.

The follow-up check used a fresh Linux virtual environment without system packages, installed from local wheels in a path containing spaces and a non-ASCII character. The installed environment occupied about 117 MiB. Only the test copy used PyMuPDF 1.26.6. Windows and installation with the distributed PyMuPDF 2.2 pin still require verification.

## Windows preflight for 1.0

Seven new portable tests passed on Linux with CPython 3.12. They cover wheel selection and digest rejection, temporary staging, version diagnostics, simulated shortcut failures and destinations, redaction of a simulated download failure, and refusal to run native verification on Linux. Run them with `python -B -m unittest tests.test_windows_validation`. The non-Windows guard test skips on Windows.

The local offline package set contained PyMuPDF 1.26.6. Both pip resolution with the release requirements and the Windows wheel selector rejected it. A single dependency probe took 99 ms on this Linux host and identified PyMuPDF as the only mismatch. This timing covers version detection alone.

Native Windows execution, installation with PyMuPDF 2.2, Windows performance and visual tray behavior remain unverified. The Windows preflight checks registration and removal of the tray icon but does not click the menu or exercise a browser. The permanent Windows installer, repair path and temporary preflight now share the same checksum check for the specified Windows PDF wheel. Other packages still require trusted sources.

## Windows installer checksum update

Four new portable tests passed on Linux, along with the updated digest selection test. Windows branches used simulated platform values and controlled subprocesses. Coverage includes missing and modified wheels, offline repair with a private copy, simulated online rejection, cleanup and Linux passthrough. The installer already runs pip check, so the preflight no longer runs it twice.

A real pip dry run accepted a pinned requirement and a matching explicit local wheel under a path with spaces and a Romanian character. This probe used the available pip 26.3 wheel. A separate 63.1 MB synthetic input was copied and rejected in 158 ms with about 266 KiB peak traced Python allocations on Linux. These checks do not establish native Windows performance or PyMuPDF compatibility.
