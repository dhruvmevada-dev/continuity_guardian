import pytest

from core.frame_alignment import align_timestamps


def times(alignment):
    return [(p.ref_sec, p.comp_sec) for p in alignment.pairs]


def test_same_length_pairs_equal_timestamps():
    assert times(align_timestamps(6, 6, 2)) == [(0, 0), (2, 2), (4, 4)]


def test_longer_comparison_does_not_reuse_last_reference_frame():
    result = align_timestamps(4, 10, 2)
    assert times(result) == [(0, 0), (2, 2)]
    assert result.unmatched_comp_sec == 6


def test_longer_reference_stops_at_end_of_comparison():
    assert times(align_timestamps(10, 3, 2)) == [(0, 0), (2, 2)]


def test_positive_offset_means_action_is_later_in_comparison():
    result = align_timestamps(6, 7.5, 2, offset_sec=1.5)
    assert times(result) == [(0, 1.5), (2, 3.5), (4, 5.5)]
    assert result.unmatched_comp_sec == 1.5


def test_negative_offset_starts_inside_reference():
    assert times(align_timestamps(6, 5, 2, offset_sec=-1)) == [(1, 0), (3, 2), (5, 4)]


def test_offset_beyond_clip_gives_no_pairs():
    assert times(align_timestamps(5, 5, 1, offset_sec=8)) == []


def test_long_clip_has_no_floating_point_drift():
    pairs = align_timestamps(3600, 3600, 0.1).pairs
    assert len(pairs) == 36000
    assert pairs[-1].ref_sec == 3599.9


def test_interval_must_be_positive():
    with pytest.raises(ValueError):
        align_timestamps(5, 5, 0)
