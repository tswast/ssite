# `ssite article`: One-Time Markdown-to-HTML Article Scaffolding

*   **Author:** Tim Swast
*   **Status:** Proposed
*   **Date:** 2026-12-31

--------------------------------------------------------------------------------

## Overview

`ssite` maintains static HTML sites under the principle "Enhance; don't generate" ([README.md](../../README.md)): every site remains publishable as plain HTML without a build directory or ongoing compilation step. Short microblog posts are created in one step with `ssite note` ([ssite/note.py](../../ssite/note.py)), which renders a user-supplied Jinja2 template into `YYYY/MM/DD/note-HHMMSS/index.html` and copies an optional image alongside it. `ssite index` ([ssite/index.py](../../ssite/index.py)) then scans those HTML posts to generate site index pages and Atom/JSON feeds.

This design introduces a parallel one-time scaffolding command, `ssite article`, for long-form articles drafted in Obsidian-flavored Markdown. Given a user-supplied Jinja2 template, a Markdown file, an optional publish date/time (defaulting to now), and an optional `--vault-root` path for vault-wide image lookup, `ssite article` creates `YYYY/MM/DD/<slug>/index.html`, copies referenced local images into the slug directory with sanitized relative filenames, and extracts article metadata (`title`, in-place `class="p-summary"`, and `photos`). When rendered with a template containing `<title>` and IndieWeb Microformats2 markup (`h-entry`, `p-name`, `dt-published`, `e-content`), the output HTML works directly with `ssite header`, `ssite index`, and `ssite syndicate rss`. Once scaffolded, the source `.md` file remains untouched outside the site repository, and `index.html` becomes the sole source of truth for further edits.

## The Problem

Authors who draft long-form posts in Obsidian today rely on a manual conversion workflow between their vault and a static `ssite` blog:

*   **Manual HTML conversion and scaffolding:** Neither `ssite note` (built for short inline text and one optional `--pixelart` image) nor `ssite clean` ([ssite/clean.py](../../ssite/clean.py), which strips all `class`/`id` attributes from Google Docs HTML exports) handles Markdown drafts. Converting with external tools (such as `pandoc`) still requires manually creating `YYYY/MM/DD/<slug>/index.html`, wrapping output in the site's HTML template, stripping YAML frontmatter, and adding Microformats2 markup (`h-entry`, `p-name`, `dt-published`, `e-content`, `p-summary`, `u-photo`).
*   **Broken Obsidian image references and RSS/index URL bugs:** Obsidian drafts mix relative subfolder image paths (`subdir/plot.png`) with bare filenames (`chart.png`) stored elsewhere in the vault, and often use `![[image.png]]` embed syntax or filenames containing spaces (`Pasted image 20251121.png`). Copying those files by hand requires manual path updates, and leaving percent-encoded `%20` paths, `#fragment` suffixes, or `data:` URIs in `img[src]` crashes `ssite syndicate rss` or corrupts `ssite index` URLs because [ssite/blog.py](../../ssite/blog.py) (`calculate_filepath` and `calculate_absolute_url`) only checks `"://" in target_path` without URL-unquoting, fragment stripping, or non-`://` scheme detection.
*   **Draft-to-HTML metadata drift and leakage:** Obsidian drafts routinely contain YAML frontmatter, internal `[[wikilinks]]` that have no public URL on the static site, and `%%comments%%` that leak into published HTML under plain Markdown parsers. Extracting a title and summary manually risks duplicating the `<h1>` heading or lead paragraph, omitting `p-summary` (causing `ssite index` warnings), or moving paragraph 1 out of `e-content` (truncating RSS and full-body feeds).
*   **Unsafe re-runs during pre-publish preview:** Long-form articles often go through local preview iterations before switching permanently to HTML editing. Reusing [ssite/note.py](../../ssite/note.py)'s `shutil.rmtree` failure cleanup in an overwrite (`--force`) workflow—or overwriting files before validation—would risk wiping hand-edited HTML or unrelated files already placed in the post folder.

## Goals

*   Provide a one-time `ssite article` CLI subcommand that converts an Obsidian-flavored Markdown draft into `YYYY/MM/DD/<slug>/index.html` using a user-supplied Jinja2 template while leaving the source `.md` file untouched.
*   Strip leading YAML frontmatter (`---`) before parsing without adding a YAML dependency, and handle Obsidian syntax at the `markdown-it-py` token layer without altering fenced code blocks or inline code spans: render `![[image.ext|...]]` embeds as `<img>`, unwrap `[[Target|Display Text]]` / `[[Target]]` wikilinks to plain display text with a warning, strip `%%comments%%`, and exit non-zero on non-image `![[other-note]]` embeds.
*   Resolve local image references relative to the `.md` file first, then via an explicit `--vault-root` (never walking ancestor directories to auto-detect `.obsidian/`), using direct lookup for subfolder paths and a single lazy vault scan for bare filenames. Collect and report all missing, ambiguous, invalid-extension, or local assets that require `--vault-root` in one error report before writing any files.
*   Sanitize copied image filenames into lowercase, URL-safe POSIX basenames, deduplicate repeated references to the same source file, and exit non-zero during upfront validation if two distinct source images collide on the same case-insensitive destination filename, produce a Windows-reserved device name, or target reserved `index.html`. Copy resolved images into `<slug>/`, rewrite their `src` attributes to relative POSIX filenames, and tag local copied article `<img>` elements with `class="u-photo"`.
*   Derive a lowercase, URL-safe, cross-platform `<slug>` from the input filename stem (without stripping leading date prefixes) and align the timezone-aware `published` datetime with the `YYYY/MM/DD` directory path.
*   Extract the first `#` heading as single-line plain-text `title` (exiting non-zero if missing or empty, and removing only that `<h1>` from `content` to avoid duplicate titles). Tag the immediately following text-bearing `<p>` (never an image-only `<p>`) in place with `class="p-summary"` inside `content`, expose single-line plain `summary_text` for `<meta name="description">`, expose local copied `photos` via [ssite/hentry.py](../../ssite/hentry.py) (`Photo`), and render user templates with Jinja2 autoescaping enabled.
*   Fix URL handling in [ssite/blog.py](../../ssite/blog.py) (`calculate_filepath` and `calculate_absolute_url`) and attribute guards in [ssite/syndicate/rss.py](../../ssite/syndicate/rss.py) so `data:` URIs, `mailto:` links, protocol-relative `//` URLs, `#fragment`/`?query` suffixes, percent-encoded paths, and `<a id="...">` anchors work across `ssite index` and `ssite syndicate rss`; relax `<title>` matching in [ssite/header.py](../../ssite/header.py) so indented `<title>` lines work with `ssite header`.
*   Enforce validate-then-write safety: exit non-zero if `index.html` already exists unless `--force` is passed. Under `--force`, overwrite only `index.html` and newly copied image files, leave unrelated sibling files in `<slug>/` intact, warn about unreferenced direct sibling files, and never call `shutil.rmtree` on failure.
*   Run an advisory [ssite/hentry.py](../../ssite/hentry.py) (`extract_hentry`) check on the rendered HTML to warn about Microformats2 incompatibilities, warn about extra remaining `# H1` headings, and print the created `index.html` path and copied image count.
*   Add `markdown-it-py` (MIT, pure Python) as a core dependency; the `ssite` test suite must pass without warnings under `uv run pytest -W error` on Python 3.11+ across Windows, macOS, and Linux.

## Non-Goals

*   Turning `ssite` into a static site generator: no build output directories, no file watching, no incremental Markdown rebuilds, and no tracking `.md` source files inside the static site repository.
*   Changing existing default timezones in [ssite/hentry.py](../../ssite/hentry.py) or [ssite/note.py](../../ssite/note.py) (cross-command timezone consolidation is deferred to `ssite.toml` configuration work).
*   Automatically stripping `YYYY-MM-DD-` date prefixes from draft filenames.
*   Auto-detecting an enclosing `.obsidian/` directory by walking upward from the input file.
*   Resolving Obsidian `[[wikilinks]]` to published blog URLs or transcluding embedded Markdown notes (`![[other-note]]`) or non-image attachments.
*   Copying or rewriting non-media document links (`<a href="paper.pdf">`). Local and `--source-root` `<video>`, `<audio>`, `<source>`, and `<video poster>` media assets are copied alongside images.
*   Parsing YAML frontmatter keys into article metadata or adding `PyYAML` as a dependency.
*   Splitting `summary` out of `content` into a separate visible body slot (in-place `class="p-summary"` keeps `e-content` intact).
*   Server-side syntax highlighting (`<span>`-wrapped token markup) or post-processing rendered HTML with [ssite/clean.py](../../ssite/clean.py) or `BeautifulSoup.prettify()`.
*   Shipping built-in HTML templates or CSS stylesheets inside `ssite`.
*   Replacing `ssite note` for short/visual microblog posts or `ssite clean` for Google Docs HTML exports.

## Open Questions

None. Decisions resolved during drafting and review:

*   **Markdown parser dependency:** Selected `markdown-it-py` (MIT, pure Python) using the CommonMark preset with GFM `table` and `strikethrough` enabled (keeping `linkify` disabled so `linkify-it-py` is not required and prose links stay explicit Markdown links).
*   **Template argument & CLI grammar:** Pass `markdown_path` as the positional argument with kebab-case optional flags, including `-t` / `--template` defaulting to `article.jinja2.html` inside `--blog-dir` (matching `ssite index` and `ssite syndicate rss`). Scope `ssite article`'s default timezone (`America/Chicago`) locally so existing commands (`ssite note`, `ssite index`, `ssite syndicate rss`) remain backward-compatible until `ssite.toml` lands.
*   **Diagnostics, `Photo` reuse, and disk writes:** Emit `<markdown_path>` plus the verbatim `[[...]]` / `![[...]]` token on diagnostics rather than tracking exact `line:col`; reuse [ssite/hentry.py](../../ssite/hentry.py) (`Photo`) for the `photos` template context variable (scoped to local copied `u-photo` images); verify source files are readable during Phase 1 validation and write with standard `shutil.copyfile` and `open(..., "w")` rather than bespoke temp-file wrappers.
*   **Missing `# H1` and filename collisions:** Exit non-zero when a draft lacks a non-empty `# H1` heading or when two distinct source images sanitize to the same case-insensitive destination filename.

