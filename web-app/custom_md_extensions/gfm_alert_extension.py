# Notes use GitHub alerts (`> [!note]`) for the same asides as plain quotes, so the
# marker line is dropped and the alert stays an ordinary quote.

import re
from xml.etree.ElementTree import Element

from markdown.blockprocessors import BlockProcessor
from markdown.core import Markdown
from markdown.extensions import Extension


class Gfm_Alert_Processor(BlockProcessor):
    MARKER = re.compile(
        r"\s*\[!\s*(?:note|tip|important|warning|caution)\s*\][ \t]*(?:\n|$)",
        re.IGNORECASE,
    )

    def test(self, parent: Element, block: str) -> bool:
        return parent.tag == "blockquote" and self.MARKER.match(block) is not None

    def run(self, parent: Element, blocks: list[str]) -> bool:
        blocks[0] = self.MARKER.sub("", blocks[0], count=1)
        # False hands what is left of the block to the other processors.
        return False


class Gfm_Alert_Extension(Extension):
    def extendMarkdown(self, md: Markdown) -> None:
        # Ahead of the built-in processors, the first of which has priority 100.
        md.parser.blockprocessors.register(
            Gfm_Alert_Processor(md.parser), "gfm_alert", 105
        )
