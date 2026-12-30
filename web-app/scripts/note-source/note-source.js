// The note editor's text field: CodeMirror 6 showing Markdown source, lightly tinted
// with the site's own colors. `npm run build` bundles it into
// static/vendor/codemirror/note-source.min.js, which is what the site serves.
import { EditorState, RangeSetBuilder } from "@codemirror/state";
import { EditorView, Decoration, ViewPlugin, keymap, panels } from "@codemirror/view";
import { defaultKeymap, history, historyKeymap, indentLess, indentMore } from "@codemirror/commands";
import { HighlightStyle, forceParsing, indentUnit, syntaxHighlighting, syntaxTree } from "@codemirror/language";
import { markdown, markdownLanguage } from "@codemirror/lang-markdown";
import { yamlFrontmatter } from "@codemirror/lang-yaml";
import { search, searchKeymap } from "@codemirror/search";
import { tags as t } from "@lezer/highlight";

const ink = HighlightStyle.define([
  { tag: t.heading, color: "var(--text-strong)", fontWeight: "700" },
  { tag: t.strong, color: "var(--text-strong)", fontWeight: "650" },
  { tag: t.strikethrough, textDecoration: "line-through" },
  { tag: [t.url, t.labelName], color: "var(--text-subtle)" },
  { tag: t.processingInstruction, color: "var(--text-faint)", fontWeight: "400" },
  { tag: [t.comment, t.contentSeparator], color: "var(--text-faint)" },
]);

const LINES = { FencedCode: "cm-code", CodeBlock: "cm-code", Frontmatter: "cm-front", Blockquote: "cm-quote" };
const link = Decoration.mark({ class: "cm-note-link" });
const inlineCode = Decoration.mark({ class: "cm-inline-code" });

function decorate(view) {
  const lines = new Map();
  const add = (from, name) => lines.set(from, [...(lines.get(from) || []), name]);
  const marks = [];
  const doc = view.state.doc;
  for (const { from, to } of view.visibleRanges) {
    syntaxTree(view.state).iterate({
      from, to,
      enter(node) {
        const heading = /^(?:ATX|Setext)Heading(\d)$/.exec(node.name);
        if (heading) add(doc.lineAt(node.from).from, `cm-h${heading[1]}`);
        if (node.name === "InlineCode") marks.push([node.from, node.to, inlineCode]);
        // Only a link that leads somewhere: "[!note]" reads as one too.
        if (node.name === "Link" && node.node.getChild("URL")) marks.push([node.from, node.to, link]);
        const name = LINES[node.name];
        if (!name) return;
        const first = doc.lineAt(node.from).number;
        const last = doc.lineAt(Math.max(node.from, node.to - 1)).number;
        for (let n = Math.max(first, doc.lineAt(from).number); n <= Math.min(last, doc.lineAt(to).number); n++) {
          const start = doc.line(n).from;
          add(start, name);
          if (name === "cm-code" && n === first) add(start, "is-first");
          if (name === "cm-code" && n === last) add(start, "is-last");
        }
      },
    });
  }
  const all = [
    ...[...lines].map(([from, names]) => [from, from, Decoration.line({ class: [...new Set(names)].join(" ") })]),
    ...marks,
  ];
  // Line classes come before what starts on the same line.
  all.sort((a, b) => a[0] - b[0] || (b[0] === b[1]) - (a[0] === a[1]) || b[1] - a[1]);
  const builder = new RangeSetBuilder();
  const seen = new Set();
  for (const [from, to, value] of all) {
    // Neighbouring visible ranges may name the same span twice.
    if (from !== to && seen.has(`${from}-${to}`)) continue;
    seen.add(`${from}-${to}`);
    builder.add(from, to, value);
  }
  return builder.finish();
}

const structure = ViewPlugin.fromClass(class {
  constructor(view) { this.decorations = decorate(view); }
  update(u) {
    if (u.docChanged || u.viewportChanged || syntaxTree(u.startState) !== syntaxTree(u.state)) this.decorations = decorate(u.view);
  }
}, { decorations: (plugin) => plugin.decorations });

export function create(parent, text, { label, phrases, landing, searchHost, onChange }) {
  const view = new EditorView({
    parent,
    state: EditorState.create({
      doc: text,
      extensions: [
        history(),
        search(),
        panels({ topContainer: searchHost, bottomContainer: searchHost }),
        keymap.of([{ key: "Tab", run: indentMore, shift: indentLess }, ...searchKeymap, ...defaultKeymap, ...historyKeymap]),
        indentUnit.of("    "),
        yamlFrontmatter({ content: markdown({ base: markdownLanguage, completeHTMLTags: false }) }),
        syntaxHighlighting(ink),
        structure,
        // CodeMirror puts its styles in a <style>, which the page's policy only lets
        // through with the nonce of the page.
        EditorView.cspNonce.of(document.querySelector("script[nonce]").nonce),
        EditorView.lineWrapping,
        EditorView.contentAttributes.of({ "aria-label": label, spellcheck: "false" }),
        EditorView.scrollMargins.of(() => ({ top: landing, bottom: 60 })),
        EditorView.updateListener.of((u) => u.docChanged && onChange()),
        EditorState.phrases.of(phrases),
      ],
    }),
  });
  // Parsed later, headings and code would change height under the reader.
  forceParsing(view, view.state.doc.length, 1000);
  const line = (n) => view.state.doc.line(Math.min(Math.max(n, 1), view.state.doc.lines));
  return {
    text: () => view.state.doc.toString(),
    caret: () => view.state.selection.main.head,
    focus(offset) {
      view.contentDOM.focus({ preventScroll: true });
      view.dispatch({ selection: { anchor: Math.min(offset, view.state.doc.length) } });
    },
    lineTop: (n) => view.lineBlockAt(line(n).from).top + view.documentTop + window.scrollY,
    lineAt(y) {
      const block = view.lineBlockAtHeight(y - window.scrollY - view.documentTop);
      return view.state.doc.lineAt(block.from).number;
    },
    settle: () => new Promise((done) => { view.requestMeasure({ read() {}, write: () => requestAnimationFrame(done) }); }),
    replace: (next) => view.dispatch({ changes: { from: 0, to: view.state.doc.length, insert: next } }),
    destroy: () => view.destroy(),
  };
}
