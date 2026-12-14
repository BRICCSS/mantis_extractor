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


def test_agreement_labels_candidates_simstring_drops_at_the_threshold() -> None:
    # D12 item 4: QuickUMLS's SimString drops candidates whose retrieval Jaccard (trigrams
    # without marks, repeats counted) equals the threshold. 18 of 19 trigrams shared: 18 / 20.
    from agreement_umls import label, simstring_drops  # noqa: PLC0415

    text, term = "amber (whorl) spindlx", "amber (whorl) spindle"
    assert simstring_drops(text, term, 0.9)
    assert not simstring_drops(text, term, 0.8)
    assert simstring_drops("oakridgeoak", "oakridgeoaks", 0.9)  # 9 of 10
    assert not simstring_drops("oakridgeoak", "oakridgeoak", 0.9)

    a = dict(start=0, end=21, cui="C9000001", similarity=1.0, preferred=0, term=text)
    # The reported similarity is rescored on trigram sets, so it needn't equal the threshold.
    kept = a | {"cui": "C9000002", "similarity": 0.947, "term": term}
    event = {"kind": "cui-set", "span": [0, 21]}
    assert label(event, text, "all", [[a]], [[a, kept]], threshold=0.9) == "threshold"
    assert label(event, text, "all", [[a]], [[a, kept]], threshold=0.8) == "unexplained"
    other = kept | {"term": "amber (whorl) spin"}
    assert label(event, text, "all", [[a]], [[a, other]], threshold=0.9) == "unexplained"
    assert label(event, text, "all", [[a, kept]], [[a]], threshold=0.9) == "unexplained"


def test_threshold_label_leaves_determiners_out_of_the_span() -> None:
    # Reference §5a: the span's text leaves out DET tokens. "amber the whorl" is queried as
    # "amber whorl", which shares 9 of 10 trigrams with "amber whorls".
    from agreement_umls import label, simstring_drops, span_texts  # noqa: PLC0415

    text, term = "amber the whorl", "amber whorls"
    assert span_texts(text) == [text, "amber whorl"]
    assert simstring_drops("amber whorl", term, 0.9)
    assert not simstring_drops(text, term, 0.9)
    a = dict(start=0, end=15, cui="C9000003", similarity=0.9, preferred=0, term=term)
    event = {"kind": "rust-only", "span": [0, 15]}
    assert label(event, text, "all", [], [[a]], threshold=0.9) == "threshold"
