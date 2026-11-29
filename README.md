# Neurodynamics Digest

A weekly, email-first research newsletter written by an AI agent, published on GitHub Pages, with a searchable archive, graph view, literature search and cross-device sync of reading marks.

- **Site:** https://pattricksk.github.io/neurodynamics-digest/ (issues) · [archive](https://pattricksk.github.io/neurodynamics-digest/archive/)
- **[docs/PROCESS.md](docs/PROCESS.md):** the full process for this newsletter, written as complete rebuild/porting instructions for an agent with zero context (every step, command, path, schema, rule, routine prompt, failure mode, porting map, quick-start and troubleshooting). Updated 29 Nov 2026.
- **[docs/PROCESS_shared.md](docs/PROCESS_shared.md):** a generic version for building your own newsletter, with `<PLACEHOLDERS>` and "Decide:" choices and nothing specific to this reader or design.
- **[tools/](tools/):** canonical, sanitised copies of the code: `pipeline/` (database sweep and chatter), `issue-build/` (content template, renderer, checks, records script, email body template), `archive/` (archive site build, tag map, favicons), `brief/` (sanitised brief, preferences template).

Branches: `main` serves the site. `user-state` holds synced reading marks and is written only by the browser sync; automation never touches it.

No credentials are stored in this repo. Email addresses in the docs and tools are placeholders.
