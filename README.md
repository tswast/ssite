# Ssite

Ssite is not a static site generator. It is a collection of scripts to
maintain a static site. All build steps are optional; the source code for a
static site that uses Ssite is hostable without any modifications.

[![PyPI](https://img.shields.io/pypi/v/ssite.svg)](https://pypi.org/project/ssite/)

Requires Python 3.11 or later. Supports Windows, Linux, and macOS.

## Installation & Quick Start

Run directly with [`uvx`](https://docs.astral.sh/uv/guides/tools/):

```
uvx ssite --help
uvx ssite --version
```

Or install with `pip`:

```
pip install --upgrade ssite
```

To use the optional `syndicate rss` command (which requires `Pillow`, plus
`gifsicle` on `PATH` if resizing animated GIFs):

```
uvx --from "ssite[syndicate]" ssite syndicate rss --help
pip install "ssite[syndicate]"
```

## Principles

* Enhance; don't generate.

Ssite works directly with the source and never creates separate build
directories. The source of your static site is always publishable without
ssite.

## Usage

`ssite index INDEXED_DIR` generates an index file for a collection of
timestamped HTML documents (run from the site root directory).

Index templates receive `entries`, a reverse-chronological list of frozen
`HEntry` dataclasses with fields:

* `name` (`str | None`): post title from `p-name` (omitted when untitled)
* `published` (`datetime.datetime`): timezone-aware publication timestamp
* `path` (`str`): relative path to the post directory
* `content` (`str`): post body HTML from `e-content` or escaped `p-content`
* `summary` (`str | None`): summary HTML from `e-summary` / `p-summary`
* `content_text` (`str`): normalized plain text extracted from content (`""` when empty)
* `author` (`Author | None`): extracted `p-author` / `h-card` metadata with `name`, `url`, and `photo` (`Photo | None`)
* `photos` (`tuple[Photo, ...]`): extracted `u-photo` entries with `id`, `src`, `alt`, `is_pixel_art`, `is_thumbnail`, `is_in_content`, `width`, and `height`

For `.html` and `.htm` index outputs, `ssite index` enables Jinja2 HTML
autoescaping while marking `entry.content` and `entry.summary` as safe HTML at
render time. Templates that build raw HTML inside ad-hoc `{% set %}` variables
must apply `|safe` when outputting those variables. For non-HTML outputs,
autoescaping stays disabled and `content` / `summary` remain plain `str`.

`ssite header [--git-changed] SITE SITE_ROOT TEMPLATE_PATH CONTENT_PATH...`
replaces the header before `<title>` while preserving or computing
`<link rel="canonical">`. `CONTENT_PATH` accepts HTML files or directories
(walking `.html`/`.htm` files); pass `--git-changed` to update only files
with uncommitted or untracked git changes.

`ssite clean INPUT_PATH` removes `style`, `class`, `id`, `<span>`, and
other messy markup from an HTML document.

Help text is rendered using the `argparse` library:

* `ssite --help` displays the list of commands.
* `ssite --version` prints the installed version.
* `ssite COMMAND --help` displays parameters for `COMMAND`.

## Contributing

Contributions welcome. Fork and send a pull request to the [GitHub
repository](https://github.com/tswast/ssite).

* Test harness: `uv run pytest -W error`

## License

Licensed under Apache License, Version 2.0. See
[LICENSE](https://github.com/tswast/ssite/blob/master/LICENSE).
