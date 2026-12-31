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
(walking `.html`/`.htm` files while skipping Jinja2 templates such as
`*.jinja2.html`); pass `--git-changed` to update only files with uncommitted
or untracked git changes.

`ssite clean INPUT_PATH` removes `style`, `class`, `id`, `<span>`, and
other messy markup from an HTML document.

`ssite article [--blog-dir DIR] [-t TEMPLATE] [--published-date DATETIME] [--published-timezone IANA_TZ] [--vault-root DIR] [--source-root DIR] [--force] MARKDOWN_PATH`
performs a one-time conversion of an Obsidian-flavored Markdown draft into
`<blog-dir>/YYYY/MM/DD/<slug>/index.html` using a user-supplied Jinja2
template. The source `.md` file remains untouched outside the site repository,
and the generated `index.html` is edited directly as the sole source of truth.

* `--blog-dir`: root directory for `YYYY/MM/DD/<slug>/index.html` (default: `.`)
* `-t`, `--template`: path to article Jinja2 template (default: `article.jinja2.html` in `--blog-dir`)
* `--published-date`: publication date/time string (defaults to now in `--published-timezone`; if an explicit UTC offset is included, `--published-timezone` is ignored)
* `--published-timezone`: IANA timezone name when `--published-date` is omitted or lacks an offset (default: `America/Chicago`)
* `--vault-root`: optional Obsidian vault root searched lazily for local images and media not found relative to `MARKDOWN_PATH` (skipping dot-prefixed directories, `venv`, and `node_modules`)
* `--source-root`: optional source site root directory for resolving site-relative (`/...`) image, `<video>`, `<audio>`, and `<source>` paths; `/...` media references fail validation if `--source-root` is omitted or the file is missing (site-relative `<a href="/...">` links emit a warning without failing)
* `--force`: overwrite an existing `index.html` and copied images while preserving unrelated sibling files and warning about any unreferenced direct sibling files

Article templates render with Jinja2 HTML autoescaping and `StrictUndefined`
enabled (`keep_trailing_newline=True`), receiving:

* `title` (`str`): auto-escaped single-line plain text extracted from the first `#` heading (removed from `content`)
* `content` (`markupsafe.Markup`): enhanced article body HTML with the lead text paragraph tagged in place with `class="p-summary"` and local copied images tagged with `class="u-photo"`
* `summary_text` (`str`): auto-escaped single-line plain text from the `p-summary` paragraph (`""` when absent)
* `published` (`datetime.datetime`): timezone-aware publication timestamp aligned with `YYYY/MM/DD`
* `slug` (`str`): lowercase URL-safe slug derived from the input filename stem
* `photos` (`tuple[Photo, ...]`): `ssite.hentry.Photo` objects for local copied `u-photo` images (`is_in_content=True`)

Obsidian syntax support (applied outside fenced code blocks and inline code
spans):

* Leading YAML frontmatter (`---` ... `---` / `...`) is stripped without requiring `PyYAML`.
* `%%comments%%` (inline and block) are stripped; unclosed `%%` delimiters emit a warning.
* `![[image.ext|...]]` embeds render as `<img>` (with optional alt text and `W` / `WxH` dimensions); non-image embeds such as `![[Other Note]]` fail validation.
* `[[Target|Display Text]]`, `[[Target]]`, `[[Target#Section]]`, and `[[#Section]]` unwrap to plain display text with a warning naming the draft path and verbatim token.
* Known parser limits: a draft starting at line 1 with a standalone horizontal rule `---` followed by another `---` later is treated as frontmatter; mid-line `%%` is not stripped across paragraph boundaries; an unescaped `|` in `[[Target|Alias]]` inside a GFM table cell splits the table column unless escaped as `[[Target\|Alias]]`.

Minimal starter IndieWeb article template:

```html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>{{ title }}</title>
  {% if summary_text %}<meta name="description" content="{{ summary_text }}">{% endif %}
</head>
<body>
  <article class="h-entry">
    <h1 class="p-name">{{ title }}</h1>
    <time class="dt-published" datetime="{{ published.isoformat() }}">{{ published.strftime("%Y-%m-%d") }}</time>
    <div class="e-content">
{{ content }}
    </div>
  </article>
</body>
</html>
```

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
