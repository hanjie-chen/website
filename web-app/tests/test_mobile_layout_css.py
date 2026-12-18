from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1]


def test_mobile_topbar_participates_in_document_flow():
    css = (APP_DIR / "static/css/style.css").read_text(encoding="utf-8")
    mobile_css = css.split("@media (max-width: 768px)", maxsplit=1)[1]

    assert ".navbar-custom {" in mobile_css
    assert "position: sticky" in mobile_css
    assert ".main-content" in mobile_css
    assert "padding-top: 0.75rem" in mobile_css


def test_passkey_hold_controls_disable_ios_text_selection_and_callout():
    css = (APP_DIR / "static/css/passkeys.css").read_text(encoding="utf-8")
    rule = css.split("[data-auth-hold] {", maxsplit=1)[1].split("}", maxsplit=1)[0]

    assert "-webkit-user-select: none;" in rule
    assert "-webkit-touch-callout: none;" in rule


def test_stylesheets_do_not_reimport_unversioned_shared_styles():
    # A later cached import can override the versioned navigation layout.
    import re

    for stylesheet in (APP_DIR / "static/css").rglob("*.css"):
        css = stylesheet.read_text(encoding="utf-8")
        assert not re.search(r"@import\s+[^;]*\bstyle\.css", css), stylesheet
