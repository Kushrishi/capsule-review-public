# Desktop app

The optional desktop launcher opens the same Capsule Review viewer in a native window (pywebview). Import, review, queues and exports use the same code and database as browser mode. Nothing needs a network connection after installation, and no model weights or medical images are bundled. It is research software, not a clinical application.

## Install from a source checkout

Python 3.11–3.13. Keep the checkout in a stable place, because the shortcut points to its virtual environment.

Windows PowerShell (needs the Microsoft Edge WebView2 Runtime):

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -e ".[desktop]"
.venv\Scripts\capsule-review-desktop.exe --create-shortcut
```

Double-click **Capsule Review.vbs** on the Desktop. If Windows Script Host is disabled, make a normal shortcut to `.venv\Scripts\capsule-review-desktop.exe`.

macOS or Linux:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[desktop]'
.venv/bin/python -m capsule_review.desktop --create-shortcut
```

Double-click **Capsule Review.command** (macOS, uses WebKit) or **Capsule Review.desktop** (Linux, uses Qt WebEngine; you may need to mark it trusted). Linux also needs OpenGL/EGL, XCB and a graphical session; keep the WebEngine sandbox on. Shortcuts launch the source checkout; they are not installers. `python -m capsule_review.desktop` launches directly.

## Workspace

| System | Default workspace |
| --- | --- |
| Windows | `%LOCALAPPDATA%\Capsule Review` |
| macOS | `~/Library/Application Support/Capsule Review` |
| Linux | `$XDG_DATA_HOME/Capsule Review` (usually `~/.local/share/Capsule Review`) |

This is separate from browser mode's `~/.capsule-review`, and nothing is moved between them. To use another workspace, pass `--data-dir "/absolute/path"`, also when creating the shortcut.

