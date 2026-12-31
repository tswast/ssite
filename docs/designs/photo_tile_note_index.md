# Photo-Tile Note Index & `HEntry` Metadata Extraction

*   **Author:** Tim Swena
*   **Status:** Proposed
*   **Date:** 2026-12-30

--------------------------------------------------------------------------------

## Overview

Static blogs maintained with `ssite index` (see [README.md](../../README.md)) often combine long-form titled articles with short, untitled visual notes (such as pixel art, animated GIFs, or single-image posts). Today, the separate consumer site repository `blog.bananajuice.tech` renders every post in `index.html` as a full-width list item—repeating the date, a hardcoded author block, note text, and image block for each visual note—creating a tall, slow-to-scan column.

This design covers two coordinated parts while preserving `ssite`'s "Enhance; don't generate" principle (no separate build directories and no disk-generated thumbnail files):

1.  **Metadata extraction and safe HTML rendering in `ssite` ([ssite/hentry.py](../../ssite/hentry.py), [ssite/index.py](../../ssite/index.py), and [ssite/syndicate/rss.py](../../ssite/syndicate/rss.py)):** Unify `HEntry`, `Author`, and `Photo` as frozen dataclasses; extract `p-author` / `h-card` metadata and plain-text `content_text`; harden `p-name` and `p-content` extraction; expand descendant `u-photo` discovery while pruning nested [Microformats2](https://microformats.org/wiki/microformats2) (`h-*`) subtrees; and enable HTML autoescaping for HTML targets in `ssite index` while marking `content` and `summary` as safe HTML at the render boundary.
2.  **Pure-CSS Flexbox photo-tile index pattern for consumer sites (applied to `blog.bananajuice.tech`):** Render untitled notes with images (`not entry.name and entry.photos`) as a wrapping, reverse-chronological flow of center-cropped `128px × 128px` square image links (6 tiles across inside an `808px` index container on desktop, stepping down on narrower viewports, one lazy-loaded tile per image, with truncated note text, author name, and date in the hover `title`), while keeping titled articles and text-only notes at 100% container width across every viewport.

## The Problem

A site author using `ssite index` wants image-centric untitled notes to flow side-by-side as compact square image links while leaving text-first titled articles and text-only notes as full-width rows. Attempting to build this in an `index.html.jinja2` template today hits four gaps in `ssite`:

*   **No author extraction:** [ssite/hentry.py](../../ssite/hentry.py) does not parse `p-author` or `h-card` markup from posts. Consumer templates must hardcode author names, links, and avatars—which has already caused drift in `blog.bananajuice.tech` (the index template hardcodes `Tim Swast`, while newer posts identify the author as `Tim Swena`) and limits reuse by other `ssite` users.
*   **No plain-text content field and disabled HTML autoescaping:** `HEntry.content` contains raw HTML markup (such as `<a href="...">` links and `<code>` tags). Placing raw HTML inside an HTML `title="..."` attribute exposes markup to readers, and because [ssite/index.py](../../ssite/index.py) compiles templates with `autoescape=False`, unescaped quotes or ampersands break HTML attributes.
*   **Fragile `p-name` and `p-content` extraction:** [ssite/hentry.py](../../ssite/hentry.py) reads `title_elem.string` for `p-name` and `content_elem.string` for `p-content`. In BeautifulSoup, `.string` returns `None` whenever an element contains mixed text and inline child tags (or multiple child elements). Once templates classify titled articles vs. untitled notes via `entry.name`, a heading with inline markup (such as `<code>` or `<em>`) would be misclassified as an untitled photo tile, and a `p-content` element with inline tags causes the entire post to be skipped. In addition, `extract_hentry` currently skips any post lacking a `p-name` element, requiring untitled notes to place a redundant `p-name` class on `e-content`/`p-content`.
*   **Incomplete `u-photo` discovery:** [ssite/hentry.py](../../ssite/hentry.py) only collects `u-photo` elements that are direct children of `.h-entry` or inside `e-content`/`p-content`. Photos wrapped in `<figure>`, `<p>`, or `<a>` outside `e-content` are dropped, and a `u-photo` element without a `src` attribute raises `KeyError`.

On the consumer template side, rendering every post as a full-width list item prevents consecutive visual notes from flowing side-by-side, and a single-page archive with hundreds of images risks eager loading of every PNG and animated GIF unless lazy-loading attributes are set.

## Goals

*   Extract `author` metadata from each post's `p-author` / `h-card` into a frozen `Author` dataclass (with a frozen `Photo` dataclass for `Author.photo`) on `HEntry`, handling implied `h-card` links, explicit `p-name`/`u-url`/`u-photo` children, plain `p-author` text, Unicode names, and missing authors (`None`) while ignoring nested `h-*` subtrees (such as `h-entry` replies and `h-cite` quotes).
*   Expose a plain-text `content_text: str` field on `HEntry` derived from the already-parsed BeautifulSoup tree, preserving basic paragraph/line breaks while skipping `<script>`/`<style>` tags, normalizing inline whitespace without inserting stray spaces before punctuation, and returning `""` when empty.
*   Enable HTML autoescaping in [ssite/index.py](../../ssite/index.py) for `.html`/`.htm` index targets and wrap `entry.content` and `entry.summary` in `markupsafe.Markup` only at that HTML render boundary—escaping `p-content` plain text in [ssite/hentry.py](../../ssite/hentry.py), leaving `HEntry.content` and `HEntry.summary` as plain `str` for non-HTML targets and [ssite/syndicate/rss.py](../../ssite/syndicate/rss.py) XML `|e` escaping.
*   Harden `p-name` and `p-content` extraction so headings and plain-text content containing inline child elements retain their text, and treat `p-name` as optional in `extract_hentry` so untitled notes do not require a dummy `p-name` class.
*   Expand descendant `u-photo` discovery in `extract_hentry` to capture wrapped `u-photo` elements across the entry while pruning nested `h-*` roots (`h-card`, `h-entry`, `h-cite`, `h-feed`) and skipping elements without a `src` attribute.
*   Unify `HEntry`, `Author`, and `Photo` as frozen dataclasses (keeping defaults on newly appended `HEntry` fields and updating internal [ssite/syndicate/rss.py](../../ssite/syndicate/rss.py) and test callers to `Photo` attribute access), preserving compatibility for existing `ssite index` and `ssite syndicate rss` Jinja2 templates that use attribute access (`photo.src`) and do not build raw HTML inside `{% set %}` variables.
*   Document a pure-CSS Flexbox photo-tile layout pattern (and apply it to `blog.bananajuice.tech`) that renders untitled photo notes as lazy-loaded, center-cropped `128px × 128px` square links (providing integer scaling for power-of-two pixel-art sizes such as 16px, 32px, and 64px at 1× DPR; 6 tiles across inside an `808px` index container on desktop, stepping down on narrower viewports) interleaved with 100%-width titled articles and text-only notes.

## Non-Goals

*   Generating cropped or resized thumbnail files on disk during `ssite index`, or adding `Pillow` to core `ssite` runtime dependencies.
*   Applying the square photo-tile treatment to titled articles or text-only untitled notes.
*   Index pagination (deferred to future work).
*   Preserving IndieWeb `h-entry` wrapper elements on individual photo tiles in `index.html` (full-width index entries and individual post pages retain `h-entry` markup).
*   Shipping built-in HTML templates, CSS stylesheets, or layout-specific helpers (`is_photo_note`, consecutive-entry grouping filters) in `ssite`.
*   Preserving `<pre>` code indentation or `<script>`/`<style>` contents in `content_text`, or adding `summary_text` (no current consumer).
*   JavaScript interactions (lightboxes, JS masonry, animated-GIF pause toggles) or custom mobile tap/long-press tooltip overlays (tapping a tile navigates directly to the post).
*   Implementing a complete Microformats2 specification parser.

## Open Questions

None. Decisions resolved during drafting and review:

*   **`Author.photo` representation:** Use the frozen `Photo` dataclass so `is_pixel_art` and `alt` are preserved alongside `src`.
*   **HTML escaping policy:** Enable Jinja2 autoescaping in [ssite/index.py](../../ssite/index.py) for `.html`/`.htm` index outputs and wrap `content`/`summary` in `markupsafe.Markup` only at that render boundary (updating the prior `autoescape=False` baseline noted in [modernize_ssite_python_311_315.md](./modernize_ssite_python_311_315.md#L205)). Keep `HEntry.content` and `HEntry.summary` as plain `str` for non-HTML `ssite index` targets and `ssite syndicate rss`.
*   **`content_text` scope:** Preserve basic block/line breaks (`<p>`, `<br>`, headings, lists, blockquotes) as plain `str` (`""` when empty); do not preserve `<pre>` indentation, `<script>`/`<style>` contents, or site-specific `white-space: pre-wrap` blank-line splitting.
*   **Layout container and desktop width:** Use wrapping CSS Flexbox (`flex-wrap: wrap; gap: 8px;`) so full-width articles stay 100% wide at every viewport while photo tiles stay fixed `128px × 128px` squares. Scope an `808px` content width (`6 × 128px + 5 × 8px`) to `blog.bananajuice.tech/index.html` while keeping `36em` on individual article pages.

## Critical User Journeys (CUJs)

### CUJ 1: Scan a Mixed Chronological Index with Image-Centric Notes

*   **Given:** A blog indexed by `ssite index` containing a chronological mix of titled articles (some with supplemental images), text-only untitled notes, and image-centric untitled notes (including notes with one or multiple `u-photo` pixel-art PNGs and animated GIFs).
*   **When:** A visitor opens `index.html` in a desktop or mobile browser.
*   **Then:** Entries appear in reverse-chronological order grouped by year. Titled articles and text-only notes render at 100% container width with their summaries and links across desktop and mobile viewports. Consecutive image-centric untitled notes flow side-by-side in a wrapping Flexbox row of center-cropped `128px × 128px` square image links (one tile per image—6 across inside an `808px` desktop index container, stepping down to 5, 4, 3, or 2 across on narrower screens—with `loading="lazy" decoding="async"`). Hovering over a tile on desktop displays a tooltip with the truncated note text, author name, and publication date; clicking or tapping navigates directly to the post (or `#photo.id` anchor when set).

### CUJ 2: Render Author Metadata and Escaped Tooltips Without Hardcoding or Reparsing HTML

*   **Given:** Post HTML files whose `p-author h-card` markup varies across time or contributors (implied `h-card` links, explicit `p-name`/`u-url`/`u-photo` cards, plain `p-author` text, or missing authors) and whose notes contain HTML links, quotes, ampersands, or multiple paragraphs.
*   **When:** The site author runs `ssite index <indexed_dir>` using an `index.html.jinja2` template referencing `entry.author` and `entry.content_text`.
*   **Then:** `ssite index` extracts structured `Author` metadata (including `author.photo`) and plain text during the single BeautifulSoup pass. Jinja2 autoescaping escapes interpolated attributes (`title`, `alt`, `entry.name`, `entry.author.name`) without unescaped quotes or entities while `index.py` marks `content` and `summary` as safe HTML for `.html`/`.htm` outputs. The generated `index.html` renders the extracted author per entry (falling back when `entry.author` is `None`).

### CUJ 3: Preserve Titled Articles, Untitled Notes, and Wrapped Photos During Extraction

*   **Given:** A blog containing (a) a titled article whose `<h1 class="p-name">` includes inline markup such as `<code>` and a supplemental `u-photo` inside `e-content`, (b) an untitled note that omits `p-name` altogether or carries `p-name e-content` with a `u-photo` wrapped inside `<figure>` or `<a>`, and (c) an author `h-card` avatar `<img class="u-photo">` or a quoted `h-cite` / nested `h-entry` reply.
*   **When:** The site author runs `ssite index <indexed_dir>`.
*   **Then:** The titled article retains its full plain-text `entry.name` and renders as a full-width article entry. The untitled note is indexed with `entry.name is None`, captures its wrapped `u-photo`, and ignores author `h-card` avatars and nested `h-entry` / `h-cite` properties.

### CUJ 4: Existing `ssite` Sites and `syndicate rss` Upgrade Predictably

*   **Given:** An existing site using an `index.html.jinja2` template that accesses `HEntry` and `Photo` fields via attribute notation (`photo.src`, `entry.content`, `entry.summary`) without building raw HTML in `{% set %}` variables, or running `ssite syndicate rss`.
*   **When:** The user upgrades `ssite` and runs `ssite index` or `ssite syndicate rss`.
*   **Then:** Existing templates continue working without modification because Jinja attribute access works on frozen dataclasses, `index.py` marks `content`/`summary` as safe HTML for `.html`/`.htm` targets, and `HEntry.content` remains plain `str` for `ssite syndicate rss` XML `|e` escaping.

## Technical Plan (Architecture)

The architecture splits cleanly between the `ssite` Python package (Microformats2 extraction and render-boundary HTML escaping) and consumer site templates/stylesheets (pure-CSS Flexbox layout and square cropping). `ssite` adds no new installed packages (declaring `MarkupSafe` directly alongside `Jinja2`, which already depends on it) and generates no thumbnail files on disk.

```text
  Post HTML files (YYYY/MM/DD/<slug>/index.html)
        |
        v
  +-------------------------------------------------------------------+
  | ssite/index.py: replace_urls_with_absolute(doc, ...)              |
  | (resolves relative URLs on a[href], img[src], source[src],        |
  |  video[poster])                                                   |
  +-------------------------------------------------------------------+
        |
        v
  +-------------------------------------------------------------------+
  | ssite/hentry.py: extract_hentry(path, path_date, doc)             |
  |  - Owned-element traversal (never descends into nested h-* roots) |
  |  - Optional hardened p-name; HTML-escaped p-content               |
  |  - Frozen Author(name, url, photo: Photo) & Photo dataclasses     |
  |  - Descendant u-photo discovery (outside nested h-*)              |
  |  - Plain-text content_text: str (empty -> "")                     |
  |  - content / summary stay plain str                               |
  +-------------------------------------------------------------------+
        |                                       |
        v                                       v
  +----------------------------------+   +-----------------------------+
  | ssite/index.py render boundary   |   | ssite/syndicate/rss.py      |
  | - .html/.htm: autoescape=True +  |   | - Reads plain str content   |
  |   Markup on content & summary    |   |   (XML |e stays intact)     |
  | - Other targets: autoescape=False|   | - Reads Photo attributes    |
  |   + plain str                    |   |                             |
  +----------------------------------+   +-----------------------------+
        |
        v
  +-------------------------------------------------------------------+
  | Consumer site: index.html.jinja2 + stylesheet                     |
  | - Wrapping Flexbox container per year (gap: 8px)                  |
  |   * Titled articles / text notes -> <article> (100% width)        |
  |   * Untitled photo notes -> direct <a> 128x128 tiles              |
  |     (object-fit: cover, lazy load, truncated title)               |
  +-------------------------------------------------------------------+
```

### 1. Data Models in [ssite/hentry.py](../../ssite/hentry.py)

Unify extracted metadata into three frozen dataclasses (`Photo`, `Author`, and `HEntry`):

*   **`Photo`:** Immutable record carrying `id`, `src`, `alt` (default `""`), `is_pixel_art` (from `u-pixel-art` / `pixel-art` classes), `is_thumbnail` (from `thumbnail` class, used by `ssite syndicate rss` to skip resizing), `is_in_content` (whether the image lies inside `e-content`/`p-content`), `width`, and `height`. Elements lacking a non-empty `src` attribute are skipped instead of raising `KeyError`. Used uniformly for `HEntry.photos` and `Author.photo`.
*   **`Author`:** Immutable record carrying optional `name`, `url`, and `photo: Photo | None`.
*   **`HEntry`:** Retains the six existing fields in order (`name`, `published`, `path`, `content`, `summary`, `photos: tuple[Photo, ...]`) and appends `author: Author | None = None` and `content_text: str = ""`. Keeping defaults on appended fields preserves 6-argument positional construction for callers and fixtures that omit the new fields. `content` and `summary` remain plain `str` inside `hentry.py`.

### 2. Microformats2 Extraction & Plain-Text Extraction in [ssite/hentry.py](../../ssite/hentry.py)

*   **Single owned-element traversal boundary:** A single traversal contract walks descendants of a microformat root in document order without ever descending into nested `h-*` root elements (`h-card`, `h-entry`, `h-cite`, `h-feed`).
    *   Author lookup matches the first `p-author` encountered at the entry level (allowing `<a class="p-author h-card">` while ignoring `p-author` inside nested `h-entry` replies or `h-cite` quotes) and reuses the same boundary inside the matched `h-card` (ignoring nested organization `h-card`s).
    *   Entry property lookups (`p-name`, `dt-published`, `e-content`/`p-content`, `e-summary`/`p-summary`, `u-photo`) ignore any element that is itself a nested `h-*` root, preventing author avatars or nested card names from leaking into entry fields.
*   **Optional `p-name` and hardened `p-content`:**
    *   Entry validity depends only on `.h-entry` and `e-content`/`p-content`; `p-name` is optional (`name = None` when absent or when `p-name` shares an element with `e-content`/`p-content`, matching the existing untitled-note convention).
    *   When `p-name` is separate from content, extract normalized text across child nodes so headings with inline `<code>`/`<em>` tags retain their text content instead of yielding `None`.
    *   For `p-content` (plain-text content, as opposed to HTML `e-content`), extract text across child nodes and HTML-escape it so `HEntry.content` always holds valid HTML when rendered as `Markup` in `ssite index`.
*   **Author extraction:** Handles `h-card` authors (explicit `p-name`/`u-url`/`u-photo` taking precedence over implied `h-card` `<a>` text, `href`, and `<img>`), plain `p-author` text/links without `h-card`, and absent authors (`None`). Because `replace_urls_with_absolute` runs before `extract_hentry` in `index.py`, `a[href]` and `img[src]` values are already site-root-relative or absolute.
*   **Descendant `u-photo` discovery:** Collects all non-nested-`h-*` `u-photo` descendants of `.h-entry` in document order (capturing photos wrapped in `<figure>`, `<p>`, or `<a>`), sets `is_in_content` via ancestor identity against the content element, and omits elements without a non-empty `src`.
*   **Plain-text `content_text`:** Extracts readable plain text from the content element directly from the BeautifulSoup tree, skipping `<script>` and `<style>` elements (and BeautifulSoup comments/declarations automatically), separating basic block elements (`p`, `div`, `li`, `blockquote`, `pre`, `h1`–`h6`, `hr`) with `\n\n` and `<br>` with `\n`, normalizing line endings and inline whitespace without adding spaces before punctuation, and returning `""` when empty.

### 3. Render-Boundary HTML Escaping in [ssite/index.py](../../ssite/index.py)

*   `ssite index` locates `index.html.jinja2` (or `-t`/`--template`) and replaces the `<!--START INDEX-->`...`<!--END INDEX-->` region in `--index` (default `index.html`).
*   When the output filename has an HTML extension (`.html` or `.htm`), `ssite/index.py` compiles the template with `autoescape=True` and wraps each entry's `content` and `summary` in `markupsafe.Markup` exclusively at render time. Plain-text fields (`name`, `author.name`, `content_text`, `photo.alt`) are HTML-escaped by default while existing `{{ entry.content }}` and `{{ entry.summary }}` templates continue emitting HTML.
*   For non-HTML `--index` targets (and inside [ssite/syndicate/rss.py](../../ssite/syndicate/rss.py), which builds `blog.xml` and resizes images via `Pillow`), `autoescape` stays disabled and `content`/`summary` stay plain `str`, so XML templates using `{{ entry.content | e }}` continue escaping HTML (since `markupsafe.escape(Markup(...))` is a no-op).

### 4. Consumer Site Layout Pattern

Consumer sites can render a mixed reverse-chronological feed without Python or Jinja2 grouping logic by using a single wrapping CSS Flexbox container per year:

*   **Container:** `display: flex; flex-wrap: wrap; gap: 8px;` inside a `<div class="index-year-feed">` (valid HTML5 for direct `<a>` tile children and free of `<ul>` default left padding).
*   **Full-width entries (`entry.name` present or `not entry.photos`):** `<article class="h-entry index-item">` styled with `flex: 0 0 100%; min-width: 0;`, spanning 100% of the container width across every desktop and mobile viewport and breaking flex lines before and after itself. Renders author metadata from `entry.author` (falling back to site defaults only when `entry.author` is `None`) and adds `loading="lazy" decoding="async"` on supplemental images.
*   **Photo tiles (`not entry.name and entry.photos`):** One direct `<a class="index-photo-tile">` per photo with `flex: 0 0 128px; width: 128px; height: 128px; overflow: hidden;` and an `<img>` using `object-fit: cover; object-position: center; loading="lazy" decoding="async"`. Hover tooltips use a native `title="..."` attribute combining truncated `entry.content_text`, author name, and publication date.
*   **Container width:** Keeping individual article pages at a readable prose measure (e.g., `36em`) while sizing the index container to a multiple of tile + gap widths (e.g., `6 × 128px + 5 × 8px = 808px` on `blog.bananajuice.tech/index.html`) fits 6 tiles flush across on desktop and steps down smoothly to 5, 4, 3, or 2 tiles on narrower viewports without shrinking articles.

## Alternatives Considered

### Alternative A: Generate Cropped Square Thumbnail Files on Disk During `ssite index`

*   **Pros:** Reduces browser download sizes for large high-resolution photos and allows pre-cropped thumbnails tailored to tile dimensions.
*   **Cons:** Generates derived files inside the site repository, adds `Pillow` (and `gifsicle` for animated GIFs) as core `ssite index` dependencies, and adds cache-invalidation and cleanup complexity.
*   **Reason for Rejection:** Violates `ssite`'s "Enhance; don't generate" principle and adds heavy image-processing dependencies when target visual notes are predominantly small pixel art and small images that CSS `object-fit: cover` crops directly.

### Alternative B: Apply Photo Tiles to All Posts Containing Summary Images

*   **Pros:** Gives every post with a summary image a uniform visual treatment without branching on `entry.name`.
*   **Cons:** Hides headlines and prose summaries on long-form titled articles whose images are supplemental rather than the main subject.
*   **Reason for Rejection:** Titled articles are text-first with supplemental images, whereas untitled notes with images are image-centric and benefit from a compact visual flow.

### Alternative C: Preserve IndieWeb `h-entry` Wrappers on Photo Tiles via `display: contents`

*   **Pros:** Keeps one `<div class="h-entry">` per post in `index.html` while promoting individual `<a>` tiles into the parent flex container.
*   **Cons:** Requires hiding `dt-published`, `p-author`, and `e-content` metadata out of layout flow so they do not become flex items, increases DOM weight across long archive pages, and introduces `display: contents` accessibility quirks.
*   **Reason for Rejection:** Direct `<a>` tiles produce simpler, lighter markup on `index.html`, while full-width index items and individual post pages retain complete `h-entry` microformats.

### Alternative D: Consecutive-Entry Grouping in `ssite` or Jinja2 `namespace(...)` Loops

*   **Pros:** Wraps each contiguous run of photo notes inside its own dedicated DOM container if borders or backgrounds around whole photo blocks are ever needed.
*   **Cons:** Jinja2's `|groupby` sorts by key and breaks chronological interleaving; manual `namespace(in_grid=...)` tag-toggling loops are fragile across year/end boundaries; adding a grouping helper in `ssite` leaks site-specific layout concerns into the Python package.
*   **Reason for Rejection:** A single wrapping Flexbox container per year with `flex: 0 0 100%` on full-width items achieves identical interleaved flow with zero grouping code in Python or Jinja2.

### Alternative E: CSS Grid (`repeat(auto-fill, 128px)`) with `grid-column: 1 / -1`

*   **Pros:** Places fixed `128px` tiles and spanning articles inside one grid container with no media queries.
*   **Cons:** In CSS Grid, `grid-column: 1 / -1` spans only explicit tracks (`k × 128px + (k - 1) × 8px`), not 100% of the container. On desktop (`~576px`) articles narrow to `536px`, and on narrow phones (`375px–415px`) 2 tracks cap every full-width article and text note at `264px` (~30% wasted right margin).
*   **Reason for Rejection:** Wrapping CSS Flexbox gives identical `128px` fixed tiles and zero grouping logic while keeping full-width articles at 100% container width at every viewport.

### Alternative F: Fluid Fractional Tile Columns (`repeat(4, 1fr)` / `repeat(3, 1fr)`)

*   **Pros:** Aligns tiles flush edge-to-edge at arbitrary container widths.
*   **Cons:** Non-integer CSS widths cause uneven pixel proportions ("mixels") when scaling 16px, 32px, and 64px pixel art with `image-rendering: pixelated`, and requires responsive breakpoint overrides.
*   **Reason for Rejection:** Fixed `128px` flex tiles maintain integer scaling for power-of-two pixel-art sizes and wrap across viewports without media queries.

### Alternative G: Plain String `author` (`str | None`) or Plain URL `Author.photo` (`str | None`)

*   **Pros:** Smaller schema if templates only ever need the author's display name inside a `title` tooltip.
*   **Cons:** Forces templates to keep hardcoding author profile URLs, avatar paths, `alt` text, and `u-pixel-art` classes on full-width articles and notes.
*   **Reason for Rejection:** Structured frozen `Author` and `Photo` dataclasses eliminate hardcoded author drift across templates and make `ssite` reusable across multi-author sites.

### Alternative H: Keep `HEntry` as a `namedtuple` and `HEntry.photos` as `dict` (or Add a `__getitem__` Shim)

*   **Pros:** Preserves bracket indexing (`photo["src"]`) and 6-tuple unpacking for internal or ad-hoc Python callers without updating `ssite/syndicate/rss.py` or test assertions.
*   **Cons:** Leaves `hentry.py` with inconsistent types (`Photo` dataclass on `Author.photo` vs. `dict` on `HEntry.photos`) or adds a non-standard `__getitem__` dual-interface shim on a frozen dataclass.
*   **Reason for Rejection:** `ssite`'s internal Python types are not a supported public library API (see [modernize_ssite_python_311_315.md](./modernize_ssite_python_311_315.md#L36)), so unifying `HEntry`, `Author`, and `Photo` as frozen dataclasses keeps the codebase consistent while preserving attribute-access Jinja2 templates.

### Alternative I: Keep `autoescape=False` in `ssite/index.py` and Rely on Manual `|e` in Templates

*   **Pros:** Zero risk of breaking user templates that construct raw HTML strings inside Jinja `{% set %}` variables without `|safe`.
*   **Cons:** Any omitted `|e` on `title="..."`, `alt="..."`, `entry.name`, `entry.author.name`, or `entry.content_text` emits broken HTML whenever a post contains double quotes, ampersands, or angle brackets (as already occurred on `alt="{{ photo.alt }}"`).
*   **Reason for Rejection:** Enabling autoescaping for `.html`/`.htm` index targets (with render-boundary `Markup` on `content` and `summary`) prevents broken attribute markup by default while keeping non-HTML targets and `ssite syndicate rss` plain-string escaping intact.

### Alternative J: Adopt `mf2py` for Full Microformats2 Parsing

*   **Pros:** Implements the complete Microformats2 specification, including implied properties and nested structures.
*   **Cons:** Adds a new third-party dependency, returns deeply nested list-of-dict JSON structures that do not carry `ssite`-specific image metadata (`id`, `u-pixel-art`, `thumbnail`, `is_in_content`, `width`, `height`), and requires an extra translation layer alongside the existing BeautifulSoup tree.
*   **Reason for Rejection:** `ssite/hentry.py` only needs a small, bounded subset of Microformats2 on an already-parsed BeautifulSoup document; a single owned-element traversal helper avoids a new runtime dependency and keeps extraction aligned with existing `ssite` image conventions.

### Alternative K: Pure-CSS `:hover`/`:focus-visible` Overlay Captions Instead of Native `title="..."`

*   **Pros:** Removes browser hover delay, surfaces captions on keyboard focus, and allows custom CSS truncation.
*   **Cons:** Obscures small `128px` pixel-art tiles on hover and adds extra caption DOM nodes across a long single-page archive.
*   **Reason for Rejection:** Native `title="..."` keeps tile markup minimal and leaves artwork unobstructed.

## Risks & Mitigations

*   **Trusted local-author HTML security boundary:** `ssite/index.py` wraps `entry.content` and `entry.summary` in `markupsafe.Markup` without sanitizing HTML. Like the rest of `ssite` (see [modernize_ssite_python_311_315.md](./modernize_ssite_python_311_315.md#L222)), this assumes local repository posts are author-controlled; indexing untrusted third-party HTML requires sanitizing input before running `ssite index`. Escaping `p-content` via `html.escape` in `hentry.py` prevents plain-text posts from injecting raw markup.
*   **Template migration edge cases:** Enabling `autoescape=True` for `.html`/`.htm` index targets will escape raw HTML strings built inside ad-hoc Jinja `{% set %}` variables unless the template adds `|safe`. Migrating `Photo` from `dict` to a frozen dataclass removes bracket/method access (`photo["src"]`, `photo.get(...)`) in favor of attribute access (`photo.src`, `photo.alt`). Document both caveats in [README.md](../../README.md).
*   **Unpaginated archive bandwidth and animated-GIF decode load:** A 6-across wrapping row increases simultaneous visible tiles in the viewport compared to a single-column list. Adding `loading="lazy" decoding="async"` defers off-screen loads, while keeping `ssite` free of disk thumbnail generation; if high-resolution photos or dense animated GIFs cause decode pressure, address via index pagination (Future Improvements).
*   **Accessibility on touch, keyboard, and screen-reader clients:** Native `title="..."` tooltips are not shown on touch devices or keyboard focus, and `Photo.alt` defaults to `""`. Consumer templates should populate meaningful `alt` attributes on post images (and may fall back to `aria-label` or non-empty `alt` text on photo-tile links when an image lacks `alt`).

## Non-Functional Requirements

*   **HTML Escaping Invariant:** [ssite/index.py](../../ssite/index.py) enables `autoescape=True` and wraps `content`/`summary` in `markupsafe.Markup` strictly for `.html`/`.htm` index outputs. `HEntry.content` and `HEntry.summary` remain plain `str` in [ssite/hentry.py](../../ssite/hentry.py) so non-HTML `ssite index` targets and [ssite/syndicate/rss.py](../../ssite/syndicate/rss.py) retain unbypassed `|e` escaping.
*   **Page-Load & Build Performance:** Consumer templates set `loading="lazy" decoding="async"` on photo-tile and thumbnail `<img>` tags. On the build side, `extract_hentry` computes `author`, `photos`, and `content_text` from the already-parsed BeautifulSoup tree in a single pass with no extra HTML parsing and no disk image I/O.
*   **Cross-Platform Output Hygiene:** Consistent with [modernize_ssite_python_311_315.md](./modernize_ssite_python_311_315.md#L25), `ssite index` preserves LF (`\n`) output line endings and POSIX forward-slash URLs on Windows, Linux, and macOS.
*   **Rollback:** Reverting requires only reverting the `ssite` commit and restoring `blog.bananajuice.tech`'s `index.html.jinja2`, `css/blog.css`, and `index.html`.

## Additional Resources

*   `ssite` package overview and CLI usage: [README.md](../../README.md)
*   Prior `ssite` modernization design: [modernize_ssite_python_311_315.md](./modernize_ssite_python_311_315.md)
*   Microformats2 specification: <https://microformats.org/wiki/microformats2>
*   External consumer site repository (`blog.bananajuice.tech`): `index.html.jinja2`, `css/blog.css`, `index.html`

## Future Improvements

*   **Index pagination:** Split large multi-year index archives across paginated index pages or per-year archive pages to reduce initial document size and simultaneous animated-GIF decoding.
*   **Reduced-motion handling for animated GIFs:** If simultaneous animated GIFs in the photo grid become distracting, explore static first-frame previews or `prefers-reduced-motion` handling in a future design.

--------------------------------------------------------------------------------

## Detailed Implementation Plan

Work is partitioned into three incremental phases across repository boundaries (`ssite` in Phases 1–2; external consumer repository `blog.bananajuice.tech` in Phase 3). No files are deleted.

### Phase 1: `ssite` Core Data Models, Extraction & RSS Compatibility (`ssite` repository)

#### 1. `ssite/hentry.py` (Modify)

*   **Type / Scope:** Python module (`ssite` core Microformats2 extractor).
*   **Proposed Changes:**
    *   Update imports: add `from dataclasses import dataclass`, `import datetime`, `import html`, `import re`, and `import bs4`; remove unused `import collections`.
    *   Replace `collections.namedtuple` `HEntry` and dict-based `photo_template` with three `@dataclass(frozen=True)` models:
        *   `Photo(id: str | None, src: str, alt: str = "", is_pixel_art: bool = False, is_thumbnail: bool = False, is_in_content: bool = False, width: str | None = None, height: str | None = None)`
        *   `Author(name: str | None = None, url: str | None = None, photo: Photo | None = None)`
        *   `HEntry(name: str | None, published: datetime.datetime, path: str, content: str, summary: str | None, photos: tuple[Photo, ...], author: Author | None = None, content_text: str = "")`
    *   Update `photo_template(photo_elem, is_in_content=False) -> Photo | None`: read `src = (photo_elem.attrs.get("src") or "").strip()`; return `None` if empty; otherwise return a `Photo` instance preserving `u-pixel-art`/`pixel-art` and `thumbnail` class detection.
    *   Add microformat-aware traversal helpers:
        *   `_has_microformat_root(tag) -> bool`: returns `True` if any class in `tag.attrs.get("class", [])` starts with `"h-"`.
        *   `_iter_owned_elements(root)`: walks descendants of `root` in document order using an explicit stack/recursion over `Tag` children; yields each descendant `Tag`, and whenever `_has_microformat_root(tag)` is `True`, yields `tag` without descending into `tag`'s children.
        *   `_find_entry_prop(entry, *class_names)`: returns the first `tag` in `_iter_owned_elements(entry)` where `not _has_microformat_root(tag)` and any requested class is in `tag.attrs.get("class", [])`. (For `e-content`/`p-content` and `e-summary`/`p-summary`, preserve existing precedence by searching `e-content` before `p-content`, and `e-summary` before `p-summary`.)
    *   Add `_normalize_inline_text(text: str) -> str` collapsing `\s+` runs to single spaces and stripping edges.
    *   Add `extract_plain_text(elem) -> str`:
        *   Returns `""` when `elem is None`.
        *   Walks child nodes recursively:
            *   Skips `<script>` and `<style>` tags (and `bs4.Comment` / `ProcessingInstruction` / `Declaration`, which `isinstance(node, bs4.NavigableString) and not isinstance(node, bs4.PreformattedString)` filters out).
            *   Converts `<br>` to `"\n"`.
            *   Wraps basic block elements (`p`, `div`, `li`, `blockquote`, `pre`, `h1`–`h6`, `hr`) with `"\n\n"`.
            *   Concatenates inline text nodes directly without inserting spaces between adjacent inline tags (keeping `a <a>link</a>.` as `"a link."`).
        *   Normalizes `\r\n` and `\r` to `\n`, collapses horizontal whitespace and single source-wrapping newlines inside inline runs to a single space, trims spaces adjacent to newlines, collapses 3+ newlines to `"\n\n"`, and strips outer whitespace. Returns `""` if empty.
    *   Add `extract_author(entry) -> Author | None`:
        *   Finds the first `tag` in `_iter_owned_elements(entry)` with `"p-author"` in `tag.attrs.get("class", [])` (matching `<a class="p-author h-card">` while never descending into nested `h-entry`, `h-cite`, `h-feed`, or non-`p-author` `h-card` subtrees). Returns `None` if absent.
        *   Checks whether `p_author` has `"h-card"` in its classes, or has a descendant `h-card` yielded by `_iter_owned_elements(p_author)`.
        *   When an `h_card` element is present, scans `_iter_owned_elements(h_card)` (ignoring nested `h-*` roots):
            *   `name`: explicit `p-name` descendant via `_normalize_inline_text(elem.get_text()) or None` first, else `_normalize_inline_text(h_card.get_text()) or None`.
            *   `url`: explicit `u-url` descendant with non-empty stripped `href` first; else `h_card`'s non-empty stripped `href` if `h_card.name == "a"`; else first direct child `<a>` with non-empty stripped `href`; else `None`.
            *   `photo`: first `u-photo` descendant (outside nested `h-*`) for which `photo_template(elem, is_in_content=False)` is not `None`; else if `h_card.name == "a"`, first `<img>` descendant (outside nested `h-*`) for which `photo_template(elem, is_in_content=False)` is not `None`; else `None`.
        *   When no `h-card` is present: `name = _normalize_inline_text(p_author.get_text()) or None`, `url = (p_author.attrs.get("href") or "").strip() or None` if `p_author.name == "a"` else `None`, `photo = None`.
        *   Returns `None` if `name`, `url`, and `photo` are all `None`.
    *   Add `extract_photos(entry, content_elem) -> tuple[Photo, ...]`:
        *   Iterates `tag` in `_iter_owned_elements(entry)` where `not _has_microformat_root(tag)` and `"u-photo"` in `tag.attrs.get("class", [])`.
        *   Computes `is_in_content = content_elem is not None and (tag is content_elem or any(parent is content_elem for parent in tag.parents))`.
        *   Converts via `photo_template(tag, is_in_content=is_in_content)` and collects non-`None` results as a `tuple`.
    *   Update `extract_hentry`:
        *   Look up `title_elem` via `_find_entry_prop(entry, "p-name")`. Treat `title_elem` as optional: if present and neither `"e-content"` nor `"p-content"` is in `title_elem.attrs.get("class", [])`, set `title = _normalize_inline_text(title_elem.get_text()) or None`; otherwise `title = None`.
        *   Look up `published_elem` via `_find_entry_prop(entry, "dt-published")`.
        *   Look up `content_elem`: try `_find_entry_prop(entry, "e-content")` first (`content = content_elem.decode_contents()`); else `_find_entry_prop(entry, "p-content")` (`content = html.escape(content_elem.get_text())`). Skip the post (`return None`) only if neither `e-content` nor `p-content` exists.
        *   Look up `summary_elem`: try `_find_entry_prop(entry, "e-summary")` first, else `_find_entry_prop(entry, "p-summary")` (`summary = summary_elem.decode_contents()`).
        *   Compute `author = extract_author(entry)`, `photos = extract_photos(entry, content_elem)`, and `content_text = extract_plain_text(content_elem)`.
        *   Return `HEntry(title, date, path, content, summary=summary, photos=photos, author=author, content_text=content_text)`.

#### 2. `ssite/syndicate/rss.py` (Modify)

*   **Type / Scope:** Python module (`ssite syndicate rss` optional command).
*   **Proposed Changes:**
    *   In `syndicate_images`: if `img_props := ssite.hentry.photo_template(img)` is `None` (missing/empty `src`), `continue` cleanly without raising `KeyError`.
    *   Migrate dict and tag indexing (`img_props["is_thumbnail"]`, `img_props["is_pixel_art"]`, `img["src"]`) to `Photo` attribute access (`img_props.is_thumbnail`, `img_props.is_pixel_art`, `img_props.src`).
    *   Keep `jinja2.Template(ft.read())` unchanged; because `HEntry.content` remains plain `str`, XML templates using `{{ entry.content | e }}` continue escaping HTML.

#### 3. `tests/hentry_test.py` (Modify)

*   **Type / Scope:** Unit tests (`ssite`).
*   **Proposed Changes:**
    *   Update `test_extract_hentry_unclosed_p_and_root_vs_content_photos` to assert `Photo` attributes (`entry.photos[0].src`, `.is_in_content`, `.is_pixel_art`) instead of dict keys.
    *   Add unit tests covering:
        *   `p-name` with mixed text and inline markup (`<code>`, `<em>`) returning full title text, and untitled notes with no `p-name` at all (as well as `p-name e-content`) returning `entry.name is None`.
        *   `p-content` containing inline tags and special characters (`AT&T <3`) returning HTML-escaped `entry.content` and unescaped `entry.content_text`.
        *   Author extraction: implied `h-card` (`<a href="/" rel="author" class="p-author h-card"><img class="u-photo u-pixel-art" ...> Tim Sweña</a>`), explicit `h-card` with `p-name`/`u-url`/`u-photo` plus `p-note` bio and nested `p-org h-card` (verifying bio/org do not leak), plain `p-author` without `h-card`, empty `href=""` normalized to `None`, missing `p-author` (`None`), and ignoring `p-author` inside nested `h-entry` replies and `h-cite` quotes.
        *   Pruned entry lookup: `<div class="p-author h-card"><span class="p-name">Author</span><time class="dt-published" datetime="2000-01-01">Jan 1</time></div>` preceding an untitled `<div class="e-content">Note</div>` does not hijack `entry.name` or `entry.published`.
        *   `u-photo` wrapped in `<figure>`/`<a>` outside `e-content`, exclusion of author `h-card` avatar `<img class="u-photo">`, `is_in_content` distinction, and skipping `u-photo` elements without `src`.
        *   `extract_plain_text` on `<p>` blocks, `<br>`, inline links with adjacent punctuation (`a <a>link</a>.`), `<script>`/`<style>` tags and HTML comments (skipped), CRLF line endings, empty/image-only content returning `""`, and unescaped quotes/ampersands.
        *   Frozen immutability (`dataclasses.FrozenInstanceError`) on `HEntry`, `Author`, and `Photo`.

#### 4. `tests/cli_test.py` (Modify)

*   **Type / Scope:** Unit tests (`ssite` CLI and `syndicate rss`).
*   **Proposed Changes:**
    *   Add unit tests for `ssite.syndicate.rss.syndicate_images` (reusing the existing `PIL` stub pattern in `tests/cli_test.py` and monkeypatching `resize_image`) verifying:
        *   `<img class="u-pixel-art" src="art.png">` calls `resize_image` with `is_pixel_art=True` via `img_props.is_pixel_art` and reads `img_props.src`.
        *   `<img class="thumbnail" src="thumb.png">` bypasses `resize_image` via `img_props.is_thumbnail`.
        *   `<img>` without `src` (or with `src=""`) is skipped cleanly when `photo_template(img)` returns `None`.

*   **Phase 1 Checkpoint:** Run `uv run pytest -W error` in `ssite`; all tests must pass with zero warnings.

---

### Phase 2: `ssite index` Autoescaping Boundary, Packaging & Docs (`ssite` repository)

#### 5. `ssite/index.py` (Modify)

*   **Type / Scope:** Python module (`ssite index` CLI command and Jinja2 renderer).
*   **Proposed Changes:**
    *   Import `dataclasses` and `markupsafe.Markup`.
    *   Determine whether the output is HTML via `is_html = os.path.splitext(index_path)[1].lower() in (".html", ".htm")`.
    *   When `is_html` is `True`, compile the template with `jinja2.Environment(autoescape=True).from_string(ft.read())` and map render-time entries via `dataclasses.replace(entry, content=Markup(entry.content), summary=Markup(entry.summary) if entry.summary is not None else None)`.
    *   When `is_html` is `False`, keep `jinja2.Template(ft.read())` (`autoescape=False`) and pass unmodified `entries` so `HEntry.content` and `HEntry.summary` remain plain `str`.

#### 6. `pyproject.toml` (Modify)

*   **Type / Scope:** Python package metadata (`ssite`).
*   **Proposed Changes:**
    *   Declare `"MarkupSafe"` in `[project].dependencies` alongside `"Jinja2"` because `ssite/index.py` imports `markupsafe.Markup` directly (installs no additional packages since `Jinja2` already depends on `MarkupSafe`).

#### 7. `README.md` (Modify)

*   **Type / Scope:** Package documentation (`ssite`).
*   **Proposed Changes:**
    *   Document the `HEntry` fields exposed to `ssite index` Jinja2 templates (`name`, `published`, `path`, `content`, `summary`, `content_text`, `author`, `photos`), including nested `Author` (`name`, `url`, `photo`) and `Photo` (`id`, `src`, `alt`, `is_pixel_art`, `is_thumbnail`, `is_in_content`, `width`, `height`) attributes.
    *   Document that `ssite index` enables HTML autoescaping for `.html`/`.htm` outputs while marking `content` and `summary` as safe HTML, and note the `|safe` requirement for ad-hoc `{% set %}` HTML variables.

#### 8. `tests/index_test.py` (Modify)

*   **Type / Scope:** Unit and integration tests (`ssite`).
*   **Proposed Changes:**
    *   Update `test_extract_summary_returns_summary` to include `content_text="Some beginning text."` in the expected `HEntry`.
    *   Add unit and integration tests covering:
        *   HTML output (`index.html`): autoescaping double quotes, ampersands, and angle brackets in `title="{{ entry.content_text }}"`, `alt="{{ photo.alt }}"`, `{{ entry.name }}`, and `{{ entry.author.name }}`, while rendering `{{ entry.content }}` (including `p-content` with `<`/`&` escaped once) and `{{ entry.summary }}` as HTML.
        *   Non-HTML output (e.g., `--index feed.xml`): `autoescape=False` with plain `str` `content` so `{{ entry.content | e }}` escapes HTML tags for XML.
        *   Site-root URL resolution applying to `entry.author.url` and `entry.author.photo.src` before `extract_hentry`.
        *   End-to-end rendering of a mixed feed (titled article, text-only note, image-only photo note with `content_text == ""`, single-photo note, and multi-photo note) with a photo-tile Jinja2 template.
        *   Direct check that `extract_hentry` returns plain `str` (not `markupsafe.Markup`) for `content` and `summary` so `markupsafe.escape(entry.content)` escapes HTML tags.

*   **Phase 2 Checkpoint:** Run `uv run pytest -W error` in `ssite`; all tests must pass with zero warnings.

---

### Phase 3: External Consumer Site Rollout (`blog.bananajuice.tech` repository)

All paths below are relative to the separate `blog.bananajuice.tech` repository root.

#### 9. `index.html.jinja2` (Modify)

*   **Type / Scope:** Consumer site Jinja2 template (`blog.bananajuice.tech`).
*   **Proposed Changes:**
    *   Under each `<h2>{{ year }}</h2>`, replace `<ul>` / `<li class="h-entry">` with `<div class="index-year-feed">`.
    *   Photo-note branch (`{% if not entry.name and entry.photos %}`):
        *   Compute author display name with null-safe fallback: `{% set author_name = entry.author.name if entry.author and entry.author.name else "Tim Swena" %}` and cross-platform date `{% set date_str = entry.published.strftime('%B') ~ ' ' ~ entry.published.day ~ ', ' ~ entry.published.year %}` (avoiding Linux-only `%-d` which raises `ValueError` on Windows).
        *   Build the tooltip string cleanly with whitespace control:
            *   When `entry.content_text` is non-empty: `{{ entry.content_text | truncate(200) }}` followed by `"\n— " ~ author_name ~ ", " ~ date_str`.
            *   When `entry.content_text` is empty (image-only note): `author_name ~ ", " ~ date_str`.
        *   Emit one direct `<a class="index-photo-tile" href="{{ entry.path }}{% if photo.id %}#{{ photo.id }}{% endif %}" title="{{ tooltip_text }}">` per photo containing `<img class="index-photo-tile-img{% if photo.is_pixel_art %} u-pixel-art{% endif %}" src="{{ photo.src }}" alt="{{ photo.alt }}" loading="lazy" decoding="async" />`.
    *   Full-width branch (`{% else %}` — titled articles and text-only notes):
        *   Emit `<article class="h-entry index-item">`.
        *   Render author metadata with whole-author fallback:
            *   When `entry.author is none`, fall back to name `"Tim Swena"`, URL `"https://www.timswast.com/"`, and avatar `<img class="u-photo u-pixel-art" src="/img/profile/timswast.png" alt="Tim Swena" />`.
            *   When `entry.author` is present, render the `<a>` wrapper only if `entry.author.url` is set, render the `<img>` only if `entry.author.photo` is set (preserving `entry.author.photo.is_pixel_art` and `entry.author.photo.alt`), and render `entry.author.name` when set.
        *   Add `loading="lazy" decoding="async"` to supplemental `entry.photos` thumbnails on titled articles.

#### 10. `css/blog.css` (Modify)

*   **Type / Scope:** Consumer site stylesheet (`blog.bananajuice.tech`).
*   **Proposed Changes:**
    *   Keep global `body { max-width: 36em; }` unchanged so individual article pages retain their current prose line length.
    *   Add `.index-year-feed` (`display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 1.5em;`).
    *   Add `.index-item` (`flex: 0 0 100%; min-width: 0; margin-bottom: 0.75em;`) accounting for flex `row-gap` and non-collapsing margins between adjacent articles.
    *   Add `.index-photo-tile` (`display: block; flex: 0 0 128px; width: 128px; height: 128px; overflow: hidden;`).
    *   Add `.index-photo-tile-img` (`width: 100%; height: 100%; display: block; object-fit: cover; object-position: center;`), overriding global `img, video { width: 100%; display: block; }` height behavior while preserving `.u-pixel-art` pixelated rendering.

#### 11. `index.html` (Modify)

*   **Type / Scope:** Consumer site generated index page (`blog.bananajuice.tech`).
*   **Proposed Changes:**
    *   In the page-local `<style>` block of `index.html`, set `body { max-width: 808px; }` (`6 × 128px + 5 × 8px` content width so 6 photo tiles fit flush across on desktop) and remove inline `<style>` rules (`li { ... }`) that targeted only the replaced index `<ul>`/`<li>` list while preserving rules used outside `<!--START INDEX-->`.
    *   Regenerate the `<!--START INDEX-->`...`<!--END INDEX-->` region from the `blog.bananajuice.tech` checkout using the local unreleased `ssite` package: `uvx --from <abs-path-to-ssite> ssite index .` (or `uv run --project <abs-path-to-ssite> ssite index .`, keeping CWD at `blog.bananajuice.tech`).

*   **Phase 3 Checkpoint:** Inspect `git diff index.html` and verify layout in desktop and mobile viewports.

### Verification Plan

*   **Unit Tests (`ssite`):** Run `uv run pytest -W error` in `ssite`. All tests in the suite (including the updated `tests/hentry_test.py`, `tests/cli_test.py`, and `tests/index_test.py`) must pass with zero warnings, unconditionally verifying `HEntry`/`Author`/`Photo`, `extract_plain_text`, `ssite.syndicate.rss.syndicate_images`, and HTML vs. non-HTML `ssite index` escaping.
*   **Optional Full-Extra Check (`ssite`):** When `Pillow` is available, run `uv run --extra syndicate pytest -W error` to confirm no regressions with real `PIL` installed.
*   **Real-Site Integration Dry Run (`blog.bananajuice.tech`):** Run `uvx --from <abs-path-to-ssite> ssite index .` from `blog.bananajuice.tech` and inspect `git diff index.html` to verify:
    *   Titled articles (including articles with supplemental images or quotes in summaries) render as full-width `<article class="h-entry index-item">` entries with extracted `Tim Swena` / `Tim Swast` authors and escaped attributes.
    *   Untitled photo notes (single- and multi-image pixel art PNGs and animated GIFs) render as direct `<a class="index-photo-tile">` links with `loading="lazy" decoding="async"` and properly escaped `title` and `alt` attributes.
    *   No CRLF line-ending or backslash URL regressions on Windows.
*   **Visual Browser Verification (`blog.bananajuice.tech`):** Open the regenerated `index.html` locally at desktop (`>= 840px` viewport for the `808px` container), tablet (`~600px`), and narrow mobile (`375px`) widths to confirm:
    *   6 × `128px` columns on desktop, stepping down to 4/3/2 × `128px` columns on narrower viewports with nearest-neighbor (`pixelated`) rendering and centered 1:1 square cropping.
    *   Full-width articles span 100% of the container width (`flex: 0 0 100%`) at every viewport (including `375px` mobile), and subsequent photo tiles start on a new row at `128px` width without stretching lone tiles.
    *   Desktop hover tooltips display truncated note text, author, and date; clicking/tapping navigates to the target post.

--------------------------------------------------------------------------------

*Drafted with EGM*
