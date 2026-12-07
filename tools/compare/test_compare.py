"""Check report arithmetic on cases where the real corpus has zero score differences."""

from compare import Metrics, compare_document


def test_multiplicity_order_and_weighted_error() -> None:
    a = dict(start=0, end=4, cui="C9000001", similarity=1.0, preferred=0)
    b = a | {"cui": "C9000002"}
    c = a | {"start": 6, "end": 8}
    left = [[a, b], [a, b], [c]]
    right = [[b, a | {"similarity": 0.5}]]
    metrics, events = compare_document(left, right)
    assert (metrics.quick_groups, metrics.rust_groups, metrics.equal_groups) == (3, 1, 1)
    assert (metrics.quick_only_spans, metrics.within_group_order) == (1, 1)
    assert (
        metrics.common_pairs,
        metrics.absolute_error_max,
        metrics.report()["absolute_error_mean"],
    ) == (2, 0.5, 0.25)
    assert {event["kind"] for event in events} == {
        "quick-only",
        "group-count",
        "entry-order",
        "entry-fields",
    }
    exact, _ = compare_document([[a]], [[a]])
    total = Metrics()
    total.add(metrics)
    total.add(exact)
    assert total.report()["absolute_error_mean"] == 0.5 / 3


def test_disjoint_cuis_on_shared_span() -> None:
    a = dict(start=1, end=3, cui="C9000001", similarity=1.0, preferred=0)
    metrics, events = compare_document([[a]], [[a | {"cui": "C9000002"}]])
    assert (metrics.shared_spans, metrics.different_cui_sets) == (1, 1)
    assert metrics.equal_groups == 0
    assert metrics.report()["absolute_error_mean"] is None
    assert metrics.report()["absolute_error_max"] is None
    assert [event["kind"] for event in events] == ["cui-set"]