## Critical User Journeys (CUJs)

### CUJ 1: Scaffold a Long-Form Article from an Obsidian Draft

*   **Given:** An Obsidian Markdown draft `normally-distributed-temps.md` outside the site repository containing YAML frontmatter, a `# How normally distributed are high and low temperatures?` heading, an opening paragraph, standard Markdown links, a `[[Weighted average derivation|weighted average]]` wikilink, a `%%private todo%%` comment, a relative image `![Histogram](assets/low-temps.png)`, and a bare-filename Obsidian embed `![[Pasted image 20251121.png|Bell curve]]` stored in an attachments folder under `C:\Users\author\Vault`, plus a site Jinja2 template `article.html.jinja2`.
*   **When:** The author runs `ssite article --vault-root "C:\Users\author\Vault" --published-date 2026-12-31 article.html.jinja2 normally-distributed-temps.md` from the site root.
*   **Then:**
    *   `ssite article` validates all inputs, assets, and template rendering before writing to disk.
    *   It creates `2026/12/31/normally-distributed-temps/index.html`, copies both images as `low-temps.png` and `pasted-image-20251121.png`, and rewrites both local `<img class="u-photo" src="...">` elements to those relative filenames.
    *   It strips YAML frontmatter and `%%private todo%%`, extracts `title` without duplicating `<h1>`, attaches `class="p-summary"` to the opening paragraph inside `e-content`, and unwraps the wikilink to plain text `weighted average` with a warning naming the draft path and verbatim token.
    *   The source `.md` file remains untouched, and `stdout` prints the created `index.html` path and copied image count.

### CUJ 2: Safe Re-Run During Pre-Publish Preview (`--force`)

*   **Given:** The author already scaffolded `2026/12/31/normally-distributed-temps/index.html` and placed an extra hand-edited asset `custom-diagram.svg` in that directory.
*   **When:** First, the author re-runs `ssite article` without `--force`; next, the author adds `--force` while an image path is broken; finally, the author fixes the image reference and runs with `--force`.
*   **Then:** Without `--force`, `ssite article` exits non-zero without writing to disk and names the existing `index.html`. With `--force` and a broken image, `ssite article` fails during Phase 1 validation without modifying or deleting the existing `index.html` or `custom-diagram.svg`. Once fixed, `--force` overwrites `index.html` and newly copied images, leaves `custom-diagram.svg` untouched, and warns that `custom-diagram.svg` is present in `<slug>/` but not referenced by `index.html`.

### CUJ 3: Downstream `ssite header`, `ssite index`, and `ssite syndicate rss` Compatibility

*   **Given:** A scaffolded article in `2026/12/31/normally-distributed-temps/index.html` produced by `ssite article` using an IndieWeb article template (`h-entry`, `p-name`, `dt-published`, and `e-content`), including an indented `<title>` tag, CommonMark `<user@example.com>` links, `<a id="sec-1"></a>` anchors, and local images (optionally with `#fragment` suffixes or alongside external/`data:`/`//` images).
*   **When:** The author runs `ssite header --git-changed ...`, `ssite index .`, and `ssite syndicate rss .`.
*   **Then:** `ssite header` updates the `<head>` and `<link rel="canonical">` without requiring `<title>` at column 0; `ssite index` extracts `entry.name`, timezone-aware `entry.published` (matching the `YYYY/MM/DD` directory path so [ssite/hentry.py](../../ssite/hentry.py) emits no path-date mismatch warning), `entry.summary` from the in-place `p-summary`, full `entry.content` including paragraph 1 (preserving `data:`, `mailto:`, and `//` URLs unchanged), and local `u-photo` entries; and `ssite syndicate rss` resolves local sanitized images without `FileNotFoundError` while skipping `data:` and `//` image URLs and anchors lacking `href`.

### CUJ 4: Upfront Batch Errors on Missing Titles, Invalid/Ambiguous/Colliding Assets, and Note Embeds

*   **Given:** A Markdown draft containing multiple validation errors in the same run (for example, lacking a `# H1` heading, referencing missing bare-filename images with `--vault-root` omitted, colliding sanitized destination filenames `a/chart.png` and `b/chart.png`, a non-image `![](notes.txt)`, and a non-image embed `![[Other Note]]`; or, when `--vault-root` is passed, an ambiguous bare filename matching two vault folders).
*   **When:** The author runs `ssite article`.
*   **Then:** `ssite article` exits non-zero without creating or modifying any files in the site directory, reporting every validation failure present in that run in a single error report (including searched locations, conflicting source files, and `--vault-root` guidance when omitted).

## Technical Plan (Architecture)

The `ssite article` subcommand uses a **two-phase pipeline**. Phase 1 performs all Markdown parsing, DOM extraction, asset validation, and template rendering with zero filesystem writes. Phase 2 creates the destination directory (if needed), copies images, writes `index.html`, and runs post-write advisory checks only after Phase 1 finishes with zero validation errors. Inside Phase 1, Markdown-to-HTML conversion (`markdown-it-py`, Phase 1A) is decoupled from HTML DOM enhancement (`beautifulsoup4`, Phase 1B) so semantic rules apply uniformly regardless of whether markup came from standard Markdown, Obsidian syntax, or inline HTML.

```text
  Markdown file (.md, UTF-8 / UTF-8-BOM)
        |
        v
  +-------------------------------------------------------------------+
  | Phase 1A: Frontmatter Strip & Obsidian Syntax Translation         |
  |  - Strip leading YAML frontmatter (`---` ... `---` / `...`)       |
  |  - Parse CommonMark + GFM tables & strikethrough + raw HTML       |
  |  - Custom token rules (code-span & code-fence safe):              |
  |      * `%%...%%` comments -> stripped (warn if unclosed)          |
  |      * `![[img.ext|...]]` -> `<img>` (non-image embed -> error)   |
  |      * `[[Target|Alias]]` -> plain display text + warning         |
  +-------------------------------------------------------------------+
        |  HTML body fragment (str)
        v
  +-------------------------------------------------------------------+
  | Phase 1B: DOM Extraction, Asset Validation & Rewrite (BS4)        |
  |  - Prune comment-emptied `<p>`; extract & remove first `<h1>`     |
  |  - Tag adjacent text `<p>` in place with `class="p-summary"`      |
  |  - Validate `--vault-root` (if supplied); resolve local `<img>`   |
  |    paths relative to draft -> explicit `--vault-root`             |
  |  - Enforce image extension allowlist, reserved `index.html` /     |
  |    Windows-reserved-name guards, readability, collision checks    |
  |  - Batch-fail on all Phase 1A/1B errors before disk writes        |
  |  - Rewrite local `img[src]` to sanitized POSIX filename, tag      |
  |    local copied `<img>` with `class="u-photo"`, collect `Photo`s  |
  +-------------------------------------------------------------------+
        |  RenderedArticle (plain str fields + Photo/Asset plans)
        v
  +-------------------------------------------------------------------+
  | Phase 1C: Target Check & Jinja2 Render                            |
  |  - Parse `--published-date` + `--published-timezone` (tz-aware)   |
  |  - Derive URL-safe `<slug>` & check `index.html` against `--force`|
  |  - Render template with autoescaping enabled + `Markup(content)`  |
  +-------------------------------------------------------------------+
        |  Zero validation errors
        v
  +-------------------------------------------------------------------+
  | Phase 2: File-Level Disk Write & Advisory Checks                  |
  |  - Create destination directory (`exist_ok=True`)                 |
  |  - Copy resolved images (skip same-file) & write `index.html`     |
  |  - Parse rendered HTML once -> advisory `extract_hentry` check    |
  |  - On pre-existing dir: warn on unreferenced direct sibling files |
  |  - Emit warnings & print created `index.html` + copied count      |
  +-------------------------------------------------------------------+
```

### CLI Interface & Flag Contract

```text
ssite article [--blog-dir DIR]
              [-t TEMPLATE]
              [--published-date DATETIME]
              [--published-timezone IANA_TZ]
              [--vault-root DIR]
              [--source-root DIR]
              [--force]
              MARKDOWN_PATH
```

*   **Positional argument:** `markdown_path`, the input Markdown draft.
*   **Optional flags (kebab-case, matching `--git-changed` in [ssite/header.py](../../ssite/header.py)):**
    *   `--blog-dir`: Root directory under which `YYYY/MM/DD/<slug>/index.html` is created (default: `.`).
    *   `-t`, `--template`: Path to the article Jinja2 template (default: `article.jinja2.html` inside `--blog-dir`).
    *   `--published-date`: Publication date/time parsed into a timezone-aware datetime; defaults to the current time (seconds precision, microseconds truncated) in `--published-timezone`. If `--published-date` already includes an explicit UTC offset, that offset is preserved and `--published-timezone` is ignored.
    *   `--published-timezone`: IANA timezone name applied when `--published-date` is omitted or lacks an offset (default: `"America/Chicago"`, scoped locally to `ssite article` so existing commands remain unchanged).
    *   `--vault-root`: Optional Obsidian vault root directory validated upfront when supplied and searched lazily only when a local bare-filename image is not found relative to `markdown_path`. No ancestor directory scanning for `.obsidian/` is performed.
    *   `--source-root`: Optional source site root directory validated upfront when supplied and used to resolve single-leading-slash (`/...`) image and media (`<video>`, `<audio>`, `<source>`, `poster`) paths (with no fallback to `--blog-dir`). Site-relative `/...` media fails validation when `--source-root` is omitted or the file is missing; site-relative `<a href="/...">` links emit a warning without failing.
    *   `--force`: Allow overwriting an existing `index.html` and newly copied image files in `<slug>/` without removing unrelated sibling files.
