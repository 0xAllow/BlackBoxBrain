# BlackBoxBrain 1.0

**Keep your notes, idea maps and searchable PDFs in an encrypted workspace on your computer.**

Remember a sentence from a paper but forget the filename? Search for the phrase, open the matching PDF page and link it to a note. When you need a second perspective, ask an optional AI assistant to compare that page with your notes and map.

![BlackBoxBrain workflow showing PDF pages, Markdown and maps in a local vault, followed by a review of the text sent to AI](docs/images/blackboxbrain-overview.gif)

BlackBoxBrain runs in your browser through a local Python service. The core workspace works offline after installation. You can use it without an account, a subscription or an AI connection.

[Install and start](#install-and-start) · [Lock or stop](#lock-or-stop) · [Import and export](#import-and-export) · [AI Assistant](#ai-assistant) · [Backup and restore](#backup-and-restore) · [User guide](docs/guide.md)

*The animation and feature illustrations use sample data and simplified views of the interface. See the app screenshots for [Notes](docs/images/notes.png), [Idea Map](docs/images/idea-map.png) and [Backup & Restore](docs/images/backup.png).*

## Updating an existing vault

Create and verify an encrypted backup first. Quit BlackBoxBrain, extract the new source files into the existing application folder, and keep your local data and installation key. Run **Check** and **Start**. Older builds may reject workspaces containing folders in Trash. Keep your pre-update backup if you plan to roll back.

## Install and start

1. Download the ZIP from the author's official GitHub repository. Extract **all files** into a permanent, writable folder on a local disk. Keep the application in that folder once you create a vault.
2. Use **64-bit CPython 3.11, 3.12 or 3.13**. If your default Python is newer, install a supported version alongside it. On Windows, the installer can offer Python 3.13 through WinGet. On Debian or Ubuntu, install the matching Python `venv` package.
3. Run **Install**, **Check** and **Start** in order. On Windows, double-click the files in the extracted folder. On Linux, open a terminal in the folder containing `startup.py` and run the commands below.

| Task | Windows 11 x64 | Linux x64 |
| --- | --- | --- |
| Install once | `INSTALL_Windows.bat` | `sh install.sh` |
| Check the installation | `CHECK_Windows.bat` | `sh check.sh` |
| Start the app | `START_BlackBoxBrain.bat` | `sh start.sh` |

The installer downloads packages from PyPI into a private `.venv` folder and creates shortcuts for your user account. The check verifies package versions, password derivation and PDF reading without opening the vault. For an offline install, follow the [wheel download instructions](docs/guide.md#offline-installation). Everyday use requires no Docker, WSL or Node.js.

### First launch

1. If your browser does not open, visit [http://127.0.0.1:4176](http://127.0.0.1:4176) on the same computer.
2. Enter and confirm a password of at least **12 characters**. Select **Create Password**.
3. Save your offline recovery code somewhere safe, separate from the computer. You will only see it once. If you forget your password, use **Forgot password?** on the paired installation and save the replacement code.
4. Create your first note or open **Markdown Library** to import existing work. Press **Ctrl+K** to find commands.

On later launches, use the BlackBoxBrain desktop shortcut, the Windows Start menu, the Linux application menu or the Start command above. Choose **Unlock** with your vault password. The launcher reuses a running instance.

## Lock or stop

| What you want to do | What to use |
| --- | --- |
| Step away | Use the lock icon or **Lock Vault** in the tray. The local service stays running. |
| Reopen a closed browser tab | Use the shortcut or visit the local address again. Closing a tab leaves the service running. |
| Stop the application | Save drafts, finish any imports or AI requests, lock other open tabs and select **Settings → Quit BlackBoxBrain**. |
| Quit from the desktop | On a supported desktop, open the tray menu and choose **Quit BlackBoxBrain**. If a tab cannot save, return to that tab and resolve the problem before quitting again. |
| Restart | After the service stops, use the shortcut or the Start command. |

If the tray is unavailable, use **Settings** in the browser. See [startup and troubleshooting](docs/guide.md#start) for launcher options and logs.

## Your local vault

![A field journal in BlackBoxBrain showing note folders, a landscape image and encrypted local storage](docs/images/blackboxbrain-01-vault.png)

Organize notes, images and code in folders. Search notes alongside saved PDF pages. **Undo** reverses a recent removal, and **Trash** lets you restore items later unless you permanently delete them.

The service listens on `127.0.0.1`. BlackBoxBrain uses Argon2id for password-based key derivation and AES-GCM to protect stored content in SQLite. An installation key is kept separately from the database, using Windows DPAPI or a private file under your Linux user profile. Protect your operating system account and lock the vault when you leave your desk.

## Workspace shortcuts

- Press **Ctrl+K** or choose **Commands** to find notes by title or folder, search note text and PDFs, create sub-maps, import or export, open backups, or lock the vault. When more than 100 matches exist, the palette shows the first 100 and prompts you to refine the search.
- Use **Collapse** or **Expand** above Explorer. A new note automatically expands its folder. Folder counts include notes only. The accent line marks the active item.
- Select note text for bold, italic, links, colors and AI actions. **Read** mode keeps the AI menu available without formatting controls.
- **Settings → Security → Security & Storage** shows recovery status, changes, configured AI connection types and the last verified automatic backup reported by the scheduler. Recovery status updates after activation. Use **Refresh** for a new snapshot. The size estimate measures workspace JSON against the import budget, not disk usage. Manual backup downloads are not tracked here.

### Align shapes in Idea Map

Press and hold a shape to see its existing alignment. Drag to align centers (solid violet) or matching edges (dashed teal) within four screen pixels. You can align opposite edges too, such as the right edge of one card with the left edge of another. Resize to align right and bottom edges. Only the pointer that begins a drag controls it. Hold **Alt** while moving for free placement. Guides disappear on release and are excluded from exports. This works on both the main map and sub-maps.

## Notes and folders

- Select **Read** to follow a web link with one click. In **Edit**, use **Ctrl+click** to open it or click to review the address, copy, edit or remove it. **Links** filters destinations and groups duplicates without contacting the websites.
- Right-click a note to pin, move or duplicate it. **Set name color** offers swatches, recent colors, a picker and HEX input. Right-click a folder to rename it, move its contents or delete it.
- When deleting a folder, choose where to move its maps. Keep notes active or send them to Trash with the folder. The last folder needs a replacement. Restore the folder in **Trash** or use **Undo** immediately.
- **Document** includes recent notes, Markdown copying and history. **Text Formatting → Clear formatting** acts on selected text. Word count, character count and the last recorded title or body edit appear above the note.

BlackBoxBrain rich Markdown files preserve supported colors and code blocks when reimported through Markdown Library. ZIP exports shorten long Unicode names and disambiguate duplicate file paths for Windows and Linux.

### Saving and recovery

Wait for the encrypted save confirmation before quitting. Use one editing tab per vault. If a save fails, keep the tab open. When available, BlackBoxBrain encrypts changed note titles and bodies in tab storage and offers to recover them as separate notes on the next unlock in that tab. Up to five encrypted snapshots are kept per vault in the same tab. Use **Markdown Library > Manage recovery drafts** to preview and restore selected versions within the 30 MiB save budget. Unselected versions remain encrypted in this tab. Discard an unreadable snapshot only if you accept losing all versions in it. At capacity, new snapshots are refused to preserve earlier drafts. Browser storage limits, an expired session or closing the tab can prevent recovery. General map edits, attachments and folder operations are outside this fallback. AI map outlines have a separate recovery path described below. Pending encrypted versions in the same tab can still be opened after changing or resetting the password on the same vault. Keep that tab open until you have saved your recovered notes.

Note history keeps up to five earlier bodies, sampled at most once per minute for bodies up to 150,000 characters. Earlier text may remain in history and encrypted backups after edits. History is excluded from single-note exports.

## Import and export

![An Idea Map connecting field notes about the night sky, with PDF, PNG, SVG and JSON export options](docs/images/blackboxbrain-02-idea-map.png)

| Start with | What to do |
| --- | --- |
| An AI response or chat selection | Open a note and press **Ctrl+V** at the cursor. For a preview, use **Document → Import**. |
| A Markdown folder | Open **Markdown Library**, choose a folder, review the file list and select **Import selected files**. |
| A PDF with selectable text | Open **PDF**, choose a file and select **Extract**. Use **Save as Note** for edited text or **Save PDF to Search** for the original and its searchable text. Image-only scans have no text to extract. |
| Connected ideas | Open **Idea Map**, create cards and link them to notes. Use **New sub-map** to explore a branch. Open that sub-map and choose **Export** to save just that branch as PDF, PNG, SVG or JSON. |
| Notes to use elsewhere | Export an individual note, or select **Export notes and attachments (ZIP)** in **Markdown Library**. |

In **Markdown Library**, export selected notes with linked library files or all active notes with all library files, including unlinked ones. Both options include legacy note attachments for the exported notes. Legacy HTML attachments use a safe .html.txt suffix. Review the ZIP before sharing.

After permanently removing a note, open **Markdown Library → Review unused attachments**. Select the library files you no longer need and confirm deletion. Files with managed links in active notes, Trash or available note history are excluded. Resolve pending recovery drafts first. Check references outside the app and other tabs yourself. Existing backups and exported copies remain unchanged.

Markdown ZIPs keep nested folder paths when you rename a note. TXT and Markdown exports separate headings through level six.

**Document exports and Markdown ZIPs are unencrypted.** Use an [encrypted backup](#backup-and-restore) to preserve or move the full workspace.

### Rich Text & AI Chat Import

Bring content from ChatGPT and other AI conversations into editable notes using rich-text copy/paste or a Markdown, TXT, HTML, or BlackBoxBrain single-note JSON file. The local importer sanitizes HTML and preserves supported text formatting, inline colors, tables, links, and separate code blocks. Use **Document → Import** to preview content before adding it; unsupported styles and colors that are not included in the source cannot be reproduced exactly.

1. Select the conversation text in your browser and copy it. A chat's **Copy** button may supply only plain text or Markdown.
2. Open **Document → Import**, paste into the box or choose a UTF-8 file up to 1 MiB (32 MiB for note JSON). Supported files include Markdown, TXT, HTML and single-note JSON exported by BlackBoxBrain 1.0.
3. Review the preview. The app checks the combined workspace size before adding an import. A 30 MiB import budget leaves room for save metadata. If the check fails, reduce the selection or free space first. Switch to **Markdown** or **Plain text** when available. Choose **Append to note** to keep existing content. Use **Document → Undo** to reverse the addition.

The importer runs locally. It keeps supported inline text and background colors, tables and separate code blocks. It removes scripts, external images and page styles. Colors supplied only by the original site's theme cannot be recovered. The Markdown reader recognizes headings, numbered and nested lists, simple pipe tables, HTTP(S) links, quotes, bold, italics, inline code and fenced code blocks. For best results, ask your assistant to put each code sample in its own fenced block with a language label.

Single-note JSON exports include the current title, note type and HTML body. The original Markdown source, folder, attachments and version history are excluded. Review older exports before sharing them. JSON imports the note body only. The destination keeps its title, folder and identity. Attachments and other workspace records are excluded. Use a vault backup to transfer the complete workspace.

## AI Assistant

Select up to 6,000 characters in a note and choose **AI ✦** to ask a question, summarize, explain, translate, improve writing or generate an idea map. The assistant prepares a draft in an empty conversation. Selections over 6,000 Unicode code points are blocked instead of being shortened, including in manual context selection. Only the selection is attached by default, with a generic source label in place of the note title. Expand **Context** to inspect it. Review the destination, request and excerpts before confirming a send.

For a map, choose **Create sub-map** on the response. Edit the topic and up to 12 branches before saving. Use one line per branch, with an optional colon and space before the details. This creates a separate editable map under Idea Map. The preview stays open until saving succeeds. If saving fails, use **Retry save**. When tab storage is available, the submitted outline is encrypted before saving and offered again after unlocking in the same tab, or through **Markdown Library → Manage recovery drafts**. If a recovered outline differs from a map with the same ID, you can save it as a separate sub-map. Changes made after a failed attempt are included on the next retry. Keep the tab open until saving succeeds.

![An example conversation using a selected field note, a local Ollama connection and a numbered citation](docs/images/blackboxbrain-03-ai-assistant.png)

Connect your own model, choose the sources and review what will be sent. BlackBoxBrain includes no model weights or shared API keys. Cloud providers may charge for requests and retain submitted text.

1. Open **Settings → Models & Processing AI → Add connection**. Choose a preset, supply an API key if required and use **Load Models** or enter the model ID. Save the connection.
2. Select **Test response** to send a small test prompt without workspace content. **Test Connection** checks service metadata when available. A model listing alone does not confirm access.
3. Open **AI Assistant**, select the connection and use **Context → + Add notes, maps or PDF pages**. Uncheck **Current Note** if you only want the added sources. For PDF pages, first use **Save PDF to Search**.
4. Ask a question. Check the destination, instructions, conversation history and excerpts. Remove sensitive phrases, update the preview and select **Send reviewed text** when ready.
5. Follow the numbered citations to check the answer against your sources. Use **Insert into Note** and confirm to keep a draft.

> Which observations in my field journal support the plan in this map? Cite the relevant passages and point out anything I still need to check.

<details>
<summary>Model connections, privacy and troubleshooting</summary>

| Preset | Connection | What to provide |
| --- | --- | --- |
| Ollama | Local Ollama HTTP API | Start Ollama and install a text model first. Select its exact tag. The default local server needs no key. |
| OpenAI | Responses API | API key and a GPT model with Responses support |
| Anthropic | Messages API | Anthropic API key and a Claude model ID |
| Gemini | Generate Content API | Gemini API key and a model that supports text generation |
| DeepSeek | Chat Completions | DeepSeek API key and a model from its catalog |
| Kimi | Chat Completions | International Moonshot API key for `https://api.moonshot.ai/v1` |
| OpenRouter | Chat Completions | OpenRouter key and the full `provider/model` ID. Requests may go to another provider. |
| Hermes Agent | Local Chat Completions gateway | Enable the Hermes API server. Use its own server key, `http://127.0.0.1:8642/v1` and the advertised model ID, typically `hermes-agent`. Select it explicitly in chat. |
| Custom | Configurable under **Advanced options** | Set the API base URL, location, protocol and authentication. Choose the protocol that matches your server. |

A local address identifies the first destination. A proxy or agent can still use the internet, log requests or execute tools. **Hermes is excluded from automatic selection and document analysis.** Use an isolated, trusted agent with unnecessary tools disabled. For sensitive work, verify that your chosen service stays offline. A consumer chat subscription may require separate API access and billing.

**Auto** follows your routing preference. Select **local-only** to restrict automatic routing to local endpoints. Use **No Context** to clear attached sources and start with conversation history unchecked.

Source selection runs locally. For assistant chat, the backend prepares up to 16,000 characters of source text. It sends reviewed text to the selected service, including any history you approve. The original PDF and map images stay out of the chat request. The preview expires after three minutes.

The vault stores encrypted chat history and API credentials. Deleting a source document can leave excerpts in existing conversations. Delete those chats separately if needed.

If a provider cannot list models, enter a model ID manually. If it does not support streaming, turn off **Stream responses** in **Advanced options**, save and retest.

</details>

## Backup and restore

Your recovery code helps reset a forgotten password on a paired installation. **To recover after disk loss or move to another computer, keep a verified backup on a separate drive.**

1. In **Settings → Backup & Restore**, choose a separate backup password and select **Create encrypted backup**. Store that password separately.
2. Select the downloaded `.backup` file, enter its backup password and choose **Verify Backup**. This checks the file without changing your workspace.
3. To restore, first back up any current work you want to keep. Select the source file, enter its backup password and choose **Prepare Restore**. Review the summary before confirming **Restore Backup**. This replaces the destination workspace and settings. The destination vault keeps its login password.

On a new computer, install BlackBoxBrain and create a fresh vault before restoring. Copying SQLite alone leaves out the installation key. The encrypted backup includes saved PDFs, chat history and API credentials. Keep the backup private.

For scheduled copies, open **Automatic backups**, choose an interval, retention count and password, then select **Save and back up**. Further copies are made when the vault is unlocked and saved data has changed. Copy a verified file from `data/automatic-backups/` to a separate drive.

[Backup settings screenshot](docs/images/backup.png) · [Recovery and vault identity](docs/guide.md#vault-identity) · [Scheduled backups](docs/guide.md#scheduled-encrypted-backups)

## Checks and troubleshooting

- **Windows preflight** — Run `VERIFY_Windows.bat` in a desktop session with a supported Python version. It uses a temporary installation and sample vaults. Read `status` and, on failure, `failed_step` in `Windows-check-*.json`. Run the regular installer afterwards.
- **Missing shortcut** — Use the Start command above. To install without shortcuts, run `INSTALL_Windows.bat --no-shortcuts` or `sh install.sh --no-shortcuts`.
- **Broken environment** — Quit the app, then run `START_BlackBoxBrain.bat --repair` or `sh start.sh --repair`. Check `.venv/launcher.log` if startup fails.

<details>
<summary>Verification scope and developer commands</summary>

An earlier Windows x64 build passed all 12 preflight stages on Python 3.12.10 with PyMuPDF 2.2. It checked the temporary installation, PDF extraction, backup and recovery, local access controls, shortcut creation and tray registration. Real desktop clicks and provider accounts require separate checks. The [earlier Linux checks](docs/verification.md) used PyMuPDF 1.26.6 for the installation test.

Windows installation and repair check the [PyMuPDF 2.2 Windows x64 wheel](https://pypi.org/project/pymupdf/2.2/#files) against its published SHA-256. This check covers that wheel only. Use trusted sources for all packages.

With the project environment activated, run the following from the repository root. The live client test requires Node.js 24. The large restore test needs additional RAM.

```sh
python -B -m unittest discover -s tests -v
python -B -m tests.live
python -B -m tests.large
```

The [CI workflow](.github/workflows/local.yml) targets Windows and Linux with Python 3.11–3.13 and includes a Chromium flow on Python 3.13.

</details>

## License

BlackBoxBrain's original code and artwork are available for local use under the [BlackBoxBrain 1.0 License](LICENSE). Download the project from the author's official GitHub repository. Share the repository link instead of rehosting files. Modifications and redistribution require prior written permission, subject to the exceptions in the license.

Third-party components retain their own licenses. The PDF engine, [PyMuPDF](https://pypi.org/project/PyMuPDF/2.2/), is available under the GNU AGPLv3 or a [commercial agreement with Artifex](https://artifex.com/licensing/).

## Contact

If you’d like to help develop BlackBoxBrain further, please contact me through my GitHub profile to discuss your idea before making changes.
