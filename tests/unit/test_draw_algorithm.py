from collections import Counter

import pytest

from app.services import draw_algorithm as d


def test_select_is_deterministic_for_seed_and_unique():
    ids = list(range(1, 1001))
    seed = d.generate_seed()
    first = d.select_winners(ids, 10, seed)
    assert first == d.select_winners(list(reversed(ids)), 10, seed)  # order-independent snapshot
    assert len(set(first)) == 10
    assert set(first) <= set(ids)


def test_only_candidates_can_win():
    eligible = [5, 17, 99]
    for _ in range(200):
        assert set(d.select_winners(eligible, 2, d.generate_seed())) <= set(eligible)


def test_all_selected_when_k_equals_pool():
    assert sorted(d.select_winners([3, 1, 2], 3, d.generate_seed())) == [1, 2, 3]


def test_errors():
    with pytest.raises(d.DrawError):
        d.select_winners([1, 2], 3, d.generate_seed())
    with pytest.raises(d.DrawError):
        d.select_winners([1, 2], 0, d.generate_seed())
    with pytest.raises(d.DrawError):
        d.select_winners([1, 2], 1, "nothex")


def test_verify_detects_tampering():
    ids = list(range(100))
    seed = d.generate_seed()
    winners = d.select_winners(ids, 3, seed)
    assert d.verify_selection(ids, 3, seed, winners)
    assert not d.verify_selection(ids, 3, seed, [winners[0], winners[1], (winners[2] + 1) % 100])


def test_snapshot_hash_stable():
    assert d.snapshot_hash([3, 1, 2]) == d.snapshot_hash([1, 2, 3, 3])
    assert d.snapshot_hash([1, 2]) != d.snapshot_hash([1, 2, 3])


def test_distribution_is_roughly_uniform():
    counts = Counter(d.select_winners(list(range(10)), 1, d.generate_seed())[0] for _ in range(20000))
    # each id expected ~2000; a biased implementation would fall far outside this band
    assert all(1700 < counts[i] < 2300 for i in range(10)), counts
