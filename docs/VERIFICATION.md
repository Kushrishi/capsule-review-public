# Verification

Use these checks for the current checkout. Passing software checks does not establish diagnostic accuracy, patient independence, clinical sensitivity or clinician time saved.

## Core software

From a virtual environment with Python 3.11–3.13:

```bash
python -m pip install -e '.[dev]' 'filelock>=3.20,<4' 'platformdirs>=4,<5'
python -m pytest -q
python scripts/verify_public_source_boundary.py
```

Optional model, spatial and native desktop dependencies enable additional tests. Pytest reports unavailable optional checks as skips; a core-only pass does not qualify those paths. The source-boundary guard checks tracked public material, not all historical branches or external artifacts.

## Browser workflow

Install Playwright's Chromium and run against the real local server:

```bash
python -m playwright install chromium
python -m tests.browser.browser_smoke
python -m tests.browser.browser_close_recovery
python -m tests.browser.browser_project_roundtrip
python -m tests.browser.browser_guarded_optimizer
```

On a Linux CI host, `python -m playwright install --with-deps chromium` also installs required system libraries. The optional `--with-test-model` smoke needs the model dependencies and uses generated geometric fixtures. These checks exercise interface behavior, save recovery and portable review state; they do not establish medical model performance or independent human usability.

For native launch, import, close and platform checks, use [Desktop verification](DESKTOP.md#verification-and-remaining-limits). The [Tests workflow](../.github/workflows/tests.yml) and [macOS workflow](../.github/workflows/macos-desktop.yml) are the executable CI definitions. Inspect the [run for the exact revision](https://github.com/Kushrishi/capsule-review-public/actions), including skips, failures and cancelled jobs.

## Historical research replay

Start with the [research record](../research/README.md) and the relevant study's reproduction instructions. Dated commands, inputs and hashes refer to the recorded source revision; preserve that context when replaying them. [`scripts/project_status.py`](../scripts/project_status.py) checks a selected subset of retained public aggregates without model fitting.

Real-image or checkpoint verification needs the original permitted private inputs and source identities. A generated fixture cannot substitute for that evidence. Public CI excludes private medical images, individual labels, clinical score payloads and trained pathology weights. Do not acquire new data or inspect reserved outcomes simply to make an old verification command pass.

The [earlier verification log](https://github.com/Kushrishi/capsule-review-public/blob/19aa320924f27bdab52f838f6e1e8bbe3da33abf/docs/VERIFICATION.md) retains the November 1–3 measurements and their original environments. Those historical test totals are not current qualification claims.
