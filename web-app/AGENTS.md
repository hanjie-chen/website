# Web App Guide

## Verification

- Run applicable Ruff and pytest checks in the `web-app` container as documented in [Running and Testing](README.md#running-and-testing).

## Documentation

- `README.md` covers service behavior, configuration, operation, and contracts with other systems.
- `DESIGN.md` records cross-cutting interface design decisions, their rationale, and significant alternatives that were rejected.
- Use code comments to explain local decisions, constraints, and behavior that are not obvious from the code.

## Interface Design

**Less, but better. Say it once. Make it count.**

This site favors calm, content-first interfaces.

- Read `DESIGN.md` before changing the interface.
- Give each fact and action one clear home within a view. Repeat only to preserve context, prevent errors, or improve accessibility.
- Build hierarchy with typography, spacing, and alignment before adding labels, numbering, badges, cards, or other chrome.
- Preserve access to useful content, semantic structure, keyboard navigation, visible focus, and interaction feedback when simplifying an interface.
