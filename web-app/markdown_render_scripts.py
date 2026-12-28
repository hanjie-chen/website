import markdown
import pymdownx.emoji

from custom_md_extensions import (
    Gfm_Alert_Extension,
    Image_Processor_Extension,
    Long_Cell_Extension,
    Nested_Block_Extension,
    Note_Link_Extension,
)


def render_markdown(
    markdown_content: str, images_url: str = "", note_dir: str = ""
) -> str:
    """Return a note's HTML.

    Args:
        markdown_content: The note's body
        images_url: URL of the folder its relative image paths start from
        note_dir: The note's folder from the knowledge base root, for note links
    """
    # use entry point to specified the extension I need
    extensions = [
        "pymdownx.superfences",
        "pymdownx.highlight",
        Nested_Block_Extension(),
        "footnotes",
        "tables",
        "md_in_html",
        "sane_lists",
        "pymdownx.emoji",
        "pymdownx.arithmatex",
        Gfm_Alert_Extension(),
        Image_Processor_Extension(base_url=images_url),
        Note_Link_Extension(note_dir=note_dir),
        Long_Cell_Extension(),
    ]

    my_extension_configs = {
        # Unlabeled fences stay plain text: a guessed lexer miscolors prose-like output.
        "pymdownx.highlight": {
            "css_class": "codehilite",
            "linenums": False,
            "guess_lang": False,
        },
        "pymdownx.emoji": {
            "emoji_index": pymdownx.emoji.gemoji,
            "emoji_generator": pymdownx.emoji.to_alt,
            "alt": "unicode",
        },
        "pymdownx.arithmatex": {
            "generic": True,
            "tex_inline_wrap": ["\\(", "\\)"],
            "tex_block_wrap": ["\\[", "\\]"],
            "inline_syntax": ["dollar", "round"],
            "block_syntax": ["dollar", "square"],
        },
    }

    # Configure markdown converter with extensions
    md = markdown.Markdown(
        extensions=extensions, extension_configs=my_extension_configs
    )

    return md.convert(markdown_content)