*   **CLI error handling:** Validation failures, existing-file conflicts, invalid `--published-date` / `--published-timezone`, invalid slugs, template errors, and I/O errors log a plain error message and exit with status `1` without stack traces.

### Cross-Command Compatibility Fixes

Three targeted fixes in existing modules remove downstream friction without altering unrelated behavior:

1.  **URL & path resolution in [ssite/blog.py](../../ssite/blog.py):** Update both `calculate_filepath()` and `calculate_absolute_url()` using a shared URL-classification helper:
    *   `calculate_filepath()` returns `None` for **any** URI scheme (including `http:`, `https:`, `data:`, `file:`, `mailto:`), protocol-relative `//` URLs, and paths that are empty after stripping `?query` and `#fragment`; otherwise it URL-unquotes `%`-escapes and strips all leading `/` characters before joining site-relative paths onto `site_root_path` (or joins relative paths onto `os.path.dirname(content_path)`).
    *   `calculate_absolute_url()` returns `target_path` unchanged for any URI scheme or protocol-relative `//` URL so `ssite index` and `ssite syndicate rss` preserve `data:` images, CommonMark `mailto:` links, and `//` URLs.
2.  **Attribute presence guards in [ssite/syndicate/rss.py](../../ssite/syndicate/rss.py):** Guard `href`, `src`, and `poster` lookups in `replace_urls_with_absolute()` with `has_attr(...)` (matching [ssite/index.py](../../ssite/index.py)) so raw HTML anchors such as `<a id="sec-1"></a>` do not raise `KeyError`.
3.  **Indented `<title>` matching in [ssite/header.py](../../ssite/header.py):** Relax header-end detection to allow leading horizontal whitespace before `<title>`, so custom article templates with indented `<head>` elements work with `ssite header` without requiring column-0 formatting.

### Phase 1A: Frontmatter Stripping & Obsidian Syntax Translation

*   **Input decoding & frontmatter stripping:** Read the Markdown file with UTF-8 BOM tolerance and normalized LF line endings. If the document begins with a YAML frontmatter opening fence (`---`) and has a matching closing fence (`---` or `...`), remove the frontmatter block before Markdown parsing without adding a YAML dependency. Leave an unclosed leading `---` untouched as a normal horizontal rule.
*   **Parser configuration:** Use `markdown-it-py` configured for CommonMark with GFM `table` and `strikethrough` enabled, raw HTML passthrough enabled (`html=True`), soft line breaks preserved as spaces (`breaks=False`), and auto-linkify disabled so no extra dependencies beyond `mdurl` are required.
*   **Obsidian syntax rules (code-span and code-fence safe):**
    *   **Comments (`%%...%%`):** Strip block and inline Obsidian comment syntax before HTML rendering while preserving `%%` verbatim inside fenced code blocks and inline code spans. If a `%%` delimiter is unclosed, emit a warning naming `<markdown_path>` (leaving an unclosed inline `%%` literal and consuming an unclosed block `%%` to EOF) so neither silent prose truncation nor silent note leakage occurs.
    *   **Embeds (`![[...]]`):** Split the embed on `|` to separate target from optional alt/dimension modifiers: a single numeric or `WxH` modifier (`![[img.png|400]]`, `![[img.png|400x300]]`) sets dimensions with `alt=""`; a non-dimension modifier (`![[img.png|Alt]]`) sets `alt`; both (`![[img.png|Alt|400x300]]`) set `alt` and dimensions. Validate the target (checking the full target first so filenames like `Chart #1.png` keep `#`, otherwise splitting `#fragment` / `?query`) against supported image extensions (`.png`, `.jpg`, `.jpeg`, `.gif`, `.webp`, `.svg`, `.avif`). Record a validation error (`<markdown_path>: Unsupported non-image Obsidian embed: ![[...]]`) for note transclusions or non-image attachments. For valid image embeds, emit standard `image` tokens with percent-encoded path segments (preserving any trailing `#fragment`) so downstream HTML processing treats embeds identically to `![alt](path)`.
    *   **Wikilinks (`[[...]]`):** Unwrap `[[Target|Display Text]]`, `[[Target]]`, `[[Target#Section]]`, and `[[#Section]]` into plain display text (`Display Text` when aliased; `Target` when unaliased, or `Section` if `Target` is empty) and record a warning naming `<markdown_path>` and the verbatim `[[...]]` token.

### Phase 1B: DOM Extraction, Asset Resolution & Rewrite

Parse the rendered HTML body fragment once with BeautifulSoup (`html.parser`) and apply semantic transformations uniformly across Markdown, Obsidian embeds, and inline HTML:

*   **Comment-emptied `<p>` cleanup, title extraction (`# H1`), and in-place `p-summary`:** First remove `<p>` tags left empty after comment stripping (only whitespace and no child elements). Next, extract single-line plain text from the first `<h1>` element in document order (recording a validation error if absent or empty), capture its next non-whitespace, non-comment sibling before removing that `<h1>`, and warn if any additional `<h1>` elements remain. If that immediate sibling is a `<p>` tag containing non-empty text (automatically excluding image-only `<p><img ...></p>` blocks), add `"p-summary"` to its `class` list in place and record single-line `summary_text`; otherwise set `summary_text = ""` and emit a warning.
*   **Local image discovery, validation & resolution:**
    *   Classify each `<img>` tag's `src` in strict order:
        1.  **OS-anchored rejection:** Reject Windows drive-letter prefixes (`C:\...`, `C:/...`, `C:...`) and leading-backslash / UNC paths (`\...`, `\\...`) as validation errors before URI-scheme checks.
        2.  **Non-local skip:** Leave `<img>` elements with empty/whitespace `src`, protocol-relative `//` URLs, fragment/query-only values (`#anchor`, `?v=1`), or multi-character URI schemes (`http:`, `https:`, `data:`, etc.) untouched for copying and `u-photo` tagging.
        3.  **Site-relative (`/...`) resolution:** For single-leading-slash `/...` image paths, resolve `(source_root / decoded_path.lstrip("/"))` directly in `O(1)` when `--source-root` is provided; fail Phase 1 validation if `--source-root` is omitted or the file does not exist (never falling back to `--blog-dir`).
        4.  **Local relative & vault resolution:** Strip `?query` and `#fragment` (dropping `?query` on rewrite while preserving any `#fragment`), URL-unquote `%`-escapes, and normalize backslashes to `/`.
    *   Warn (without failing) on site-relative non-image links (`<a href="/...">`, excluding `//...`) so the author can verify they exist on the target site.
    *   Validate that `--vault-root` (when passed) is an existing directory. Resolve each local path in two explicit cases:
        1.  **Paths with a directory prefix:** Check relative to the `.md` file's parent directory first, then directly relative to `--vault-root` in `O(1)` (never walking the vault or falling back to an unrelated bare-filename match).
        2.  **Bare filenames:** Check relative to the `.md` file's parent directory first, then look up the filename case-insensitively in a lazy single-pass `--vault-root` bare-filename index (built at most once per run, pruning all dot-prefixed directories plus `venv` and `node_modules`).
    *   Validate every resolved local file against the reserved `index.html` guard, the supported image extension allowlist, and readability as a regular file. Report missing assets (with `--vault-root` guidance when omitted), ambiguous vault matches (listing all candidate paths deterministically), reserved-name errors, and non-image local files.
*   **Filename sanitization, deduplication & collision detection:**
    *   Sanitize destination basenames into lowercase ASCII, URL-safe POSIX filenames without leading dots or consecutive hyphens so on-disk filenames match `img[src]` directly. Fail validation if a sanitized filename collides with reserved `index.html` or a Windows-reserved device stem (`CON`, `PRN`, `AUX`, `NUL`, `COM1`–`COM9`, `LPT1`–`LPT9`).
    *   Deduplicate repeated references to the same canonical source file so it is copied once and every matching `<img>` shares the destination filename.
    *   Check distinct resolved source files for case-insensitive destination basename collisions within the current run; record a validation error listing the colliding target filename and every conflicting source path.
*   **Batch validation failure:** If Phase 1A or Phase 1B recorded any errors (missing `# H1`, invalid `--vault-root`, non-image embeds, OS-anchored paths, non-image local `<img>` targets, missing/ambiguous images, reserved filename conflicts, or destination basename collisions), raise a batch validation error reporting every issue before any disk writes occur.
*   **DOM rewrite & `Photo` collection:** Rewrite each local `img["src"]` to its sanitized relative POSIX filename (preserving any `#fragment`, dropping `?query`), add `"u-photo"` to its `class` list without duplication, collect [ssite/hentry.py](../../ssite/hentry.py) (`Photo`) entries for those local copied `u-photo` images via `photo_template(img, is_in_content=True)`, and serialize the body with `str(soup)` (never `prettify()` or [ssite/clean.py](../../ssite/clean.py)) so `<pre><code>` indentation and inline spacing stay intact.

### Phase 1C: Slug Derivation & Template Contract

