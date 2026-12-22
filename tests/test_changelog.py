from news_board.changelog import parse_changelog


def test_single_paragraph_release_does_not_duplicate_title_into_body():
    text = """# 更新日志

## 2026-12-22 · 更新

看板顶栏对齐共用顶栏。
"""
    rows = parse_changelog(text)
    assert len(rows) == 1
    assert rows[0]["title"] == "看板顶栏对齐共用顶栏。"
    assert rows[0]["body"] == []


def test_title_and_following_paragraphs_stay_split():
    text = """# 更新日志

## 2026-12-21 18:20 · 更新

阅读页改用统一顶栏日志按钮

阅读页顶栏改为图标按钮。
"""
    rows = parse_changelog(text)
    assert rows[0]["title"] == "阅读页改用统一顶栏日志按钮"
    assert rows[0]["body"] == ["阅读页顶栏改为图标按钮。"]
