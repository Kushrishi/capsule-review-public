# User guide

Install the viewer, review a generated test sequence, save it, reopen it elsewhere and check the software. No medical images, trained model or GPU are needed. Methods are in [METHODS.md](METHODS.md) and results in [RESULTS.md](RESULTS.md).

## Install and open the test sequence

Python 3.11 or newer, Git and a browser.

On macOS or Linux:

```bash
git clone https://github.com/Kushrishi/capsulecompass.git
cd capsulecompass
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
capsule-review --data-dir ./demo-workspace serve
```

In Windows PowerShell:

```powershell
git clone https://github.com/Kushrishi/capsulecompass.git
cd capsulecompass
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\capsule-review.exe --data-dir .\demo-workspace serve
```

Open **http://127.0.0.1:8765** and choose **Open test sequence**: 24 generated images with generated scores (`capsule-review --data-dir ./demo-workspace demo` does the same from the command line and is safe to repeat). Use a separate workspace for the demo so real images never mix with it.

Keep the viewer on your own machine. It binds to `127.0.0.1`, has no user accounts and does not encrypt its workspace.

## Five-minute walkthrough

| Step | In the viewer |
| --- | --- |
| 1 | Browse the 24 numbered frames. |
| 2 | Select **Compare six-image queues** to see each policy's six images and the longest stretch it skips. |
| 3 | Under **Research review queue**, try a few options for **Selection policy** and select **Build review queue**. **Inspect gap** shows the frames a queue leaves out. |
| 4 | Bookmark a frame, write a note and **Save review**. Open **Marked image intervals** on the right, then use **Mark start** and **Save end** to mark an interval. Under **Landmarks and transit**, mark the first image past the Z-line, pylorus or ileocaecal valve. If a gut-position model has been run, **Open** shows its suggested image, and **Check it** shows one image at a time, asks which part of the gut it is (you can answer **Can’t tell**) and narrows to the crossing from your answers. You still mark the landmark yourself. With the one model tested for it, the panel also warns when that model is unsure. No warning does not mean the suggestion is right. |
| 5 | Select **Export review**. **Verify evidence**, **Export saved images** and **Export full spans** are under **More** beside it. |
| 6 | Select **Study results** to see the saved Galar 11–20 results at 10% and 25%. |

A saved note records what the reviewer entered, and a selection count records how many images a policy kept. Neither measures diagnostic performance or reading time.

## Save and reopen a project

Choose **Save project**. The viewer saves the current draft, prepares the archive, verifies it and offers one `.capsule-project.zip`. **Cancel preparation** stops before the last step without touching the saved review. **Download project** retries the same prepared copy for ten minutes; later edits are not in it.

Start a second workspace and open the file. `--port` lets it run beside the first one:

```bash
capsule-review --data-dir ./reopened-demo serve --port 8766
```

Open **http://127.0.0.1:8766**, choose **Open project**, check the summary and confirm. The examination opens at the saved frame with its notes, bookmarks, intervals, landmarks, histories, scores and saved queue, all still editable. The original workspace is not needed. Each open creates a separate examination; two people's edits are not merged.

| Format | Limit | Notes |
| --- | --- | --- |
| Version 1 (default) | 512 MiB | Stores normalised PNGs |
| Version 2 | 768 MiB | Needs a version 2 reader |
| Version 3 | 768 MiB | Stores metadata-stripped source JPEGs and rebuilds each PNG on opening; rejects the project if any hash differs |

All formats allow 25,000 images, 2 GiB expanded and 32 MiB of metadata. Choose the version in the **Format** menu, under **Formats and limits** below **Save project**, or pass `--format-version`. Projects are unencrypted, so keep any with real images or notes private. They hold imported images and model outputs, not unimported video frames, EXIF data or model weights.

Command line:

```bash
capsule-review --data-dir ./demo-workspace studies
capsule-review --data-dir ./demo-workspace project save STUDY_ID review.capsule-project.zip
capsule-review project inspect review.capsule-project.zip
capsule-review --data-dir ./reopened-demo project open review.capsule-project.zip --expected-sha256 CHECKSUM
```

Hashes check integrity, not authorship or medical validity.

## Exports

| Export | Contains |
| --- | --- |
| **Export review** | Saved images and interval start and end images (up to 250) |
| **Export full spans** | Every imported image inside each interval, plus saved images |
| **Export saved images** | Saved images only, with intervals kept as context |

