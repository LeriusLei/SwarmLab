from swarmlab.compare import outcomes


def test_caps_do_not_peek_at_an_incomplete_wave():
    run = {
        "waves": [
            {
                "commit": 2_000_000,
                "rows": [{"id": 0, "solution": [15, ""]}, {"id": 1, "solution": [12, ""]}],
            },
            {"commit": 4_000_000, "rows": [{"id": 2, "solution": [10, ""]}]},
        ]
    }
    values = outcomes(run, [2, 2, 4], 10, [25, 50, 75, 100], [1, 2, 3, 4], 20)
    for key in [("evaluations_pct", 25), ("deadline_ms", 1)]:
        assert values[key]["objective"] is None and values[key]["spent"] == 0
    for key in [
        ("evaluations_pct", 50),
        ("evaluations_pct", 75),
        ("deadline_ms", 2),
        ("deadline_ms", 3),
    ]:
        assert values[key]["objective"] == 12
        assert values[key]["hit_target_ns"] == 2_000_000
        assert values[key]["censor_ns"] is None
    assert (
        values["deadline_ms", 4]["objective"] == values["evaluations_pct", 100]["objective"] == 10
    )


def test_right_censoring_for_a_missed_target():
    run = {"waves": [{"commit": 125, "rows": [{"id": 0, "solution": [14, ""]}]}]}
    x = outcomes(run, [4], 10, [100], [], 10)["evaluations_pct", 100]
    assert x["hit_target_ns"] is None and x["censor_ns"] == 125
