import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("torch")

from scripts.gut_position import crossings, reference, sign_flip  # noqa: E402


def test_crossings_match_brute_force():
    rng = np.random.default_rng(1)
    for _ in range(200):
        n = int(rng.integers(1, 9))
        logp = rng.normal(size=(n, 3))

        def value(a, b, logp=logp):
            return logp[:a, 0].sum() + logp[a:b, 1].sum() + logp[b:, 2].sum()

        best = max(value(a, b) for a in range(n + 1) for b in range(a, n + 1))
        a, b = crossings(logp)
        assert a <= b and value(a, b) == pytest.approx(best)


def test_reference_allows_missing_places_and_unknown_images():
    assert reference([0, 0, 1, 1, 2]) == (2, 4)
    assert reference([1, 1, 1]) == (0, 3)
    assert reference([0, -1, 1, 2]) in {(1, 3), (2, 3)}


def test_sign_flip_is_exact():
    assert sign_flip([1.0] * 6) == 1 / 64
    assert sign_flip([1.0] * 4 + [0.0] * 2) == 1 / 16
