from bs4 import BeautifulSoup

import note_views


def _outline(html):
    _, toc_items = note_views.build_note_toc(html)
    return [
        (item["text"], item["level"], [child["text"] for child in item["children"]])
        for item in toc_items
    ]


def test_build_note_toc_assigns_ids_and_extracts_outline():
    html = "<h2>Intro</h2><p>Text</p><h3>Setup</h3><h3>Setup</h3>"

    _, toc_items = note_views.build_note_toc(html)

    assert toc_items == [
        {
            "id": "intro",
            "text": "Intro",
            "level": 1,
            "children": [
                {"id": "setup", "text": "Setup", "level": 2, "children": []},
                {"id": "setup-2", "text": "Setup", "level": 2, "children": []},
            ],
        }
    ]


def test_build_note_toc_leaves_deeper_headings_out_but_linkable():
    html = "<h2>Intro</h2><h3>Setup</h3><h4>中文 标题</h4><h5>Detail</h5>"

    updated_html, _ = note_views.build_note_toc(html)

    assert _outline(html) == [("Intro", 1, ["Setup"])]
    soup = BeautifulSoup(updated_html, "html.parser")
    assert soup.h4["id"] == "中文-标题"
    assert soup.h5["id"] == "detail"


def test_build_note_toc_lists_the_two_highest_levels_a_note_uses():
    assert _outline("<h3>Setup</h3><h4>Commands</h4><h5>Flags</h5>") == [
        ("Setup", 1, ["Commands"])
    ]
    assert _outline("<h2>Intro</h2><h4>Commands</h4>") == [("Intro", 1, ["Commands"])]
    assert _outline("<h4>Only</h4><h4>Level</h4>") == [
        ("Only", 1, []),
        ("Level", 1, []),
    ]
    assert _outline("<p>No headings</p>") == []


def test_build_note_toc_keeps_subheadings_before_the_first_section():
    assert _outline("<h3>Before</h3><h2>Intro</h2><h3>Setup</h3>") == [
        ("Before", 2, []),
        ("Intro", 1, ["Setup"]),
    ]
