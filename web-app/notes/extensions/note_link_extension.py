# Turn links between notes into links between their pages.
#
# A note links another by its Markdown path ("../ssh/client-guide.md"), and a
# note's page has the same path without ".md". The links stay relative, so they
# hold in either language. A link to a note that is gone leads to a 404.

import posixpath
from urllib.parse import quote, unquote, urlsplit

from bs4 import BeautifulSoup
from markdown.extensions import Extension
from markdown.postprocessors import Postprocessor


def note_link_target(href: str, note_dir: str) -> str | None:
    """Return the linked note's path from the root, or None for other links.

    Paths starting with "/" are read from the knowledge base root, as GitHub
    reads them inside a repository.
    """
    parts = urlsplit(href)
    if parts.scheme or parts.netloc or not parts.path.lower().endswith(".md"):
        return None
    path = unquote(parts.path)
    if path.startswith("/"):
        target = posixpath.normpath(path.lstrip("/"))
    else:
        target = posixpath.normpath(posixpath.join(note_dir, path))
    if target.startswith("../") or target == "..":
        return None
    return target


class Note_Link_Processor(Postprocessor):
    def __init__(self, md, note_dir):
        super().__init__(md)
        self.note_dir = note_dir

    def run(self, text):
        soup = BeautifulSoup(text, "html.parser")
        for link in soup.find_all("a", href=True):
            target = note_link_target(link["href"], self.note_dir)
            if target is None:
                continue
            fragment = urlsplit(link["href"]).fragment
            # The way to the folder, then the note: a note can share its path with
            # a folder above this one, and the way to that would end in "." or "..".
            folder, name = posixpath.split(target.removesuffix(".md"))
            way = posixpath.relpath(folder or ".", self.note_dir or ".")
            page = posixpath.normpath(posixpath.join(way, name))
            link["href"] = quote(page) + (f"#{fragment}" if fragment else "")
        return str(soup)


class Note_Link_Extension(Extension):
    def __init__(self, note_dir: str, **kwargs):
        """
        :param note_dir: The linking note's folder from the root, e.g. 'tools/git'
        """
        self.config = {"note_dir": [note_dir.replace("\\", "/"), "Note folder"]}
        super().__init__(**kwargs)

    def extendMarkdown(self, md):
        md.postprocessors.register(
            Note_Link_Processor(md, self.getConfig("note_dir")),
            "note_link_postprocessor",
            24,
        )