*   **Slug derivation & overwrite check:** Sanitize the input filename stem into a lowercase, URL-safe, single-segment cross-platform slug (without stripping leading date prefixes), rejecting empty or Windows-reserved names. Compute `<blog-dir>/YYYY/MM/DD/<slug>/index.html` and exit non-zero if `index.html` already exists and `--force` is not set.
*   **Jinja2 render contract:** Render `template_path` with `FileSystemLoader` rooted at `template_path.parent` (supporting `{% extends %}` and `{% include %}`), `autoescape=True`, `StrictUndefined`, and `keep_trailing_newline=True`. Pass:
    *   `title`: `str` (auto-escaped plain text)
    *   `content`: `markupsafe.Markup` (enhanced article body HTML)
    *   `summary_text`: `str` (auto-escaped single-line plain text for `<meta name="description">`, `""` when absent)
    *   `published`: timezone-aware `datetime.datetime` (aligned with `YYYY/MM/DD`)
    *   `slug`: `str`
    *   `photos`: `tuple[ssite.hentry.Photo, ...]` (local copied `u-photo` images in document order, with `is_in_content=True`)
*   **Starter IndieWeb template (test fixture under `tests/data/`):**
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

### Phase 2: File-Level Disk Write & Advisory Checks

1.  Record whether `destination_dir` already exists, then create it if missing (`exist_ok=True`).
2.  Copy each resolved local asset into `<slug>/<sanitized_name>` using standard `shutil.copyfile` (skipping the copy if source and destination are already the same file on disk), and write `index.html` in UTF-8 with LF (`\n`) line endings (matching [ssite/header.py](../../ssite/header.py), [ssite/index.py](../../ssite/index.py), and [ssite/note.py](../../ssite/note.py)). On write failure, leave `destination_dir` intact without calling `shutil.rmtree` so unrelated sibling files remain untouched under `--force`.
3.  Parse `rendered_html` once with BeautifulSoup and invoke [ssite/hentry.py](../../ssite/hentry.py) (`extract_hentry(..., default_timezone=published_timezone)`) directly inside a `try/except` block (catching date-parsing exceptions as warnings) so missing `h-entry`, `e-content`, `p-name`, or `p-summary` warnings are surfaced without duplicating `extract_hentry`'s Microformats2 discovery logic and without blocking writing `index.html`.
4.  If `destination_dir` already existed prior to Phase 2, scan its direct child files (excluding `index.html`) against normalized local relative `src`, `href`, and `poster` references from the already-parsed `rendered_html` soup (case-insensitive comparison). Warn about any unreferenced sibling files so stale images from earlier draft runs are surfaced without deleting hand-added files.
5.  Emit all collected warnings via `logger.warning(...)` and print the created `index.html` path and copied image count to `stdout`.

## Alternatives Considered

### Alternative A: External Converters (`pandoc` or `obsidian-export`) Plus Manual Scaffolding

*   **Pros:** Adds zero code and zero dependencies to `ssite`; `pandoc` strips YAML frontmatter and converts Markdown to HTML.
*   **Cons:** Generic converters do not create `YYYY/MM/DD/<slug>/index.html`, render user Jinja2 templates, wire `u-photo` and `p-summary` Microformats2 markup, or resolve and sanitize vault images.
*   **Reason for Rejection:** Leaves directory layout, template rendering, vault asset copying, and Microformats2 wiring manual on every article.

### Alternative B: Reuse `ssite clean` on Exported HTML

*   **Pros:** Reuses an existing command ([ssite/clean.py](../../ssite/clean.py)) with no new dependencies.
*   **Cons:** `ssite clean` expects Google Docs HTML, strips all `class`, `id`, and `style` attributes (erasing `u-photo`, `p-summary`, `h-entry`, and `language-*`), wraps `<pre><code>` to 80 columns, and performs no Markdown parsing, templating, or asset copying.
*   **Reason for Rejection:** Incompatible with Markdown conversion and destroys the Microformats2 and code-block classes required by downstream `ssite` commands.

### Alternative C: Keep `.md` as Source of Truth with Repeatable HTML Regeneration (SSG Model)

*   **Pros:** Allows editing Markdown indefinitely and regenerating HTML on every change.
*   **Cons:** Requires tracking `.md` files inside the site repository, introduces source-vs-HTML drift once HTML is edited, and breaks `ssite`'s "Enhance; don't generate" architecture ([README.md](../../README.md)).
*   **Reason for Rejection:** Conflicts with the core architectural invariant that plain HTML in the site repository is the sole source of truth after scaffolding.

### Alternative D: Standard Markdown Only (No Obsidian Syntax or Vault Lookup)

*   **Pros:** Eliminates custom `markdown-it-py` rules and vault filesystem scanning.
*   **Cons:** Breaks bare-filename vault images, renders `![[image.png]]` and `[[wikilinks]]` as literal bracket syntax, and leaks private `%%comments%%` into published HTML.
*   **Reason for Rejection:** Fails the primary authoring workflow (CUJ 1), where Obsidian drafts routinely contain vault-stored images, embeds, wikilinks, and comments.

### Alternative E: Alternative Python Markdown Parsers (`mistune` v3, Python-Markdown) or Optional Extra (`ssite[markdown]`)

*   **Pros:** `mistune` v3 (BSD-3-Clause) and Python-Markdown (BSD-3-Clause) have zero transitive dependencies; gating Markdown behind `ssite[markdown]` keeps base installs smaller.
*   **Cons:** `mistune` v3 is not strictly CommonMark-compliant and carries major-version API churn risk; Python-Markdown implements the 2004 Markdown spec (4-space nested lists, no built-in strikethrough) and diverges from Obsidian rendering; an optional extra prevents running `uvx ssite article` without extra specifiers (`ssite[markdown]`).
*   **Reason for Rejection:** `markdown-it-py` (MIT, pure Python with only `mdurl` when `linkify` is disabled) matches CommonMark/GFM semantics used by Obsidian while keeping `uvx ssite article` usable out of the box.

### Alternative F: Name the Command `ssite render` (or `ssite post`) and Use `snake_case` Flags

*   **Pros:** `ssite render` describes Markdown-to-HTML conversion; `snake_case` flags (`--blog_dir`, `--published_date`) match legacy [ssite/note.py](../../ssite/note.py).
*   **Cons:** `render` implies a repeatable static-site-generator build step where `.md` remains the source of truth; `snake_case` flags diverge from recent `ssite` CLI flags (`--git-changed` in [ssite/header.py](../../ssite/header.py)) and standard POSIX long options.
*   **Reason for Rejection:** `ssite article` parallels `ssite note` by IndieWeb post type and signals one-time creation, while kebab-case flags maintain consistency with recent `ssite` CLI flags.

### Alternative G: Split `summary` Out of `content` Into a Separate Visible Template Variable

*   **Pros:** Allows templates to render the opening summary outside `.e-content` without duplicating paragraph 1.
*   **Cons:** Placing the summary outside `.e-content` causes [ssite/hentry.py](../../ssite/hentry.py) and `ssite syndicate rss` to drop paragraph 1 from `entry.content`.
*   **Reason for Rejection:** In-place `class="p-summary"` on the opening paragraph preserves full-body feeds in `e-content` while still exposing plain `summary_text` for `<meta name="description">`.

### Alternative H: Auto-Detect Enclosing `.obsidian/` Directory for Vault Lookup

*   **Pros:** Avoids passing `--vault-root` when running `ssite article` on a file inside a vault.
*   **Cons:** Upward directory traversal can match an unintended ancestor `.obsidian/` directory in nested folder layouts and hides which directory tree is being scanned for assets.
*   **Reason for Rejection:** Requiring `--vault-root` keeps filesystem scanning explicit, bounded, and predictable.

### Alternative I: Automatically Disambiguate Colliding Destination Image Filenames (`-2`/`-3`, Hash Suffix, or Parent Prefix)

*   **Pros:** Lets drafts referencing two distinct files with the same basename (`a/chart.png` and `b/chart.png`) succeed without renaming source images in the vault.
*   **Cons:** Sequential `-2`/`-3` suffixes depend on Markdown appearance order and swap filenames on reorder; content-hash suffixes leave stale `<stem>-<oldhash>.png` files behind when plots are edited before `--force`; minimal parent-path prefixes (`a-chart.png`, `b-chart.png`) add folder-disambiguation logic and change published URLs if vault folders are reorganized before `--force`.
*   **Reason for Rejection:** Failing upfront validation on distinct-file basename collisions avoids hidden filename rewriting, keeps copied filenames predictable under `--force`, and minimizes code complexity.

### Alternative J: Wipe `<slug>/` Under `--force`, Reuse `shutil.rmtree`, or Build Two-Pass Temp-File Staging

*   **Pros:** Wiping `<slug>/` guarantees zero stale images; two-pass temp-file staging with rollback reduces partial-state risk on mid-write I/O errors.
*   **Cons:** Wiping `<slug>/` or calling `shutil.rmtree` on failure risks destroying hand-edited HTML or unrelated sibling assets (`custom-diagram.svg`); bespoke temp-file staging adds Windows file-locking edge cases and diverges from every other writer in `ssite` ([ssite/header.py](../../ssite/header.py), [ssite/index.py](../../ssite/index.py), [ssite/note.py](../../ssite/note.py), [ssite/syndicate/rss.py](../../ssite/syndicate/rss.py)) for a single-user CLI targeting a git-backed repository.
*   **Reason for Rejection:** Upfront Phase 1 validation plus direct file-level writes and an unreferenced-sibling warning surface stale assets without risking sibling deletion or adding transaction machinery.

### Alternative K: Automatically Strip Leading `YYYY-MM-DD-` Date Prefixes from Draft Filenames

*   **Pros:** Prevents double-dated URLs (`YYYY/MM/DD/YYYY-MM-DD-slug/`) when a draft filename starts with a date.
*   **Cons:** Mutates filenames silently and breaks intentional date-bearing slugs (such as `2026-retrospective.md`).
*   **Reason for Rejection:** Preserving a predictable 1:1 mapping from filename stem to `<slug>` avoids silent URL rewrites.

