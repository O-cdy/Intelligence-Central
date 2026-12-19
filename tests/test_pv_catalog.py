"""PV score prompt and the single-leaf topic catalog."""

from news_board.analyze import AnalyzeError, require_single_leaf, stage_instruction
from news_board.store import connect, get_goal, init_db, topic_ids_for_goal
from news_board.store.goals import sync_pv_catalog
from news_board.store.indicators import save_indicator
from news_board.topics import load_pv_goal, load_pv_topics

LEAVES = {
    "pv_subsidy_policy",
    "pv_tariff_settlement",
    "pv_power_price",
    "pv_grid",
    "pv_certification",
    "pv_safety",
    "pv_energy_plan",
    "pv_trade",
    "pv_installations",
    "pv_load_growth",
    "pv_offgrid",
    "pv_project",
    "pv_product_channel",
    "pv_business",
    "pv_capacity_build",
    "pv_chain_price",
    "pv_research",
    "pv_dispatch",
    "pv_company",
    "pv_other",
}
RETIRED = {
    "pv_subsidy",
    "pv_tariff",
    "pv_settlement",
    "pv_vpp",
    "pv_capacity",
    "pv_standard",
    "pv_product",
    "pv_load",
    "pv_backup",
}


def test_pv_files_keep_score_bands_and_twenty_leaves():
    prompt = load_pv_goal()["score_prompt"]
    assert "60 到 100" in prompt
    assert "打 60" in prompt
    assert "20 到 40" in prompt
    assert "打 20" in prompt
    assert "冲突优先级" in prompt
    assert "易混对照" in prompt
    assert "只输出类别名称" not in prompt
    assert "可以多选" not in prompt
    payload = load_pv_topics()
    children = payload["topics"][0]["children"]
    assert {row["id"] for row in children} == LEAVES
    assert set(payload["retire"]) == RETIRED
    assert "pv_grid" in LEAVES and "pv_business" in LEAVES


def test_only_the_one_class_option_replaces_the_shared_sentence():
    shared = stage_instruction("评分", "score", [{"id": "outage", "name": "停电", "definition": "断电"}])
    single = stage_instruction(
        "评分",
        "score",
        [{"id": "pv_grid", "name": "并网接入", "definition": "接入"}],
        topic_choice="one",
    )
    assert "可以一个都不选，也可以多选" in shared
    assert "恰好一个" not in shared
    assert "最具体的编号恰好一个" in single
    assert "可以一个都不选，也可以多选" not in single
    assert "score" in single and "reason" in single and "topics" in single


def test_one_leaf_rejects_zero_or_many():
    allowed = LEAVES | {"pv"}
    assert require_single_leaf(["pv", "pv_grid"], allowed, parent="pv") == ["pv_grid"]
    for bad in ([], ["pv"], ["pv_grid", "pv_trade"], ["pv_subsidy"]):
        try:
            require_single_leaf(bad, allowed, parent="pv")
        except AnalyzeError:
            continue
        raise AssertionError(bad)


def test_sync_rewrites_the_prompt_and_leaves_readings(tmp_path):
    conn = connect(tmp_path / "board.sqlite")
    init_db(conn)
    before = get_goal(conn, "pv")
    save_indicator(
        conn,
        {
            "id": "pv_subsidy",
            "vocabulary": "topic",
            "name": "补贴激励",
            "definition": "旧类",
            "parent_id": "pv",
            "terms": ["subsidy"],
            "status": "active",
        },
    )
    conn.execute("UPDATE goals SET score_prompt = ? WHERE id = ?", ("旧提示", "pv"))
    conn.commit()
    readings = conn.execute("SELECT COUNT(*) AS n FROM goal_readings").fetchone()["n"]
    sync_pv_catalog(conn)
    after = get_goal(conn, "pv")
    assert after["score_prompt"] == load_pv_goal()["score_prompt"]
    assert after["feed_ids"] == before["feed_ids"]
    assert after["enabled"] == before["enabled"]
    assert after["qualify_terms"] == before["qualify_terms"]
    leaves = [topic_id for topic_id in topic_ids_for_goal(conn, after) if topic_id != "pv"]
    assert set(leaves) == LEAVES
    retired = conn.execute("SELECT status, name FROM indicators WHERE id = ?", ("pv_subsidy",)).fetchone()
    assert retired["status"] == "retired"
    assert retired["name"] == "补贴激励"
    assert conn.execute("SELECT COUNT(*) AS n FROM goal_readings").fetchone()["n"] == readings
    conn.close()
