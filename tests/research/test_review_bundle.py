"""The review bundle removes identifiers and refuses to write a bundle that leaks."""

from __future__ import annotations

import importlib.util
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load():
    spec = importlib.util.spec_from_file_location(
        "make_review_bundle", ROOT / "scripts" / "make_review_bundle.py"
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rb = _load()


def test_names_and_links_are_replaced_in_text():
    pattern = rb._identifier()
    text = (
        b"Copyright (c) 2026 Kush Rishi\n"
        b"See https://github.com/Kushrishi/capsule-review-public/issues and https://kushrishi.com/x.\n"
        b"Mail 91156440+Kushrishi@users.noreply.github.com\n"
    )
    out = rb.redact(text, pattern)
    assert not pattern.search(out)
    assert out.splitlines() == [
        b"Copyright (c) 2026 Anonymous",
        b"See https://anonymised.link and https://anonymised.link.",
        b"Mail Anonymous+Anonymous@users.noreply.github.com",
    ]


def test_binary_files_are_left_alone_and_caught_by_the_scan():
    pattern = rb._identifier()
    blob = b"\x89PNG\xff\xfe author=Kushrishi"
    assert rb.redact(blob, pattern) == blob
    assert rb.leaks({"fig.png": blob, "ok.txt": b"fine"}, pattern) == ["fig.png"]


def test_identifying_files_are_dropped():
    assert rb.dropped("CITATION.cff")
    assert rb.dropped(".github/ISSUE_TEMPLATE/config.yml")
    assert not rb.dropped(".github/workflows/ci.yml")
    assert not rb.dropped("src/capsule_review/cli.py")


def test_rename_preserves_case():
    rename = ("capsule_review", "regcheck")
    assert rb.rename_path("src/capsule_review/cli.py", rename) == "src/regcheck/cli.py"
    assert rb.rename_path("Capsule_Review and CAPSULE_REVIEW", rename) == "Regcheck and REGCHECK"


def test_bundle_from_head_has_no_identifiers(tmp_path):
    out = tmp_path / "bundle.zip"
    assert rb.main(["--ref", "HEAD", "--out", str(out)]) == 0
    pattern = rb._identifier()
    with zipfile.ZipFile(out) as zf:
        names = zf.namelist()
        assert "code/REVIEW_BUNDLE.md" in names
        assert "code/CITATION.cff" not in names
        for name in names:
            assert not pattern.search(name.encode())
            assert not pattern.search(zf.read(name)), name