### Alternative L: Delete `[[wikilinks]]` Completely or Warn Instead of Failing on `![[other-note]]` Embeds

*   **Pros:** Removing wikilinks avoids exposing private note titles; warning on `![[other-note]]` lets drafts with transclusions convert anyway.
*   **Cons:** Deleting `[[Target|display text]]` mid-sentence breaks prose grammar; allowing `![[other-note]]` with a warning risks publishing an article missing an entire embedded section.
*   **Reason for Rejection:** Unwrapping wikilinks to plain display text (with a warning) preserves readable prose, while failing on non-image `![[...]]` embeds prevents publishing incomplete articles.

### Alternative M: Ship a `ssite/templates/` Package Resource Now for Test Fixtures

*   **Pros:** Pre-positions starter templates inside the installed wheel ahead of a future `ssite init` command.
*   **Cons:** Contradicts the Non-Goal of shipping no built-in templates in this change, adds package-data configuration to [pyproject.toml](../../pyproject.toml), and ships unused files before `ssite init` exists.
*   **Reason for Rejection:** Keeping the starter article template under `tests/data/` satisfies integration testing without prematurely committing to a public template packaging API.

### Alternative N: Change `DEFAULT_TIMEZONE` Globally Across `ssite/hentry.py` and `ssite/note.py` Now

*   **Pros:** Gives `ssite article`, `ssite note`, and [ssite/hentry.py](../../ssite/hentry.py) one shared `America/Chicago` default immediately.
*   **Cons:** Mutating the existing `"America/Los_Angeles"` default in [ssite/hentry.py](../../ssite/hentry.py) and [ssite/note.py](../../ssite/note.py) shifts the resolved UTC instant of existing offset-naive posts 2 hours earlier (UTC offset `+2` hours) on the next `ssite index` or `ssite syndicate rss` run, forces edits across 5 unrelated files and test suites, and has no CLI override on `ssite index` or `ssite syndicate rss` for rollback.
*   **Reason for Rejection:** Because `ssite article` emits explicit ISO-8601 offsets in `dt-published`, keeping `ssite article`'s default timezone scoped locally avoids breaking legacy posts while deferring cross-command timezone consolidation to `ssite.toml`.

## Non-Functional Requirements

*   **Security & Privacy:**
    *   Strip Obsidian `%%comments%%` and leading YAML frontmatter before HTML output so private drafting notes and vault properties do not leak into published HTML.
    *   Render Jinja2 templates with `autoescape=True` and `StrictUndefined`, wrapping only the rendered article body `content` in `markupsafe.Markup` so plain-text `title`, `summary_text`, and `slug` remain auto-escaped in `<title>` and `<meta>` attributes. `content` is **not** XSS-sanitized: raw HTML in the author's local Markdown passes through intentionally under `html=True` (trusted local author input).
    *   Enforce the supported image extension allowlist on all local copied `<img>` assets, reject OS-anchored paths (including Windows drive prefixes and leading backslashes) before URI-scheme checks, and block destination filenames matching reserved `index.html` or Windows-reserved device names.
    *   Sanitize slugs to lowercase URL-safe, single-segment cross-platform paths and reject empty or Windows-reserved names before constructing `destination_dir`.
    *   Walk `--vault-root` with `followlinks=False` and prune all dot-prefixed directories (`.obsidian`, `.trash`, `.git`, `.stversions`, etc.) plus `venv` and `node_modules`.
*   **Performance:**
    *   Resolve directory-prefixed vault paths directly in `O(1)` without scanning `--vault-root`; build the bare-filename `--vault-root` index lazily at most once per invocation, and only when at least one bare-filename local image misses relative lookup next to the `.md` file, avoiding repeated `O(N_vault)` directory walks.
    *   Parse `rendered_html` at most once with BeautifulSoup for both the advisory `extract_hentry` check and the pre-existing-directory unreferenced-file scan.
*   **Portability & Compatibility:**
    *   Newly added core dependencies (`markdown-it-py` + `mdurl`, both MIT) are pure Python; the `ssite` test suite must pass without warnings under `uv run pytest -W error` on Python 3.11+ across Windows, macOS, and Linux.
    *   Read Markdown files with `encoding="utf-8-sig"` (handling Windows BOM and CRLF); write `index.html` with `encoding="utf-8", newline="\n"`; emit POSIX `/` paths in HTML `src` attributes; compare filenames case-insensitively with `.casefold()` so Windows and macOS behave identically.
*   **Rollout & Rollback Safety:**
    *   Existing commands (`ssite note`, `ssite index`, `ssite header`, `ssite syndicate rss`) remain backward-compatible; the fixes in [ssite/blog.py](../../ssite/blog.py), [ssite/syndicate/rss.py](../../ssite/syndicate/rss.py), and [ssite/header.py](../../ssite/header.py) add support for additional valid URL forms (`data:`, `mailto:`, `//`, `?query`, `#fragment`, and percent-encoded paths), `<a id="...">` anchors, and indented `<title>` tags without breaking standard relative paths or column-0 `<title>` tags.
    *   Upfront Phase 1 validation prevents validation or template failures from writing to disk; Phase 2 overwrites only `index.html` and newly copied image files under `--force` and never deletes pre-existing directories.

## Risks & Limits

| Risk / Limit | Impact | Mitigation |
| --- | --- | --- |
| **Mid-Phase-2 I/O failure (disk full, file lock)** | Because Phase 2 writes files sequentially with `shutil.copyfile` and `open(..., "w")` without multi-file transactions, an I/O failure mid-copy can leave a newly created directory with partial images or (under `--force`) newly copied images alongside the previous `index.html`. | Phase 1 verifies source readability, resolves all paths, and renders the full template before Phase 2 starts; Phase 2 never calls `shutil.rmtree`; target blogs are git-backed, allowing partial writes to be reverted with `git checkout` and `git clean`. |
| **Trusted local input & raw HTML passthrough (`html=True`)** | Raw `<script>`, inline event handlers, `.svg` scripts, or relative `../` image paths in a Markdown draft pass into the output site unmodified. | Explicitly scoped to trusted local author drafts (consistent with user-supplied Jinja2 templates in `ssite`). Extension allowlisting, OS-anchored path rejection, and reserved-name guards prevent accidental copying of non-image files or clobbering `index.html`. |
| **Lightweight frontmatter & Obsidian parser limits** | Without `PyYAML` or a cross-block comment state machine, (a) a draft starting at line 1 with a standalone horizontal rule `---` followed by another `---` later has its opening section treated as frontmatter, (b) mid-line `%%` spanning multiple blocks is not stripped across paragraph boundaries, and (c) an unescaped pipe character in `[[Target\|Alias]]` inside a GFM table cell splits the table column unless escaped with a backslash before the pipe. | Document these limits in [README.md](../../README.md); warn on unclosed `%%` delimiters; users preview the scaffolded HTML and can re-run with `--force` or edit `index.html` directly. |
| **Large vault indexing ceiling & in-memory buffering** | Single-pass `os.walk` over a very large `--vault-root` (tens of thousands of files) scales as `O(N_vault)`, and Phase 1 holds the rendered HTML and BeautifulSoup tree in memory. | Subfolder vault paths resolve in `O(1)`; vault indexing runs lazily only when a bare filename misses relative lookup, skips dot-prefixed/venv/`node_modules` subtrees, and targets single-article drafts. |
| **Custom template `extract_hentry` edge cases** | A custom template placing non-ISO text inside `.dt-published` causes [ssite/hentry.py](../../ssite/hentry.py) (`extract_hentry`) to raise `ValueError`, `OverflowError`, or `ParserError`. | Wrap the advisory `extract_hentry` call in `try/except` and convert parsing failures into warnings so rendering never blocks writing `index.html`. |

## Additional Resources

*   [README.md](../../README.md) — `ssite` principles ("Enhance; don't generate") and CLI usage
*   [ssite/note.py](../../ssite/note.py) — sibling one-time post scaffolding command
*   [ssite/hentry.py](../../ssite/hentry.py) — Microformats2 extraction (`h-entry`, `p-name`, `e-content`, `e-summary`/`p-summary`, `Photo`, `photo_template`, `extract_plain_text`, `extract_hentry`)
*   [ssite/index.py](../../ssite/index.py) — index/feed generator and `jinja2.Environment(autoescape=True)` + `Markup` render-boundary pattern
*   [ssite/header.py](../../ssite/header.py) — validate-then-write pattern, kebab-case `--git-changed` flag, and `<title>` header boundary detection
*   [ssite/blog.py](../../ssite/blog.py) and [ssite/syndicate/rss.py](../../ssite/syndicate/rss.py) — local image path resolution and RSS syndication
*   [docs/designs/photo_tile_note_index.md](./photo_tile_note_index.md) and [docs/designs/modernize_ssite_python_311_315.md](./modernize_ssite_python_311_315.md) — prior `ssite` design docs

## Future Improvements

*   **`ssite.toml` configuration file, target site root & timezone consolidation:** Load shared defaults (default timezone unified across `ssite article`, `ssite note`, and [ssite/hentry.py](../../ssite/hentry.py), target site root separate from `--blog-dir` for blogs hosted under subpaths like `/blog`, default `--blog-dir`, default `--vault-root`, and default author metadata) from an `ssite.toml` file resolved across the blog directory, current working directory, and global user config.
*   **Standardized YAML frontmatter parsing:** Read recognized frontmatter fields (such as fallback publish date when `--published-date` is omitted, author metadata falling back to `ssite.toml`, or explicit summary/title overrides) instead of unconditionally stripping all frontmatter.
*   **`ssite init` subcommand:** Add an initialization command that generates a starter `ssite.toml` and starter Jinja2 templates (promoting the starter article template fixture from `tests/data/` into a shipped package resource when `ssite init` is designed).

