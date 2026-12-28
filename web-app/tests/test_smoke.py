import pytest
from bs4 import BeautifulSoup


def test_root_redirects_to_canonical_language_homepage(client):
    # Smoke test: app is up and root route redirects to the preferred language home.
    response = client.get("/")

    assert response.status_code == 302
    assert response.headers["Location"] == "/zh/"


@pytest.mark.parametrize(
    ("path", "line"),
    [("/zh/", "最近 14 天暂无简报"), ("/en/", "No briefs in the last 14 days")],
)
def test_homepage_renders_daily_brief_report(client, path, line):
    response = client.get(path)
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert line in html
    # What home-refresh.js replaces while the page stays open.
    soup = BeautifulSoup(html, "html.parser")
    parts = [part["data-refresh"] for part in soup.select("[data-refresh]")]
    assert parts == ["greeting", "date", "brief"]


def test_homepage_static_assets_are_versioned(client):
    response = client.get("/zh/")
    html = response.get_data(as_text=True)

    assert "/static/css/style.css?v=" in html
    assert "/static/css/base.css?v=" in html
    assert "/static/site-nav.js?v=" in html
    assert "bootstrap" not in html.lower()


def test_favicon_links_let_browsers_prefer_the_theme_aware_svg(client):
    # Chromium picks an ICO that lists an exact 16x16 match over the SVG, and
    # only the SVG follows dark mode, so the ICO declares 32x32 alone.
    soup = BeautifulSoup(client.get("/zh/").get_data(as_text=True), "html.parser")
    icons = {
        link["href"].split("?")[0]: link for link in soup.select('link[rel="icon"]')
    }

    assert icons["/static/icon/moon.ico"]["sizes"] == "32x32"
    assert icons["/static/icon/moon.svg"]["type"] == "image/svg+xml"
    assert not icons["/static/icon/moon.svg"].has_attr("sizes")


@pytest.mark.parametrize(
    ("lang", "tagline", "terms"),
    [
        ("zh", "上海 AI 驾驶员，做开发和云运维。", ["首页", "简报", "笔记"]),
        (
            "en",
            "AI pilot in Shanghai, working on development and cloud operations.",
            ["Home", "Daily Brief", "Notes"],
        ),
    ],
)
def test_about_page_introduces_owner_and_site(client, lang, tagline, terms):
    response = client.get(f"/{lang}/about")
    soup = BeautifulSoup(response.get_data(as_text=True), "html.parser")

    assert response.status_code == 200
    assert soup.title.get_text(strip=True) == "About"
    assert soup.select_one("h1.about-name").get_text(strip=True) == (
        "陈翰杰 / Hanjie Chen"
    )
    assert soup.select_one(".about-tagline").get_text(strip=True) == tagline
    site_links = soup.select("a.about-site-term")
    assert [(link["href"], link.get_text(strip=True)) for link in site_links] == [
        (f"/{lang}/", terms[0]),
        (f"/{lang}/briefs", terms[1]),
        (f"/{lang}/notes", terms[2]),
    ]
    fact_links = [link["href"] for link in soup.select(".about-facts a")]
    assert fact_links == [
        "https://github.com/hanjie-chen/website",
        "https://github.com/hanjie-chen/daily-brief",
        "https://github.com/hanjie-chen/knowledge-base",
        "mailto:hanjie-chen@outlook.com",
    ]
    # The hiring page is gone: no avatar, cards, buttons or résumé.
    html = str(soup.select_one(".about-page-shell"))
    for removed in ("<img", "<button", "about-panel", "Resume", "Plain"):
        assert removed not in html
