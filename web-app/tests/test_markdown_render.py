import pytest
from bs4 import BeautifulSoup

from notes.render import render_markdown


def _render(markdown_content: str, note_dir: str = "") -> str:
    return render_markdown(
        markdown_content, "/rendered-articles/test-category", note_dir
    )


def test_github_style_emoji_shortcodes_render_to_unicode():
    html = _render(":x: :heavy_check_mark:")

    assert "❌" in html
    assert "✔️" in html
    assert ":x:" not in html
    assert ":heavy_check_mark:" not in html


@pytest.mark.parametrize(
    ("line", "heading"),
    [
        ("## C#", "C#"),
        ("## C# ##", "C#"),
        ("## Notes ##  ", "Notes"),
        ("##Tight", "Tight"),
    ],
)
def test_headings_lose_only_closing_marks(line, heading):
    soup = BeautifulSoup(_render(f"before\n{line}\nafter"), "html.parser")

    assert soup.h2.get_text() == heading
    assert [p.get_text() for p in soup.select("p")] == ["before", "after"]


def test_unknown_emoji_shortcode_is_left_as_plain_text():
    html = _render(":not_a_real_emoji:")

    assert ":not_a_real_emoji:" in html


def test_fenced_code_keeps_raw_emoji_shortcode_text():
    html = _render("```text\n:x:\n```")

    assert ":x:" in html
    assert "❌" not in html


def test_fenced_code_highlights_only_labeled_languages():
    output = "Note: You didn't use the -out option, so Terraform can't guarantee"
    unlabeled = _render(f"```\n{output}\n```")
    labeled = _render("```python\ndef f():\n    return 'x'\n```")

    # Without a label the block is plain text, with no guessed token spans.
    assert f"<code>{output}\n</code>" in unlabeled
    assert '<span class="k">def</span>' in labeled
    # No line-number gutter in either case.
    assert "linenos" not in unlabeled + labeled


def test_links_to_other_notes_become_relative_page_links():
    html = _render(
        "[server](./server-guide.md) [vm](../../azure/vm.md#size)"
        " [root](/tools/git/commands.md) [outside](../../../../x.md)"
        " [site](https://example.com/a.md) [section](#setup)"
        " [spaced](../a%20b/关于.md)",
        note_dir="devops/linux/ssh",
    )

    assert 'href="server-guide"' in html
    assert 'href="../../azure/vm#size"' in html
    assert 'href="../../../tools/git/commands"' in html
    assert 'href="../a%20b/%E5%85%B3%E4%BA%8E"' in html
    # A path that leaves the knowledge base is no note.
    assert 'href="../../../../x.md"' in html
    assert 'href="https://example.com/a.md"' in html
    assert 'href="#setup"' in html


def test_latex_delimiters_render_as_math_placeholders():
    html = _render(
        r"Inline dollar math: $\times$"
        "\n\n"
        r"Inline paren math: \(x^2\)"
        "\n\n"
        "$$\n"
        r"\sum_{i=1}^{n} i"
        "\n$$\n\n"
        r"\[\int_0^1 x\,dx\]",
    )

    assert '<span class="arithmatex">\\(\\times\\)</span>' in html
    assert '<span class="arithmatex">\\(x^2\\)</span>' in html
    assert '<div class="arithmatex">\\[' in html
    assert "\\sum_{i=1}^{n} i" in html
    assert "\\]</div>" in html
    assert '<div class="arithmatex">\\[\\int_0^1 x\\,dx\\]</div>' in html


def test_code_block_at_the_list_text_column_stays_in_its_item():
    html = _render(
        "1. first:\n   ```bash\n   # one\n   a\n\n   # two\n   b\n   ```\n2. second\n",
    )
    soup = BeautifulSoup(html, "html.parser")

    items = soup.select("ol > li")
    assert len(soup.find_all("ol")) == 1
    assert len(items) == 2
    # The code keeps its own lines, without the list's indentation.
    assert items[0].select_one(".codehilite code").text == "# one\na\n\n# two\nb\n"
    assert soup.select("p .codehilite") == []
    assert "```" not in html


def test_text_after_a_nested_code_block_stays_in_the_item():
    html = _render("- item\n\n  ```yaml\n  a:\n    - b\n  ```\n\n  after\n\nout\n")
    soup = BeautifulSoup(html, "html.parser")

    assert soup.select_one("li .codehilite code").text == "a:\n  - b\n"
    assert [p.text for p in soup.select("li > p")] == ["item", "after"]
    assert soup.find("p", string="out").find_parent("li") is None


@pytest.mark.parametrize("gap", ["", ">\n"])
def test_code_block_in_a_quote_keeps_its_lines(gap):
    html = _render(
        f"> before\n{gap}> ```shell\n> $ a\n> b\n> ```\n{gap}> after\n",
    )
    quote = BeautifulSoup(html, "html.parser").blockquote

    assert quote.select_one(".codehilite code").text == "$ a\nb\n"
    assert [p.text for p in quote.find_all("p")] == ["before", "after"]