--------------------------------------------------------------------------------

## Detailed Implementation Plan

The work is structured into three incremental build-and-test checkpoints within a **single PR**. Each checkpoint leaves the repository buildable with `uv run pytest -W error` passing before the next step begins.

### Checkpoint 1: Core Dependency & Downstream Compatibility Fixes

#### 1. [pyproject.toml](../../pyproject.toml) (Modify)

*   **Type / Scope:** Packaging & Dependency Configuration
*   **Proposed Changes:** Add `"markdown-it-py"` (MIT, pure Python; sole transitive dependency `mdurl`, MIT) to `[project].dependencies`. Keep newly added core dependencies pure Python (no `PyYAML`, no `linkify-it-py`, no native extensions) so `uvx ssite` installs without a compiler on Python 3.11+ across Windows, macOS, and Linux. Do not add `[tool.setuptools.package-data]` since starter templates remain under `tests/data/`. *(Note: `uv.lock` is gitignored and regenerated locally via `uv lock` / `uv sync`.)*

#### 2. [ssite/blog.py](../../ssite/blog.py) (Modify)

*   **Type / Scope:** Shared Blog Path & URL Resolution Utilities (stdlib-only)
*   **Proposed Changes:**
    *   Add helper `is_external_or_scheme_url(target_path: str) -> bool`: strips whitespace, parses with `parsed = urllib.parse.urlsplit(raw)`, and returns `True` if `raw.startswith("//")`, `bool(parsed.netloc)`, or `len(parsed.scheme) > 1` (covering `http:`, `https:`, `data:`, `mailto:`, `tel:`, `file:`, etc., without treating single-letter Windows drive prefixes as URI schemes).
    *   Update `calculate_filepath(site_root_path, content_path, target_path)`:
        *   Strip whitespace; return `None` if empty or `is_external_or_scheme_url(raw)` is `True`.
        *   Parse `parsed = urllib.parse.urlsplit(raw)` and decode `decoded_path = urllib.parse.unquote(parsed.path)`. Return `None` if `decoded_path` is empty (handling fragment-only `#top` and query-only `?v=1`).
        *   If `decoded_path.startswith("/")`, return `os.path.join(site_root_path, decoded_path.lstrip("/"))`; otherwise return `os.path.join(os.path.dirname(content_path), decoded_path)`.
    *   Update `calculate_absolute_url(prefix, site_root_path, content_path, target_path)`:
        *   Replace `if "://" in target_path:` with `if is_external_or_scheme_url(target_path): return target_path`, so `data:`, `mailto:`, `tel:`, and `//` URLs are returned unchanged by `ssite index` and `ssite syndicate rss`.

#### 3. [ssite/syndicate/rss.py](../../ssite/syndicate/rss.py) (Modify)

*   **Type / Scope:** RSS URL Rewriting Guard
*   **Proposed Changes:** In `replace_urls_with_absolute`, guard `link["href"]`, `source["src"]`, and `video["poster"]` accesses with `has_attr(...)` (matching [ssite/index.py](../../ssite/index.py)) so raw HTML anchors lacking `href` (such as `<a id="sec-1"></a>`) do not raise `KeyError`.

#### 4. [ssite/header.py](../../ssite/header.py) (Modify)

*   **Type / Scope:** Indented `<title>` Header Boundary Support
*   **Proposed Changes:** Update `end_prog = re.compile("<title>")` in `replace_header` to `end_prog = re.compile(r"^\s*<title>")` so custom article templates with indented `<title>` tags work with `ssite header` while preserving existing behavior for unindented files.

#### 5. [tests/blog_test.py](../../tests/blog_test.py) & [tests/header_test.py](../../tests/header_test.py) (Modify)

*   **Type / Scope:** Unit Tests (`ssite/blog.py` and `ssite/header.py`)
*   **Proposed Changes:**
    *   In [tests/blog_test.py](../../tests/blog_test.py): add unit tests for `is_external_or_scheme_url`, `calculate_filepath` (`data:` -> `None`, `file:///etc/passwd` -> `None`, `//cdn.example.com/a.png` -> `None`, `#top` / `?v=1` -> `None`, `img.png#center` -> strips `#center`, `img.png?v=1` -> strips `?v=1`, `my%20img.png` -> unquotes to `my img.png`, `/%2Fetc/passwd` -> stays under `site_root_path`), and `calculate_absolute_url` (`data:`, `mailto:`, and `//` URLs returned unchanged).
    *   In [tests/header_test.py](../../tests/header_test.py): add unit test verifying `replace_header` accepts indented `  <title>...</title>` lines and preserves the `<title>` line verbatim.

*   **Checkpoint 1 Verification:** Run `uv lock`, `uv sync`, and `uv run pytest -W error` (confirming `uv sync` installs only `markdown-it-py` and `mdurl` with zero native-extension builds, and all existing and new Checkpoint 1 tests pass).

---

### Checkpoint 2: `ssite article` Pipeline, CLI Registration & Integration Tests

#### 6. [ssite/article.py](../../ssite/article.py) (Create)

