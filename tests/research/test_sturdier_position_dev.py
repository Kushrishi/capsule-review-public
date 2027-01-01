import importlib.util
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
Image = pytest.importorskip("PIL.Image")

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("sturdier_position_dev", ROOT / "scripts/sturdier_position_dev.py")
dev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dev)


def picture():
    return Image.fromarray(np.random.default_rng(1).integers(60, 200, (256, 256, 3)).astype(np.uint8))


@pytest.mark.parametrize("how", dev.UNSEEN)
def test_an_unseen_change_repeats_exactly_and_grows_with_its_level(how):
    im, levels = picture(), dev.LEVELS[how]
    a = [np.asarray(dev.changed(im, how, v, 7), float) for v in (levels[0], levels[0], levels[-1])]
    assert (a[0] == a[1]).all()
    assert 0 < np.abs(a[0] - np.asarray(im)).mean() < np.abs(a[2] - np.asarray(im)).mean()


def test_related_changes_are_the_27_december_versions():
    from adaptive_cutoff_dev import shifted
    for how in dev.RELATED:
        assert (np.asarray(dev.changed(picture(), how, None, 1)) == np.asarray(shifted(picture(), how))).all()


def test_tensor_matches_the_published_preparation():
    from adaptive_cutoff_dev import prepared
    import io
    buf = io.BytesIO()
    picture().save(buf, "PNG")
    assert np.allclose(dev.tensor(dev.small(picture())), prepared(buf.getvalue(), "original"), atol=1e-5)


def exam(good: bool):
    y = np.array([0] * 30 + [1] * 50 + [2] * 40)
    seen = y if good else np.array([0] * 30 + [1] * 20 + [2] * 70)
    return y, 8. * np.eye(3)[seen]


def table(wrong):
    """wrong[model][condition] = how many of 100 exams go wrong."""
    exams = []
    for i in range(100):
        d = {"section": exam(True)[0]}
        for m in dev.MODELS:
            for c in dev.CONDITIONS:
                d[f"{m}__{c}"] = exam(i >= wrong(m, c))[1]
        exams.append(d)
    return {m: {c: dev.measure(exams, m, c) for c in dev.CONDITIONS} for m in dev.MODELS}


def test_marks_pass_a_sturdy_model_and_fail_one_that_loses_normal_images():
    def wrong(m, c):
        if c == "original":
            return 5
        return 15 if m.startswith("sturdy") else 50
    assert dev.marks(table(wrong), "sturdy17")["passes"]
    worse = dev.marks(table(lambda m, c: 12 if (m, c) == ("sturdy17", "original") else wrong(m, c)), "sturdy17")
    assert not worse["C_normal"] and not worse["passes"]


def test_marks_fail_when_only_the_trained_kind_or_only_more_training_helps():
    soft_only = dev.marks(table(lambda m, c: 15 if m == "sturdy17" and c == "soft" else 5 if c == "original" else 50), "sturdy17")
    assert soft_only["A_soft"] and not soft_only["B_unseen"]
    both = dev.marks(table(lambda m, c: 5 if c == "original" else 50 if m == "final60" else 15), "sturdy17")
    assert both["A_soft"] and both["B_unseen"] and not both["E_not_just_more_training"]


def test_marks_cannot_pass_when_the_published_model_was_never_hurt():
    unhurt = dev.marks(table(lambda m, c: 50 if c == "soft" and not m.startswith("sturdy") else 5), "sturdy17")
    assert unhurt["unseen_damaged"] == [] and not unhurt["B_unseen"]
