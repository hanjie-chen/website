# Mark table cells with longer text, which CSS cannot tell apart by itself: on a
# phone they wrap freely with a minimum width, while short cells stay in whole words.

from unicodedata import east_asian_width

from bs4 import BeautifulSoup
from markdown.core import Markdown
from markdown.extensions import Extension
from markdown.postprocessors import Postprocessor

LONG_CELL_CLASS = "is-long"
# In widths of a Chinese character; a Latin letter in the site's font takes 0.6.
LONG_CELL_WIDTH = 8


def text_width(text: str) -> float:
    return sum(1 if east_asian_width(char) in "WF" else 0.6 for char in text)


class Long_Cell_Processor(Postprocessor):
    def run(self, text: str) -> str:
        soup = BeautifulSoup(text, "html.parser")
        # The first column names the row and is never marked.
        for cell in soup.select("td:not(:first-child)"):
            if text_width(cell.get_text().strip()) >= LONG_CELL_WIDTH:
                cell["class"] = [*cell.get("class", []), LONG_CELL_CLASS]
        return str(soup)


class Long_Cell_Extension(Extension):
    def extendMarkdown(self, md: Markdown) -> None:
        md.postprocessors.register(
            Long_Cell_Processor(md), "long_cell_postprocessor", 23
        )