Each ZIP is written to a temporary folder, reopened and checked before download. Extract it fully before opening `index.html`. `evidence.json` holds source identities, the reason each image was kept, review history and model-suggestion provenance, with model suggestions kept apart from human entries. An export is an evidence selection, not proof that anyone viewed an image.

**Verify evidence** rebuilds a review export from the saved history and the complete study manifest and fails if they disagree. The browser sees only counts: interval-interior images left out, and distances to the nearest selected image beside a uniform selection of the same size. To check an archived export later, save the manifest from `GET /api/studies/{id}/manifest` (it holds private identifiers) and run:

```bash
python scripts/audit_review_evidence.py --review-zip /private/review.zip \
  --study-manifest /private/study.json --output /private/receipt.json
python scripts/verify_full_span_evidence.py --archive /private/full-span.zip \
  --study-manifest /private/study.json --output /private/full-span-aggregate.json
```

Both outputs are aggregate-only and never overwrite a file. They prove consistency with the supplied manifest; they cannot authenticate where images came from, and exports are not signed. In a [Galar 23 replay](../research/docs/GALAR23_FULL_SPAN_REAL_PIXEL_REPLAY.md), the full-span export kept 2 of 4 blood-positive images that the boundary-only export missed, using 295 images instead of 79.

## Desktop app

An optional native window around the same viewer (pywebview). Python 3.11–3.13.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[desktop]'
.venv/bin/python -m capsule_review.desktop --create-shortcut
```

On Windows use `.venv\Scripts\capsule-review-desktop.exe --create-shortcut` (needs the WebView2 Runtime). The shortcut is **Capsule Review.vbs**, **.command** or **.desktop**; it points at this checkout, so keep the checkout in place.

- Workspace: `%LOCALAPPDATA%\Capsule Review`, `~/Library/Application Support/Capsule Review` or `~/.local/share/Capsule Review`, separate from browser mode's `~/.capsule-review`. Change it with `--data-dir`. One process per workspace.
- Full examinations: **Choose local folder**, then **Import full examination**, imports a whole folder of PNG, JPEG or WebP images one at a time, up to 100,000 images, and publishes nothing until the import finishes. Generated 256×256 JPEGs imported at about 40 images per second.
- Security: a random loopback port, a one-use launch ticket and a strict session cookie keep other local web pages out. It does not protect against malware running as the same user.
- Closing: an unsaved draft offers **Save and close**, **Discard** or **Cancel**. A failed save keeps the window open.

`capsule-review-desktop --restricted-generated` runs a separate mode that serves only two pre-chosen generated images and logs each authorisation in a hash chain. It is a control test, not a reader study.

Not yet checked by a person: screen presentation, accessibility, Windows WebView2 and macOS privacy prompts.

## Check the software

```bash
python -m pip install -e '.[dev]' 'filelock>=3.20,<4' 'platformdirs>=4,<5'
python -m pytest -q
python scripts/verify_public_source_boundary.py
python -m playwright install chromium
python -m tests.browser.browser_smoke --transport localhost --output test-results/demo
python -m tests.browser.browser_project_roundtrip
```

Other browser checks live in `tests/browser/`, desktop checks in `tests/desktop/` (`python -m pip install -e '.[dev,desktop]'`; on a displayless Linux host prefix them with `QT_API=pyqt6 QT_QPA_PLATFORM=offscreen QTWEBENGINE_DISABLE_SANDBOX=1`). The [Tests](../.github/workflows/tests.yml) and [macOS](../.github/workflows/macos-desktop.yml) workflows are the exact definitions. Missing optional extras show as skips.

`python -m capsule_review.cuda_qualification` and `python -m capsule_review.mps_diagnostic` check, on generated images only, that the spatial research models build, train one step and reload identically on an NVIDIA or Apple GPU. No device has been qualified yet; see each module's `--help`.

To replay a study, start from the [research record](../research/README.md) at the source revision it names. Real-image checks need the original permitted private inputs. Passing these checks does not establish diagnostic accuracy, patient independence or time saved.

When sharing screenshots, use only generated images and public numbers.

Until December 2026 this project was called Capsule Review. The Python package, the `capsule-review` commands, the desktop workspace folder, dated study records and frozen plans keep that name.
