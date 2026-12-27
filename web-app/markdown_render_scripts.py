import os

import markdown
import pymdownx.emoji

from custom_md_extensions import (
    Gfm_Alert_Extension,
    Image_Processor_Extension,
    Long_Cell_Extension,
    Nested_Block_Extension,
    Note_Link_Extension,
)

# Bump when rendered HTML changes for unchanged Markdown (extensions, post-processing).
# Imports fold it into each note's content hash, so the next reindex re-renders
# every note instead of keeping HTML produced by the previous renderer.
RENDERER_VERSION = "9"


def render_markdown_to_html(
    markdown_content: str,
    filename: str,
    destination_folder: str,
    url_base_path: str,
    note_dir: str = "",
) -> bool:
    """generate html file to destination folder

    Args:
        markdown_content: The markdown string need to convert
        filename: The name for the output html file
        destination_folder: The folder path to save the rendered HTML
        url_base_path: URL of the note's rendered folder, for relative images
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
        Image_Processor_Extension(base_url=url_base_path),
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

    # Convert markdown to HTML
    html_content = md.convert(markdown_content)

    # Only include necessary styles for markdown-specific elements
    html_template = f"""
    {html_content}
    """

    try:
        # Ensure destination folder exists and write the HTML file.
        os.makedirs(destination_folder, exist_ok=True)
        output_path = os.path.join(destination_folder, f"{filename}.html")
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(html_template)
        print(f"Successfully rendered HTML to {destination_folder}")
        return True
    except (OSError, UnicodeError) as e:
        print(f"Error writing HTML file: {e}")
        return False
