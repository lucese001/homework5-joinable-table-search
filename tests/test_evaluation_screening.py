from src.evaluation.screening import screen_query


def ids(start, stop):
    return [f"c{i}" for i in range(start, stop)]


def test_overlapping_searches_do_not_meet_threshold_by_summing_lengths():
    result = screen_query({engine: ids(0, 200) for engine in ("lexical", "semantic", "hybrid")})
    assert result["distinct_available"] == 200
    assert result["deficit"] == 230
    assert result["reasons"] == ["insufficient_distinct_candidates"]


def test_threshold_and_expansion_exclude_top30_of_every_engine():
    # c35 is beyond lexical rank 30 but within semantic top 30.
    result = screen_query({"lexical": ids(0, 100), "semantic": ids(30, 130),
                           "hybrid": ids(60, 160), "kg": ids(100, 430)})
    assert result["eligible"]
    assert result["distinct_available"] == 430
    assert result["pool_target"] == 400
    assert "c35" in result["h0_ids"]
    assert "c35" not in result["expansion_available_ids"]
    assert len(result["h0_ids"]) == 90
    assert len(result["expansion_available_ids"]) == 340


def test_large_auxiliary_source_does_not_replace_short_engine():
    result = screen_query({"lexical": ids(0, 10), "semantic": ids(0, 9),
                           "hybrid": ids(0, 10), "clusters": ids(0, 500)})
    assert not result["eligible"]
    assert result["reasons"] == ["insufficient_engine_results:semantic"]


def test_duplicate_engine_ranking_is_invalid():
    result = screen_query({"lexical": ids(0, 430) + ["c0"],
                           "semantic": ids(0, 10), "hybrid": ids(0, 10)})
    assert result["reasons"] == ["duplicate_ranking_ids:lexical"]


def test_empty_input_is_rejected_with_full_deficit():
    result = screen_query({})
    assert not result["eligible"]
    assert result["deficit"] == 430


def test_429_candidates_still_fails():
    result = screen_query({engine: ids(0, 429) for engine in ("lexical", "semantic", "hybrid")})
    assert not result["eligible"]
    assert result["deficit"] == 1
