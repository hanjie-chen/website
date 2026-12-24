# Read lists the way Typora and GitHub do, so blocks nested in them stay nested.
#
# Python-Markdown nests by fixed steps of four columns. Editors nest by the
# item's own text column: two for "- ", three for "1. ". Without this, a code
# block or paragraph indented to that column falls out of its item.
#
# It runs right after SuperFences, which has already replaced each fenced block
# with a one-line placeholder, so code is never touched.

import re

from markdown.extensions import Extension
from markdown.preprocessors import Preprocessor
from markdown.util import HTML_PLACEHOLDER_RE

STEP = 4
ITEM = re.compile(r"(?:[-+*]|\d{1,9}\.)(?= |$)")
RULE = re.compile(r"([-*_])(?: *\1){2,} *$")
QUOTE = re.compile(r" {0,3}> ?")


def nest_blocks(lines: list[str]) -> list[str]:
    """Indent list content by STEP per level and set code blocks apart."""
    out: list[str] = []
    columns: list[int] = []  # the text column of each open list item
    in_text = False  # the previous line can continue as a paragraph
    index = 0

    while index < len(lines):
        line = lines[index]
        text = line.lstrip(" ")
        if not text:
            out.append(line)
            in_text = False
            index += 1
            continue

        indent = len(line) - len(text)
        is_code = HTML_PLACEHOLDER_RE.fullmatch(text.rstrip()) is not None
        depth = sum(column <= indent for column in columns)
        base = columns[depth - 1] if depth else 0
        item = ITEM.match(text) if indent - base < STEP else None
        if item and RULE.match(text):
            item = None
        is_quote = text.startswith(">") and indent - base < STEP

        if in_text and depth < len(columns) and not (item or is_code or is_quote):
            # An unindented line still belongs to the paragraph above it.
            out.append(line)
            index += 1
            continue

        del columns[depth:]
        margin = " " * STEP * depth

        if is_quote:
            quoted = []
            while index < len(lines) and (match := QUOTE.match(lines[index][base:])):
                quoted.append(lines[index][base:][match.end() :])
                index += 1
            in_text = bool(quoted[-1].strip())
            # A blank last line would keep a closing placeholder inside a <p>.
            inner = "\n".join(nest_blocks(quoted)).rstrip().split("\n")
            out.extend(f"{margin}> {part}".rstrip() for part in inner)
            continue

        if item:
            gap = len(text[item.end() :]) - len(text[item.end() :].lstrip(" "))
            columns.append(indent + item.end() + (gap if 1 <= gap <= STEP else 1))
            out.append(margin + text)
        elif is_code:
            out.extend([margin.rstrip(), margin + text, ""])
        else:
            out.append(margin + " " * (indent - base) + text)
        in_text = not is_code
        index += 1

    return out


class Nested_Block_Processor(Preprocessor):
    def run(self, lines: list[str]) -> list[str]:
        return nest_blocks(lines)


class Nested_Block_Extension(Extension):
    def extendMarkdown(self, md):
        # Between SuperFences (25) and raw HTML blocks (20).
        md.preprocessors.register(Nested_Block_Processor(md), "nested_block", 24)


def makeExtension(**kwargs):
    return Nested_Block_Extension(**kwargs)
