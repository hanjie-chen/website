from datetime import datetime
from html import unescape

import pytest
from bs4 import BeautifulSoup

import app as app_module
from daily_briefs import BRIEF_TIMEZONE
from i18n import get_language_from_header


def test_root_redirect_prefers_cookie_over_accept_language(client):
    client.set_cookie("preferred_language", "en")
    response = client.get(
        "/",
        headers={
            "Accept-Language": "zh-CN,zh;q=0.9",
        },
    )

    assert response.status_code == 302
    assert response.headers["Location"] == "/en/"


def test_root_redirect_uses_accept_language_when_cookie_missing(client):
    response = client.get(
        "/",
        headers={
            "Accept-Language": "en-US,en;q=0.9,zh;q=0.8",
        },
    )

    assert response.status_code == 302
    assert response.headers["Location"] == "/en/"


def test_root_redirect_falls_back_to_default_language_for_invalid_cookie_and_unsupported_header(
    client,
):
    client.set_cookie("preferred_language", "fr")
    response = client.get(
        "/",
        headers={
            "Accept-Language": "fr-FR,fr;q=0.9",
        },
    )

    assert response.status_code == 302
    assert response.headers["Location"] == "/zh/"


@pytest.mark.parametrize("path", ["/en-US", "/english", "/zh-Hant"])
def test_homepage_rejects_non_canonical_language_paths(client, path):
    response = client.get(path)

    assert response.status_code == 404


@pytest.mark.parametrize("path", ["/zh/", "/en/"])
def test_homepage_accepts_canonical_language_paths(client, path):
    response = client.get(path)

    assert response.status_code == 200


@pytest.mark.parametrize("path", ["/zh/", "/en/"])
def test_homepage_is_a_console_without_landing_page_sections(client, path):
    response = client.get(path)
    html = response.get_data(as_text=True)
    soup = BeautifulSoup(html, "html.parser")

    assert response.status_code == 200
    assert soup.select_one("h1.home-greeting") is not None
    # One report, headed by the system's own sentence rather than a section label.
    assert [heading["id"] for heading in soup.select("main h2")] == [
        "home-brief-heading"
    ]
    for removed in (
        "Build, Learn, Document.",
        "PERSONAL SITE / KNOWLEDGE BASE",
        "What you&#39;ll find here",
        "Current Focus",
        "Why This Site Exists",
        "head_avatar_problem.png",
    ):
        assert removed not in html


@pytest.mark.parametrize(
    ("path", "expected_location"),
    [
        ("/zh", "/zh/"),
        ("/en", "/en/"),
    ],
)
def test_homepage_redirects_canonical_language_paths_without_trailing_slash(
    client, path, expected_location
):
    response = client.get(path)

    assert response.status_code == 302
    assert response.headers["Location"] == expected_location


def test_homepage_links_stay_in_current_language_namespace(client):
    response = client.get("/en/")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert 'href="/en/"' in body
    assert 'href="/en/notes"' in body
    assert 'href="/en/briefs"' in body
    assert 'href="/en/about"' in body


def test_about_page_links_stay_in_current_language_namespace(client):
    response = client.get("/en/about")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    assert 'href="/en/about"' in body
    assert 'href="/en/"' in body
    assert 'href="/en/notes"' in body
    assert 'href="/en/briefs"' in body


def test_shared_topbar_uses_fixed_brand_and_english_nav_on_chinese_homepage(client):
    response = client.get("/zh/")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    brand = BeautifulSoup(body, "html.parser").select_one("a.site-nav-brand")
    assert brand["href"] == "/zh/"
    assert brand.select_one(".site-nav-brand-mark")["aria-hidden"] == "true"
    assert brand.get_text(strip=True) == "hanjie site"
    assert ">Home<" not in body
    assert ">Notes<" in body
    assert ">Brief<" in body
    assert ">About<" in body
    assert "欢迎来到我的个人网站" not in body
    assert "🏡" not in body


def test_homepage_marks_no_nav_link_active_and_labels_mobile_menu(client):
    response = client.get("/zh/")
    soup = BeautifulSoup(response.get_data(as_text=True), "html.parser")

    assert response.status_code == 200
    assert soup.select("a.site-nav-link.is-active") == []
    assert soup.select_one("#site-nav-toggle").get_text(strip=True) == "Menu"


def test_about_page_marks_about_link_active(client):
    response = client.get("/en/about")
    body = response.get_data(as_text=True)

    assert response.status_code == 200
    links = BeautifulSoup(body, "html.parser").select("a.site-nav-link.is-active")
    assert len(links) == 2
    assert all(
        link["href"] == "/en/about" and link["aria-current"] == "page" for link in links
    )
    assert all(link.get_text(strip=True) == "About" for link in links)


@pytest.mark.parametrize("path", ["/zh/", "/en/about"])
def test_pages_render_without_footer(client, path):
    response = client.get(path)
    html = unescape(response.get_data(as_text=True))

    assert response.status_code == 200
    assert "<footer" not in html
    assert "©" not in html


def test_legacy_about_route_returns_404(client):
    response = client.get("/about")

    assert response.status_code == 404


