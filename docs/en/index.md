---
layout: home
title: Python toolkit for eLabFTW
description: Documentation for an unofficial Python toolkit for the eLabFTW electronic lab notebook - creating and searching entries, attachments, metadata, MaiML export, and an MCP server for AI assistants.

hero:
  name: elabftw-toolkit
  text: Automate your eLabFTW workflows
  tagline: An unofficial Python toolkit for working with electronic lab notebooks and research data in eLabFTW
  image:
    src: /hero.svg
    alt: elabftw-toolkit
  actions:
    - theme: brand
      text: First steps
      link: /en/guide/first-steps
    - theme: alt
      text: User guide
      link: /en/manual/01
    - theme: alt
      text: API reference
      link: /en/manual/14

features:
  - icon: 🔗
    title: API client wrapper
    details: Create an eLabFTW API client, check the connection, and look up team, category, and status IDs by name.
    link: /en/manual/01
    linkText: 1. Getting started
  - icon: 🧪
    title: Experiments and resources
    details: Create entries from templates, search them, and update fields, tags, links, and steps in a single call.
    link: /en/manual/04
    linkText: 4. Creating entries and templates
  - icon: 🗂️
    title: Metadata and fields
    details: Read and write fields (extra_fields) like a dict. Learn when to use fields and when to use structured metadata.
    link: /en/guide/metadata
    linkText: Understanding metadata
  - icon: 📁
    title: Files, images, and export
    details: Upload, download, and delete attachments, add images to the entry body, save everything as a zip, and export as PDF, ELN, or JSON.
    link: /en/manual/05
    linkText: 5. Files and images
  - icon: 🔒
    title: Permissions and lock
    details: Set read and write permissions per user group or user, and lock, unlock, or timestamp entries.
    link: /en/manual/07
    linkText: 7. Permissions
  - icon: 📊
    title: HTML tables
    details: Write and update tables in the entry body from Python dicts or pandas DataFrames.
    link: /en/manual/09
    linkText: 9. HTML tables and steps
  - icon: 🛡️
    title: Write safely
    details: Try changes without writing (dry run), validate with a schema, prevent duplicates, and record who made a change.
    link: /en/manual/15
    linkText: 15. Validation and plans
  - icon: 📤
    title: MaiML
    details: Build MaiML (JIS K 0200) files from eLabFTW fields and attachments to hand data to others.
    link: /en/guide/maiml
    linkText: How MaiML export works
  - icon: 💬
    title: Keep AI conversations
    details: Append conversations with Claude, ChatGPT, Codex, Gemini and others (text, tables, plots) to the end of a notebook entry, easy to read.
    link: /en/manual/18
    linkText: Keeping AI conversations
  - icon: 🖥️
    title: Command line and AI
    details: Read and write from Claude and other AI assistants through the MCP server, and check MaiML files or BENTEN metadata with a single command.
    link: /en/manual/01#command-line
    linkText: Command line
---

## Installation

```bash
python -m pip install elabftw-toolkit
```

[PyPI](https://pypi.org/project/elabftw-toolkit/) · [GitHub](https://github.com/jasri-jp/elabftw-toolkit) · Python 3.10 or later. For MaiML, the MCP server and BENTEN metadata, see [1. Getting started](/en/manual/01#installation).
