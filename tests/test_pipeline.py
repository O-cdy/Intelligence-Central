from news_board import pipeline


def test_enabled_steps_are_registered_in_contract_order():
    names = [step.name for step in pipeline.registered_steps()]
    assert names == [
        "ingest",
        "rule_tags",
        "fetch_body",
        "score",
        "translate",
        "open_lede",
        "render",
        "outlet",
        "merge",
    ]
    assert pipeline.enabled_step_names() == (
        "ingest",
        "rule_tags",
        "fetch_body",
        "score",
        "translate",
        "open_lede",
        "render",
        "outlet",
    )
    merge = [step for step in pipeline.registered_steps() if step.name == "merge"][0]
    assert merge.enabled is False


def test_duplicate_registration_is_ignored():
    before = pipeline.registered_steps()
    pipeline.register("ingest", enabled=False)
    pipeline.register("merge", enabled=True)
    pipeline.register("", enabled=True)
    assert pipeline.registered_steps() == before