def test_accept_language_prefers_higher_q_value():
    assert get_language_from_header("zh-CN;q=0.4,en-US;q=0.9") == "en"


def test_homepage_sets_dynamic_html_lang_attribute(client):
    response = client.get("/zh/")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert '<html lang="zh-CN">' in html


def test_homepage_puts_language_switcher_in_settings_after_navigation(client):
    response = client.get("/en/")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert '<div class="site-nav-identity">' in html
    assert (
        '<a href="/set-language/zh?next=/zh/" class="site-language-option">中</a>'
        in html
    )
    assert 'class="site-language-option is-active"' in html
    assert ">EN</span>" in html
    assert (
        html.index('class="site-nav-brand"')
        < html.index('class="site-nav-list site-nav-menu"')
        < html.index('<details class="site-settings"')
        < html.index('class="site-language-switcher"')
    )


def test_chinese_homepage_marks_current_language_in_switcher(client):
    response = client.get("/zh/")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert 'class="site-language-option is-active"' in html
    assert ">中</span>" in html
    assert (
        '<a href="/set-language/en?next=/en/" class="site-language-option">EN</a>'
        in html
    )


def test_set_language_redirects_and_persists_cookie(client):
    response = client.get("/set-language/zh?next=/zh/about", follow_redirects=False)

    assert response.status_code == 302
    assert response.headers["Location"] == "/zh/about"
    assert "preferred_language=zh" in response.headers["Set-Cookie"]


def test_set_language_rejects_external_redirect_targets(client):
    response = client.get(
        "/set-language/en?next=https://evil.example/phish",
        follow_redirects=False,
    )

    assert response.status_code == 302
    assert response.headers["Location"] == "/en/"
    assert "preferred_language=en" in response.headers["Set-Cookie"]


def test_set_language_rejects_protocol_relative_redirect_targets(client):
    response = client.get("/set-language/en?next=//evil.example/phish")

    assert response.status_code == 302
    assert response.headers["Location"] == "/en/"


@pytest.mark.parametrize(
    ("path", "lang", "heading", "home_link"),
    [
        ("/en/missing-page", "en", "Nothing here", "Back home →"),
        ("/zh/missing-page", "zh", "这里什么都没有", "回到首页 →"),
        # An unsupported prefix still matches a route, but falls back to zh.
        ("/xx/notes", "zh", "这里什么都没有", "回到首页 →"),
        ("/missing-page", "zh", "这里什么都没有", "回到首页 →"),
    ],
)
def test_404_page_renders_in_site_shell(client, path, lang, heading, home_link):
    response = client.get(path)
    soup = BeautifulSoup(response.get_data(as_text=True), "html.parser")

    assert response.status_code == 404
    assert soup.select_one('meta[name="viewport"]') is not None
    assert soup.title.get_text(strip=True).startswith("404 · ")
    assert soup.select_one("a.site-nav-brand")["href"] == f"/{lang}/"
    assert soup.select_one(".site-nav-link.is-active") is None
    assert soup.select_one("h1.error-heading").get_text(strip=True) == heading
    link = soup.select_one("a.error-home-link")
    assert (link["href"], link.get_text(strip=True)) == (f"/{lang}/", home_link)
    assert soup.select_one(".error-launch").get_text(strip=True) == "原神！启动！"


@pytest.mark.parametrize(
    ("hour", "minute", "zh_greeting", "en_greeting"),
    [
        (4, 59, "晚上好", "Good evening"),
        (5, 0, "早上好", "Good morning"),
        (11, 59, "早上好", "Good morning"),
        (12, 0, "下午好", "Good afternoon"),
        (17, 59, "下午好", "Good afternoon"),
        (18, 0, "晚上好", "Good evening"),
    ],
)
def test_console_greeting_follows_time_of_day(hour, minute, zh_greeting, en_greeting):
    now = datetime(2026, 10, 5, hour, minute, tzinfo=BRIEF_TIMEZONE)

    assert app_module._console_greeting(now, "zh")["text"] == zh_greeting
    assert app_module._console_greeting(now, "en")["text"] == en_greeting


@pytest.mark.parametrize(
    ("path", "expected", "owner_name"),
    [
        ("/zh/", "下午好 10月5日 星期一", "，hanjie"),
        ("/en/", "Good afternoon Mon, Oct 5", ", hanjie"),
    ],
)
def test_homepage_opens_with_greeting_and_date(
    client, monkeypatch, path, expected, owner_name
):
    monkeypatch.setattr(
        app_module,
        "_console_now",
        lambda: datetime(2026, 10, 5, 14, 30, tzinfo=BRIEF_TIMEZONE),
    )
    soup = BeautifulSoup(client.get(path).get_data(as_text=True), "html.parser")
    greeting = soup.select_one("h1.home-greeting")

    # Every reader gets the same page; the name waits hidden for the signed-in owner.
    name = greeting.select_one("[data-owner-name][hidden]").extract()
    assert name.get_text() == owner_name
    assert " ".join(greeting.get_text().split()) == expected
    assert greeting.select_one("time")["datetime"] == "2026-10-05"


def test_console_time_uses_the_brief_day_boundary():
    assert app_module._console_now().tzinfo == BRIEF_TIMEZONE