*   **Type / Scope:** Core Article Scaffolding Module (`ssite article`)
*   **Proposed Changes:** Implement the two-phase article pipeline (Phase 1: Markdown rendering, HTML DOM processing, validation, and template rendering with no filesystem writes; Phase 2: file-level disk writes and advisory checks) with modular helper functions and frozen dataclasses:
    *   **Module docstring:** First line `"Create a new article-type post from Markdown."` (displayed by `ssite --help` via `ssite.cli._module_help`).
    *   **Constants & exceptions:**
        *   `DEFAULT_ARTICLE_TIMEZONE = "America/Chicago"`
        *   `_SUPPORTED_IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".avif"})`
        *   `_VAULT_IGNORED_NON_DOT_DIRS = frozenset({"venv", "node_modules"})` (pruning rule skips all `d.startswith(".")` plus `_VAULT_IGNORED_NON_DOT_DIRS`)
        *   `_WINDOWS_RESERVED_NAMES = frozenset({"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))})`
        *   `_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:")`
        *   `ArticleValidationError(Exception)` storing `errors: tuple[str, ...]` and calling `super().__init__("\n".join(errors))` for batch reporting.
    *   **Frozen dataclasses:**
        *   `ArticleAsset(source_path: Path, dest_filename: str)`
        *   `RenderedArticle(title: str, content: str, summary_text: str, photos: tuple[hentry.Photo, ...], assets: tuple[ArticleAsset, ...], warnings: tuple[str, ...])`
        *   `CreatedArticle(index_path: Path, copied_assets: tuple[ArticleAsset, ...])`
    *   **Datetime helper:**
        *   `parse_published_datetime(published_date: str | None, published_timezone: str = DEFAULT_ARTICLE_TIMEZONE) -> datetime.datetime`: if `published_date` is non-empty, parse with `dateutil.parser.parse(published_date)` under `warnings.catch_warnings()` treating `dateutil.parser.UnknownTimezoneWarning` as `ValueError`; if the parsed datetime already has `tzinfo is not None`, return it immediately (ignoring `published_timezone`); otherwise attach `ZoneInfo(published_timezone)`. If `not published_date`, resolve `tz = ZoneInfo(published_timezone)` and return `datetime.datetime.now(tz).replace(microsecond=0)`.
    *   **Phase 1A functions:**
        *   `strip_frontmatter(text: str) -> str`: normalizes `\r\n` and `\r` to `\n`. If line 0 matches `^---[ \t]*$`, scans for the first subsequent line matching `^(?:---|\.\.\.)[ \t]*$` and returns the remaining text after that closing line. If no closing delimiter is found, returns the newline-normalized text unchanged.
        *   `build_markdown_parser(markdown_path: str, warnings: list[str], errors: list[str]) -> markdown_it.MarkdownIt`: instantiates `MarkdownIt("commonmark", {"html": True, "breaks": False}).enable(["table", "strikethrough"])` and registers custom rules outside code spans and fenced code blocks:
            *   **Ruler placement:** Register block `%%` rule via `md.block.ruler.before("paragraph", "obsidian_comment_block", ..., {"alt": ["paragraph", "reference", "blockquote", "list"]})` (running after `"fence"` and `"code"`, able to interrupt open paragraphs; return `True` immediately on `if silent:` after matching the opening `^%%[ \t]*$` line). Register inline rules (`obsidian_comment_inline`, `obsidian_embed`, `obsidian_wikilink`) via `md.inline.ruler.before("link", ...)` (running after `"escape"` and `"backticks"`, and before `"link"` and `"image"`).
            *   **`silent` guard:** All inline rules guard `warnings.append(...)` and `errors.append(...)` behind `if not silent:` so lookahead passes never duplicate diagnostics.
            *   **Obsidian comments (`%%...%%`):** Block rule strips blocks starting on a `^%%[ \t]*$` line through the next `^%%[ \t]*$` line (or EOF if unclosed, appending an unclosed-comment warning naming `markdown_path`). Inline rule strips `%%...%%` spans within the inline string (if unclosed, leaves literal and appends an unclosed-comment warning naming `markdown_path` when `not silent`).
            *   **Obsidian embeds (`![[...]]`):** Ignore empty `![[]]`. Split body on `|` and trim whitespace around segments. To preserve filenames containing `#` (such as `![[Chart #1.png]]`), first check whether the raw target's lowercased suffix is in `_SUPPORTED_IMAGE_EXTENSIONS` (if so, `path_part = raw_target` and `fragment_part = ""`); otherwise split on `#` (`maxsplit=1`) into `(path_part, fragment_part)` and check `path_part`'s lowercased suffix against `_SUPPORTED_IMAGE_EXTENSIONS`.
                *   For non-image targets, append `f"{markdown_path}: Unsupported non-image Obsidian embed: {raw_token}"` to `errors` (when `not silent`) and emit no HTML.
                *   For image targets, inspect post-target segments: if the final segment matches `^\d+(?:[xX]\d+)?$`, parse `width` (and `height` when `x`/`X` is present) and join any intermediate segments with `"|"` as `alt_text`; otherwise join all post-target segments with `"|"` as `alt_text`. Encode `encoded_src = urllib.parse.quote(path_part, safe="/") + (f"#{fragment_part}" if fragment_part else "")` so literal `#`, `?`, and `%` in filenames survive Phase 1B `urlsplit` + `unquote`. Emit an `image` token with `token.attrSet("src", encoded_src)`, optional `width`/`height` attrs, and **`token.children = [Token("text", "", 0, content=alt_text)]`** (required because `RendererHTML.image` overwrites `attrs["alt"]` from `token.children`).
            *   **Obsidian wikilinks (`[[...]]`):** Ignore empty `[[]]`. Split body on `|` (`maxsplit=1`) and trim whitespace: if aliased, `display_text = alias`; otherwise split on `#` (`maxsplit=1`) and use `target` if non-empty else `section` (so `[[Target#Section]]` -> `"Target"`, `[[#Section]]` -> `"Section"`). Emit a `text` token with `display_text` and (when `not silent`) append `f'{markdown_path}: Unwrapped Obsidian wikilink {raw_token} to plain text "{display_text}"'` to `warnings`.
    *   **Phase 1B functions:**
        *   `sanitize_filename(filename: str) -> str`: lowercases extension; normalizes stem to lowercase ASCII (`[a-z0-9._-]`), replacing non-ASCII or disallowed characters and whitespace runs with `-`, collapsing consecutive `-` into a single `-`, trimming leading/trailing `-` and `.` (fallback `"image"` if empty), and reattaching the lowercased extension. Raises `ValueError` if the resulting filename is `"index.html"` (case-insensitively) or if its stem (before the first `.`) matches `_WINDOWS_RESERVED_NAMES`.
        *   `sanitize_slug(stem: str) -> str`: normalizes to lowercase ASCII (`[a-z0-9._-]`), collapsing runs of whitespace or disallowed characters to `-`, trimming leading/trailing `-` and `.`, without stripping leading `YYYY-MM-DD-` date prefixes. Raises `ValueError` if the result is empty, `.`, `..`, contains `/` or `\`, or matches `_WINDOWS_RESERVED_NAMES` (on the base before `.`).
        *   `build_vault_index(vault_root: Path) -> dict[str, list[Path]]`: single-pass `os.walk(vault_root, followlinks=False)` (invoked lazily by `enhance_article_html` only when a bare filename misses relative lookup), pruning `dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in _VAULT_IGNORED_NON_DOT_DIRS)` and iterating `sorted(files)`. Indexes regular files by `filename.casefold() -> sorted list[Path]` (detecting case-only filename collisions on case-sensitive filesystems).
        *   `resolve_local_image(raw_src: str, markdown_path: Path, vault_root: Path | None, get_vault_index: Callable[[], dict[str, list[Path]]]) -> tuple[Path | None, str | None, str]`:
            *   Splits `raw_src` with `urllib.parse.urlsplit`; extracts `fragment = f"#{parsed.fragment}" if parsed.fragment else ""` (dropping `parsed.query`) and `decoded_path = urllib.parse.unquote(parsed.path).replace("\\", "/")`.
            *   Strips leading `./` segments into `normalized_path` (returning `(None, error_message, fragment)` immediately if `not normalized_path`).
            *   Checks `(markdown_path.parent / normalized_path)` first (must exist and be a regular file).
            *   If not found and `vault_root` is `None`: returns `(None, error_message, fragment)`, where `error_message` names the checked relative path and suggests `--vault-root`.
            *   If not found and `vault_root` is set: if `"/" in normalized_path`, checks `(vault_root / normalized_path)` directly in `O(1)` (must be an existing regular file; no bare-filename fallback); otherwise calls `get_vault_index()` and looks up `normalized_path.casefold()`. Returns the single match, an ambiguous-match error listing all sorted candidate paths, or a missing-file error listing searched locations.
        *   `enhance_article_html(html_fragment: str, markdown_path: Path, vault_root: Path | None, warnings: list[str], errors: list[str]) -> RenderedArticle`: parses `html_fragment` with `bs4.BeautifulSoup(html_fragment, "html.parser")` and executes in order:
            *   **Vault root check:** If `vault_root is not None` and not `vault_root.is_dir()`, appends a validation error naming `vault_root`.
            *   **Comment-emptied `<p>` cleanup:** Removes `<p>` tags containing only whitespace and no descendant tags **before** inspecting `<h1>` siblings so `.decompose()` never severs `.next_sibling`.
            *   **Title & `<h1>` extraction:** Finds the first `<h1>` in document order; captures its next non-whitespace, non-`bs4.Comment` sibling before calling `first_h1.decompose()`. Extracts single-line `title = re.sub(r"\s+", " ", hentry.extract_plain_text(first_h1)).strip()` (recording a validation error if `<h1>` is absent or `title` is empty). Appends a warning if any extra `<h1>` tags remain.
            *   **In-place `p-summary`:** If the captured sibling is a `<p>` tag with non-empty single-line text `summary_text = re.sub(r"\s+", " ", hentry.extract_plain_text(p)).strip()`, appends `"p-summary"` to `p["class"]` without duplication; otherwise sets `summary_text = ""` and appends a warning.
            *   **Local `<img>` discovery & validation:** Holds a lazy local `vault_index: dict[str, list[Path]] | None = None` closure for `get_vault_index`. Iterates over all `<img>` tags in document order:
                1.  If `_WINDOWS_DRIVE_RE.match(raw)` or `raw.startswith("\\")`: appends an OS-anchored path validation error and continues.
                2.  If `not raw`, `raw.startswith("/")`, `blog.is_external_or_scheme_url(raw)`, or `not urllib.parse.urlsplit(raw).path`: leaves the `<img>` untouched (no copying, no `u-photo`) and continues.
                3.  Calls `resolve_local_image(...)`. If resolved: checks `sanitize_filename(resolved.name)` first (catching `ValueError` for reserved `index.html` or Windows-reserved stems), verifies `resolved.suffix.lower() in _SUPPORTED_IMAGE_EXTENSIONS`, and verifies the file is readable (`open(resolved, "rb").close()`), recording all failures in `errors`.
            *   **Deduplication & collision detection:** Deduplicates resolved sources by `resolved.resolve()`. Groups distinct canonical source paths by `dest_filename.casefold()`; if any group has >1 distinct source file, appends a collision error naming `dest_filename` and all conflicting source paths.
            *   **Batch validation gate:** If `errors` is non-empty, raises `ArticleValidationError(tuple(errors))`.
            *   **DOM rewrite & `Photo` collection:** For each local `<img>`, sets `img["src"] = f"{dest_filename}{fragment}"`, adds `"u-photo"` to `img["class"]` without duplication, and collects `hentry.photo_template(img, is_in_content=True)`. Returns `RenderedArticle` with `content=str(soup)` (never calling `soup.prettify()`).
    *   **Phase 1C & Phase 2 functions:**
        *   `render_article_template(template_path: Path, article: RenderedArticle, published: datetime.datetime, slug: str) -> str`: loads template with `jinja2.Environment(loader=jinja2.FileSystemLoader(str(template_path.parent)), autoescape=True, undefined=jinja2.StrictUndefined, keep_trailing_newline=True)` and renders with `title=article.title`, `content=markupsafe.Markup(article.content)`, `summary_text=article.summary_text`, `published=published`, `slug=slug`, and `photos=article.photos`.
        *   `check_rendered_hentry(rendered_soup: bs4.BeautifulSoup, rel_index_path: str, published: datetime.datetime, published_timezone: str, expect_summary: bool) -> list[str]`: invokes `hentry.extract_hentry(rel_index_path, published, rendered_soup, default_timezone=published_timezone)` directly inside `try/except (ValueError, OverflowError, dateutil.parser.ParserError)` (returning a warning string on exception). Lets `extract_hentry` emit its own missing-`h-entry`, missing-`e-content`, and path-date mismatch warnings without duplicating DOM queries. When `parsed is not None`, returns warnings if `not parsed.name` or (`expect_summary` is `True` and `not parsed.summary`). `rel_index_path` uses POSIX format `YYYY/MM/DD/<slug>/index.html` relative to `blog_dir`.
        *   `find_unreferenced_files(destination_dir: Path, rendered_soup: bs4.BeautifulSoup) -> list[str]`: extracts `src`, `href`, and `poster` attributes from `rendered_soup`. For each value, strips whitespace; skips empty values, `#anchor`, leading `/`, and values where `blog.is_external_or_scheme_url(v)` is `True`; strips `?query`/`#fragment`, unquotes `%`-escapes, normalizes `./` via `posixpath.normpath`, and skips empty or `..`-escaping paths; collects results into a `.casefold()` set. Iterates direct child regular files of `destination_dir` (`destination_dir.iterdir()`, excluding `index.html`) and returns sorted filenames whose `.casefold()` is not in the referenced set.
        *   `create_article(template_path: Path, markdown_path: Path, published: datetime.datetime, published_timezone: str = DEFAULT_ARTICLE_TIMEZONE, blog_dir: Path = Path("."), vault_root: Path | None = None, force: bool = False) -> CreatedArticle`:
            *   **Phase 1 (no filesystem writes):** Reads `markdown_path` with `encoding="utf-8-sig"`, runs Phase 1A, 1B, and 1C, derives `slug = sanitize_slug(markdown_path.stem)`, and raises `FileExistsError` naming `index_path` and suggesting `--force` if `index_path.exists()` and `not force`.
            *   **Phase 2 (file-level writes & advisory checks):** Records `existed = destination_dir.exists()` and creates `destination_dir` (`mkdir(parents=True, exist_ok=True)`). Copies each `ArticleAsset` via `shutil.copyfile(asset.source_path, dest_path)` (skipping when `dest_path.exists() and os.path.samefile(asset.source_path, dest_path)`), writes `index_path` (`encoding="utf-8", newline="\n"`), and never calls `shutil.rmtree`. Parses `rendered_html` once with BeautifulSoup; calls `check_rendered_hentry(...)`; if `existed` is `True`, calls `find_unreferenced_files(destination_dir, rendered_soup)` and appends a warning if non-empty. Logs all warnings via `logger.warning` and returns `CreatedArticle(index_path=index_path, copied_assets=article.assets)`.
        *   `add_cli_args(parser)` and `main(args)`: registers `--blog-dir`, `--published-date`, `--published-timezone` (default `DEFAULT_ARTICLE_TIMEZONE`), `--vault-root`, `--force`, and positional `template_path`, `markdown_path`. Catches `(ArticleValidationError, FileExistsError, ValueError, dateutil.parser.ParserError, zoneinfo.ZoneInfoNotFoundError, jinja2.TemplateError, OSError)`: logs each item in `exc.errors` for `ArticleValidationError` (or `str(exc)` for other exceptions) via `logger.error`, and exits via `sys.exit(1)`. On success, prints `f"Created {result.index_path} (copied {len(result.copied_assets)} image(s))"` to `stdout`.