The workspace holds normalised full-resolution PNGs and thumbnails, `reviews.sqlite3`, notes, bookmarks, intervals, predictions, detections and installed local models. Original compressed bytes and EXIF are not archived, so keep source files if you need them byte for byte. Back up the whole workspace with the app closed, or use **Save project** for a portable copy of one examination ([walkthrough](SUPERVISOR_DEMO.md#save-the-review-and-continue-in-a-clean-workspace)). Only one desktop process may use a workspace; do not run the browser server or CLI writers against it at the same time.

## Import a full examination

1. Choose **Import examination**, enter a title and optional source.
2. Under **Full examination folder**, choose **Choose local folder**, then **Import full examination**.
3. Progress, counts and skipped entries appear above the viewer. **Cancel import** stops before anything is published.

Only the chosen folder is scanned (no subfolders). PNG, JPEG and WebP files are naturally ordered and normalised one at a time, so memory depends on image size, not examination size. Unsupported files are skipped and counted. Symlinks, duplicate names or source indices, files changed during import and decode failures stop the whole import. The study is published in one SQLite transaction, so a half-imported study is never listed, and leftover staging folders are cleaned on the next launch. Reference-label CSVs remain a CLI option.

Limits: 100,000 images per folder (not benchmarked at that size), 32 MiB and 24 megapixels per image, and free space for the next image plus 16 MiB. Browser uploads keep their 1,000-file, 512 MiB limit.

Folder paths travel only over the private launcher pipe; the HTTP side receives a one-use selection grant, never a path. These routes do not exist in the browser server.

Generated-image measurements (Linux, Python 3.12, 256×256 JPEG):

| Run | Images | Output MiB | Seconds | Images/s | Peak RSS MiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Import core | 1,000 | 206 | 24 | 42 | 23 |
| Import core | 12,000 | 2,478 | 301 | 40 | 37 |
| Desktop backend | 3,000 | 619 | 112 | 27 | 54 |

```sh
python -m tests.desktop.desktop_import_benchmark --frames 1000
python -m tests.desktop.desktop_import_benchmark --frames 3000 --desktop
```

## Security and shutdown

Each launch uses an OS-assigned loopback port with no LAN listener. A one-use launch ticket becomes an HttpOnly, SameSite Strict session cookie before any page or image is served, and writes still need the review token. Host and Origin are checked, request logging is off, credentials change every launch, no Python API is exposed to JavaScript, and the webview uses a temporary profile. This blocks other local web pages and unauthenticated access, not malware running as the same user or anyone who can read the workspace. Data are not encrypted.

Closing with an unsaved draft offers **Save and close**, **Discard** or **Cancel**. A failed, conflicting or unconfirmed save (8-second limit) keeps the window open with the draft. Native replies are bounded to 2 seconds and choices expire after 2 minutes; a stalled web engine blocks closing rather than discarding the draft. After a confirmed save, summary refreshes share a 2-second deadline and a slow refresh never re-submits the review. Unsaved text cannot survive a force quit, kill or power loss.

If the launcher dies, the backend stops; if the backend fails, the window closes with an error. Completed transactions survive restart and incomplete ones roll back.

## Keyboard

Focus the frame image (or use the skip link) for ←/→, B and Space. Buttons and text fields keep their normal keys, dialogs suppress frame shortcuts, and Ctrl/Cmd+S saves outside a dialog.

## Model suggestions in exports

Review and full-span exports keep `model_suggestions` separate from human `review` entries, with run identifiers and provenance for exported frames only. The detection payload SHA-256 identifies the whole imported run, and imported provenance stays an unverified claim. Suggestion metadata is capped at 8 MiB; an export over a limit fails rather than dropping provenance.

## Restricted review prototype (generated data)

```sh
capsule-review-desktop --restricted-generated
```

A separate control mode for testing locked image exposure. It builds the 24-frame generated fixture in a temporary workspace and freezes `score_bin`, K = 2, positions [6, 12] before serving any pixels. These are generated numbers, not findings or an approved policy. `--data-dir` and shortcuts are refused.

Only the two selected source identities can be served or exported; ordinary study, import, model and export routes do not exist. Images are checked against frozen hashes before each authorisation, which is fsynced to a hash-chained ledger before pixels are returned. That records authorisation, not that a person saw the image, and the chain is not signed. **End restricted session** permanently invalidates the claim; a new launch is a new session. The export holds the two PNGs and a JSON receipt. The temporary workspace is deleted on close, so download the evidence first. This limits served identities, not human exposure, and is not a reader study.

## Tests

```sh
python -m pip install -e '.[dev,desktop]'
python -m pytest -q tests/product/test_desktop.py tests/product/test_desktop_folder_import.py tests/product/test_restricted_demo.py
python -m tests.desktop.desktop_gui_smoke                 # add --kill-backend or --folder-import
python -m tests.desktop.desktop_close_smoke               # add --discard or --stall-refresh saved
python -m tests.desktop.desktop_keyboard_smoke
python -m tests.desktop.desktop_restricted_smoke
python -m tests.desktop.macos_desktop_smoke               # macOS; add --kill-backend
python -m tests.browser.browser_close_recovery
python -m tests.browser.restricted_browser_smoke
```

On a displayless Linux host, prefix the GUI smokes with `QT_API=pyqt6 QT_QPA_PLATFORM=offscreen QTWEBENGINE_DISABLE_SANDBOX=1` (testing only).

The tests cover authenticated startup, denied access without a session, ticket replay, foreign origins, import, persistence, exports, locking, cancellation, killed-backend recovery and parent-death cleanup. GUI smokes drive a real Qt or WKWebView window; only the file and save dialog choices are automated. The [macOS workflow](../.github/workflows/macos-desktop.yml) runs them on an arm64 `macos-15` runner. Earlier dated validation logs are in this file's Git history.

Not yet verified by a person: screen presentation, accessibility, human use of the native pickers, Windows WebView2, macOS privacy prompts and Finder or shortcut relaunch. A physical-Mac checklist: launch from the `.command` shortcut; check layout, Retina scaling, focus and close confirmation; use the real folder picker (cancel once, then a folder with spaces or Unicode); deny then allow folder access; cancel and retry an import and close during one; confirm the second-window lock message; export both ZIP types and reopen them in Finder; relaunch and confirm notes and last frame persist.