@pytest.mark.parametrize("marker", ["[!note]", "[!TIP]", "[!important]", "[!warning] "])
@pytest.mark.parametrize("gap", ["", ">\n"])
def test_alert_renders_as_a_plain_quote(marker, gap):
    body = "> text\n>\n> - item\n>\n> ```shell\n> a\n> ```\n"

    alert = _render(f"> {marker}\n{gap}{body}\nout\n")

    assert alert == _render(f"{body}\nout\n")


def test_alert_marker_in_text_or_code_is_kept():
    html = _render("> see [!note] here\n\n```\n> [!note]\n```\n")
    soup = BeautifulSoup(html, "html.parser")

    assert soup.blockquote.p.text == "see [!note] here"
    assert soup.code.text == "> [!note]\n"


@pytest.mark.parametrize("indent", [2, 4])
def test_nested_bullets_follow_the_text_column(indent):
    html = _render(f"- a\n{' ' * indent}- b\n- c\n")
    soup = BeautifulSoup(html, "html.parser")

    assert [li.text.strip() for li in soup.select("li li")] == ["b"]
    assert len(soup.select("li")) == 3


def test_unindented_line_continues_a_list_paragraph():
    html = _render("- a\nstill a\n\nout\n")
    soup = BeautifulSoup(html, "html.parser")

    assert soup.li.text == "a\nstill a"
    assert soup.p.text == "out"


def test_list_like_text_in_code_is_left_alone():
    code = "- a\n  - b\n\n1. c\n   d\n"
    html = _render(f"```\n{code}```\n")

    assert BeautifulSoup(html, "html.parser").code.text == code


@pytest.mark.parametrize(
    ("markdown", "tag"), [("why:\n1. a\n2. b\n", "ol"), ("why:\n- a\n- b\n", "ul")]
)
def test_list_starts_right_under_a_paragraph(markdown, tag):
    soup = BeautifulSoup(_render(markdown), "html.parser")

    assert soup.p.text == "why:"
    assert [li.text for li in soup.select(f"{tag} > li")] == ["a", "b"]


def test_list_starts_right_under_a_paragraph_in_an_item_or_quote():
    html = _render("- a\n\n  why:\n  - b\n    - c\n\n> why:\n> - d\n")
    soup = BeautifulSoup(html, "html.parser")

    assert [p.text for p in soup.select("li > p")] == ["a", "why:"]
    assert [li.contents[0].strip() for li in soup.select("li li")] == ["b", "c"]
    assert soup.select_one("blockquote > p").text == "why:"
    assert soup.select_one("blockquote > ul > li").text == "d"


@pytest.mark.parametrize("line", ["2026. was a year", "-5 degrees", "- "])
def test_wrapped_text_that_resembles_an_item_starts_no_list(line):
    soup = BeautifulSoup(_render(f"text\n{line}\n"), "html.parser")

    assert soup.find(["ol", "ul"]) is None


def test_wrapped_item_text_keeps_the_list_tight():
    soup = BeautifulSoup(_render("- a\n  more\n- b\n"), "html.parser")

    assert len(soup.select("ul > li")) == 2
    assert soup.find("p") is None


@pytest.mark.parametrize(("start", "end"), [("$$", "$$"), ("\\[", "\\]")])
def test_formula_lines_that_begin_with_a_sign_stay_in_the_formula(start, end):
    html = _render(f"{start}\na\n- b\n+ c\n{end}\n\nwhy:\n- d\n")
    soup = BeautifulSoup(html, "html.parser")

    assert soup.select_one("div.arithmatex").text == "\\[\na\n- b\n+ c\n\\]"
    assert [li.text for li in soup.select("li")] == ["d"]


def test_list_right_under_a_quote_stands_outside_it():
    soup = BeautifulSoup(_render("> quote\n- a\n"), "html.parser")

    assert soup.li.text == "a"
    assert soup.li.find_parent("blockquote") is None


def test_only_longer_table_cells_outside_the_first_column_are_marked():
    html = _render(
        "| 服务器数量以及规模大小 | 说明 |\n"
        "|---|---|\n"
        "| 服务器数量以及规模大小 | 强烈推荐 |\n"
        "| `eth0` | 匹配从接口 `eth0` 进来的包 |\n"
        "| b | iptables |\n"
        "| c | Standard_B2s, Standard_B4ms |\n",
    )
    soup = BeautifulSoup(html, "html.parser")

    assert [cell.get_text() for cell in soup.select(".is-long")] == [
        "匹配从接口 eth0 进来的包",
        "Standard_B2s, Standard_B4ms",
    ]


@pytest.mark.parametrize(
    "note_dir,link,page",
    [
        ("a", "../a.md", "../a"),
        ("a/x", "../../a.md", "../../a"),
        ("a/x", "../x.md", "../x"),
        ("a", "x/c.md", "x/c"),
        ("", "a.md", "a"),
    ],
)
def test_links_reach_a_note_named_like_a_folder(note_dir, link, page):
    assert f'href="{page}"' in _render(f"[note]({link})", note_dir)