#### 7. [ssite/cli.py](../../ssite/cli.py) (Modify)

*   **Type / Scope:** CLI Entrypoint & Subcommand Wiring
*   **Proposed Changes:** Import `article`, register subparser `"article"` using `_module_help(article)` and `article.add_cli_args(article_parser)`, and dispatch `args.command == "article"` to `article.main(args)`.

#### 8. [tests/data/templates/article.html.jinja2](../../tests/data/templates/article.html.jinja2) (Create)

*   **Type / Scope:** Integration Test Template Fixture
*   **Proposed Changes:** Add the starter IndieWeb article Jinja2 template (with 2-space indented `<title>`, `<meta name="description">`, `article.h-entry`, `h1.p-name`, `time.dt-published`, `div.e-content`) used for end-to-end tests across `article`, `header`, `index`, and `syndicate rss`.

#### 9. [tests/article_test.py](../../tests/article_test.py) (Create)

*   **Type / Scope:** Unit & End-to-End Integration Tests
*   **Proposed Changes:** Add unit and integration tests covering:
    *   Frontmatter stripping (`---` and `...` delimiters, UTF-8 BOM + CRLF, unclosed `---` preserved as `<hr>`).
    *   Obsidian rules: inline and block `%%comments%%` stripped (including a `%%` block immediately after a paragraph with no blank line, and warnings on unclosed inline/block `%%`); `%%...%%`, `![[...]]`, and `[[...]]` inside fenced code blocks and inline code spans untouched; `![[img.png]]`, `![[img.png|400]]`, `![[img.png#center]]`, and `![[Chart #1.png]]` rendered as `<img class="u-photo" ...>` with `alt=""` (and `width` on `400`), while `![[img.png|Alt]]` and `![[img.png|Alt|400x300]]` render with `alt="Alt"` (and `width`/`height`); `[[Target]]`, `[[Target|Display]]`, `[[Target#Section]]`, and `[[#Section]]` unwrapped to plain display text with verbatim-token warnings (even when a `[Target]: ...` reference definition exists); non-image `![[Other Note]]` / `![[doc.pdf]]` failing with verbatim-token errors; `silent=True` lookahead not duplicating warnings.
    *   Title & in-place `p-summary`: first `# H1` extracted (single-line) and removed; extra `# H1` warnings; missing/empty `# H1` failure; comment-emptied `<p>` pruned before sibling lookup so adjacent text `<p>` is tagged with `class="p-summary"` and single-line `summary_text` (including `<br>` collapsed to space); leading image-only `<p><img ...></p>` or `<h2>` not tagged (warning emitted).
    *   Asset resolution, guards, sanitization & collisions: relative lookup (including `../images/chart.png`); direct `O(1)` vault subfolder lookup without walking vault; lazy bare-filename `--vault-root` lookup skipping dot-prefixed directories (`.obsidian`, `.trash`, `.git`, `.stversions`), `venv`, and `node_modules`; nonexistent `--vault-root` error; directory-prefixed path not falling back to bare filename; batch failure reporting missing/ambiguous/non-image (`![](notes.txt)`) targets and `--vault-root` guidance; OS-anchored Windows drive (`C:\a.png`, `C:a.png`) and UNC (`\\srv\a.png`) paths rejected before URI-scheme skipping; reserved `index.html` and Windows-reserved (`CON.png`) targets rejected; space/uppercase/percent-encoded/dot-prefixed filenames sanitized (`Pasted%20image%201.png` -> `pasted-image-1.png`, `..png` -> `image.png`); duplicate references to same source deduplicated; distinct-source basename collisions (including `Chart.png` vs. `chart.png`) failing before writing to disk; external `https://`, `//`, `data:`, `/abs.png`, and `#anchor` skipped for copying and `u-photo`; `RenderedArticle.photos` containing `hentry.Photo` instances (`is_in_content=True`) for local copied images only.
    *   Datetime parsing, slug validation, overwrite & `--force` safety: `parse_published_datetime` with explicit offset (ignoring `--published-timezone`), naive date string, `None`/`""`, invalid timezone, invalid date, and unrecognized timezone abbreviation (`UnknownTimezoneWarning`); URL-unsafe and Windows-reserved slugs rejected; existing `index.html` fails without `--force`; invalid `--published-date`/`--published-timezone` exit with status 1 and log an error (without a traceback); failed `--force` run (missing image or `StrictUndefined` template error) leaves pre-existing `index.html` and unrelated sibling files unchanged; successful `--force` overwrites `index.html` and copied images (skipping `shutil.copyfile` when source and destination are the same file), preserves unrelated sibling files, and logs a warning naming unreferenced direct sibling files (case-insensitive via `.casefold()`, normalizing `./` and `#fragment`); no unreferenced-file warning on new directories.
    *   Jinja2 contract & HTML formatting: `autoescape=True` escapes `&`/`<` in `title`/`summary_text` while keeping `content` safe `Markup`; `{% include %}` resolves relative to template directory; `StrictUndefined` fails on mistyped variable; `keep_trailing_newline=True` preserves final `\n`; `<pre><code>` indentation and inline spacing preserved; output written with LF (`\n`); advisory `check_rendered_hentry` warns on missing `h-entry`, missing `e-content`, or unparseable `dt-published` without blocking writing `index.html`.
    *   Full pipeline integration using [tests/data/templates/article.html.jinja2](../../tests/data/templates/article.html.jinja2): run `ssite article` → `ssite.header.replace_header` (with indented `<title>`) → `ssite.index.extract_summary` (verifying `name`, `published` in `America/Chicago`, `summary`, full `content` with paragraph 1, preserved `data:`/`mailto:`/`//` URLs, and `photos`) → `ssite.syndicate.rss.syndicate_images` and `replace_urls_with_absolute` (with stubbed `PIL` and monkeypatched `rss.resize_image` matching [tests/cli_test.py](../../tests/cli_test.py), confirming sanitized local images—including `#fragment` and alongside a `data:` URI and `<a id="sec-1"></a>`—resolve and open without error).

#### 10. [tests/cli_test.py](../../tests/cli_test.py) (Modify)

*   **Type / Scope:** CLI Help Tests
*   **Proposed Changes:** Assert `"article"` appears in `ssite --help` and add an `ssite article --help` exit-0 check (leaving existing timezone assertions untouched).

*   **Checkpoint 2 Verification:** Run `uv run pytest -W error`, `uv run ssite --help`, and `uv run ssite article --help`.

---

### Checkpoint 3: Documentation & Manual Smoke Verification

#### 11. [README.md](../../README.md) (Modify)

*   **Type / Scope:** User Documentation
*   **Proposed Changes:** Document `ssite article` usage, kebab-case flags (including `--published-timezone` defaulting to `America/Chicago`), the one-time scaffolding workflow (generated HTML is edited directly as source), template context variables (`title`, `content`, `summary_text`, `published`, `slug`, `photos` as `hentry.Photo` objects) with HTML autoescaping rules, Obsidian syntax behavior (`![[img]]`, `[[wikilinks]]`, `%%comments%%`, `--vault-root`), known parser limits (leading `---` HRs, cross-block `%%` comments, escaping pipes in GFM table wikilinks), and a minimal starter IndieWeb article template.

*   **Checkpoint 3 Verification (Full Verification Plan):**
    *   **Dependency Resolution & Sync:** `uv lock` and `uv sync` succeed with zero native-extension builds and only `markdown-it-py` + `mdurl` added.
    *   **Unit & Integration Tests (Strict Warnings):** `uv run pytest -W error` passes all existing and new tests across all suites (`article_test.py`, `blog_test.py`, `cli_test.py`, `hentry_test.py`, `index_test.py`, `header_test.py`, `clean_test.py`, `rmblock_test.py`).
    *   **CLI Help Check:** `uv run ssite --help` lists `article`, and `uv run ssite article --help` exits 0 and lists all documented kebab-case flags and positional arguments.
    *   **End-to-End Manual Smoke Check:** Run `uv run ssite article --blog-dir <tmp-dir> --vault-root <vault> <template> <obsidian-draft.md>`, verify verbatim wikilink warnings and sanitized image copies, test `--force` re-run with an extra sibling file (verifying the unreferenced-file warning), and run `uv run ssite index` and `uv run ssite header` on the generated `index.html`.
