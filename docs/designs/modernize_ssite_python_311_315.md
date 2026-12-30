# Modernize `ssite` for Python 3.11–3.15 and Cross-Platform `uvx`

*   **Author:** Tim Swena
*   **Status:** Proposed
*   **Date:** 2026-12-30

--------------------------------------------------------------------------------

## Overview

`ssite` is a CLI tool for maintaining hand-written static HTML sites in place, without a separate build output directory. The published PyPI release (`0.4.1`) crashes on startup under `uvx ssite --help` because `ssite/__init__.py` imports `pkg_resources`, which `setuptools` releases without `pkg_resources` removed.

This design covers a `0.5.0` release that restores `ssite` across Python 3.11 through 3.15 on Windows, Linux, and macOS via a one-time PyPI upload. It focuses on the two actively used subcommands (`index` and `header`), migrates packaging to `pyproject.toml`, limits direct runtime dependencies to pure-Python packages that install without a C compiler, moves `Pillow` behind an optional `ssite[syndicate]` extra for `syndicate rss`, drops the obsolete Ubuntu 18.04 `Dockerfile`, and fixes cross-platform path, URL, timezone, and line-ending defects.

## The Problem

Invoking `uvx ssite --help` fails immediately with `ModuleNotFoundError: No module named 'pkg_resources'`. Even after removing that import, three groups of defects block running `ssite` across Python 3.11–3.15 and Windows:

*   **Outdated packaging and dependencies:** `setup.py` pins `setuptools>=28.0.0` at runtime, omits `requires-python` and PEP 517 metadata, and depends on unmaintained `html5lib` (last released in 2020) and deprecated `pytz`. `Pillow` is required unconditionally even though only the `syndicate rss` subcommand imports it; on newly released Python versions like 3.15, missing binary wheels for `Pillow` cause `uvx` to attempt a C-extension build from source and fail.
*   **Cross-platform path, URL, and line-ending defects:** Directory traversal in `blog.py` matches forward slashes only—yielding zero posts on Windows and causing `ssite index` to overwrite the index block with empty content—and slices directory prefixes in a way that corrupts paths on any OS when a trailing slash is supplied. Directory walk order is unsorted, making same-day post ordering OS-dependent. On Windows, URL builders in `blog.py`, `header.py`, `index.py`, and `syndicate/rss.py` emit backslashes in HTML `href`/`src`/`rel="canonical"` attributes, `header.py` drops trailing slashes on canonical links, and all six file writers emit CRLF (`\r\n`) endings instead of LF (`\n`).
*   **Latent runtime, CLI, and testing gaps:** Mixing posts with and without microformats2 `dt-published` timestamps triggers a timezone naive-vs-aware `TypeError` during index sorting, and `note.py` stamps a target timezone onto host-local `datetime.now()`. Running bare `ssite` exits `0` with `Got unknown command "None".`, `ssite syndicate` crashes with `AttributeError`, `hentry.py` uses deprecated `logger.warn`, `tests/rmblock_test.py` emits Python 3.12+ `SyntaxWarning` on non-raw regex strings, and core commands and modules (`header`, `hentry`, `cli`, and `blog.blogfiles`) have zero unit tests.

## Goals

*   `uvx ssite --help`, `uvx ssite --version`, `uvx ssite index`, and `uvx ssite header` succeed with exit code `0` and zero deprecation or syntax warnings across Python 3.11 through 3.15 on Windows, Linux, and macOS.
*   Direct runtime dependencies consist only of pure-Python packages (`beautifulsoup4`, `Jinja2`, `python-dateutil`, `tzdata`), and all transitive dependencies install without requiring a C compiler on Python 3.11–3.15.
*   `ssite syndicate rss` remains discoverable in `--help` and exits with code `1` before touching the filesystem when `Pillow` is absent, printing copy-pasteable `uvx` and `pip` install commands for `ssite[syndicate]`.
*   `ssite index` and `ssite header` produce identical HTML files with LF (`\n`) line endings, POSIX `/` URLs, and deterministic post order across Windows, Linux, and macOS, preventing CRLF- and backslash-only diffs against existing static-site files.
*   All `HEntry.published` timestamps (parsed from microformats2 `dt-published` elements or falling back to `YYYY/MM/DD` directory paths) normalize to timezone-aware datetimes using `default_timezone` (`"America/Los_Angeles"`) so sorting never fails on mixed post collections.
*   Packaging migrates from `setup.py` and `requirements.txt` to PEP 621 `pyproject.toml` (`requires-python = ">=3.11"`, `setuptools>=77.0.3` PEP 517 build backend, PEP 639 `license = "Apache-2.0"`), `Dockerfile` is removed, and the built `0.5.0` wheel passes local multi-version unit/smoke checks and a real-site `git diff` dry run before PyPI upload.

## Non-Goals

*   Automated CI/CD workflows or GitHub Actions release pipelines (a one-time locally verified PyPI release is sufficient).
*   Maintaining or updating the `Dockerfile` for newer Linux base images.
*   Preserving backward compatibility for external Python library imports or internal helper function signatures.
*   Adding new features or major refactors to lower-priority subcommands (`clean`, `note`, `beta_rmblock`, `syndicate rss`) beyond dependency, LF line-ending, warning, and optional-extra compatibility.
*   Migrating linting configuration to `flake8` or `ruff` in `0.5.0` (migrating linting/formatting to `ruff` is deferred to future work).
*   Replacing `argparse` with another CLI framework or migrating the flat `ssite/` package into a `src/` layout.

## Open Questions

None. Resolved during drafting:

*   **Build backend:** Use `setuptools>=77.0.3` (`setuptools.build_meta`) with PEP 639 `license = "Apache-2.0"` in `pyproject.toml`.
*   **`html.parser` serialization diffs:** `header` reads only lines before `<title>` (extracting `<link rel="canonical">`) and never re-serializes the HTML body via BeautifulSoup, so unchanged files stay byte-for-byte identical. Minor serializer formatting diffs inside `index.html` are acceptable, while structural/missing-content diffs remain release blockers.

## Critical User Journeys (CUJs)

### CUJ 1: Run `ssite` via `uvx` on a Fresh Python 3.11–3.15 Environment

*   **Given:** A user on Windows, Linux, or macOS with `uv` installed and Python 3.11, 3.12, 3.13, 3.14, or 3.15 (with no C compiler or pre-installed `setuptools` / `Pillow`).
*   **When:** The user runs `uvx ssite --help`, `uvx ssite --version`, and bare `uvx ssite`.
*   **Then:** `uvx` resolves and installs `ssite==0.5.0` without invoking a C compiler; `--help` and `--version` print CLI usage and `0.5.0` with exit code `0` and zero warnings; bare `uvx ssite` prints usage to `stderr` and exits with code `2`.

### CUJ 2: Rebuild a Blog Index Cross-Platform (`ssite index`)

*   **Given:** A site-root working directory containing a blog directory (e.g., `blog/`, passed as `indexed_dir`) holding `YYYY/MM/DD/<slug>/index.html` posts (a mix of posts with microformats2 `dt-published` timestamps and posts relying on directory path dates, including files checked out with CRLF on Windows), plus `blog/index.html` (with `<!--START INDEX-->...<!--END INDEX-->`) and `blog/index.html.jinja2`.
*   **When:** The user runs `uvx ssite index blog/` (with or without a trailing slash) from the site root on Windows, Linux, or macOS.
*   **Then:** All matching blog posts are discovered, parsed with BeautifulSoup's built-in `"html.parser"` backend, sorted deterministically as timezone-aware datetimes, and rendered into `blog/index.html` with POSIX `/` URLs and LF (`\n`) line endings. If zero posts match (or `indexed_dir` lies outside the working directory), `ssite` writes an error to `stderr`, leaves `blog/index.html` untouched, and exits with code `1`.

### CUJ 3: Replace HTML Headers and Canonical Links Cross-Platform (`ssite header`)

*   **Given:** Static HTML files (a site-root `index.html`, nested directory `index.html` / `index.htm` files, non-index `.html` pages, and a page with an existing `<link rel="canonical">`) and a Jinja2 header template on Windows, Linux, or macOS.
*   **When:** The user runs `uvx ssite header https://example.com/ . header.jinja2 <files...>`.
*   **Then:** Existing `<link rel="canonical">` values are preserved; missing canonical links are computed using POSIX `/` separators with trailing slashes for directory `index.html`/`index.htm` pages (and `https://example.com/` rather than `https://example.com/./` for site-root `index.html`); all target files are validated and rendered before writing; and updated files are written with UTF-8 encoding and LF (`\n`) line endings.

### CUJ 4: Discover and Run `ssite syndicate rss` Without and With `Pillow`

*   **Given:** A default `uvx ssite` invocation where the optional `syndicate` extra (`Pillow`) is not installed.
*   **When:** The user runs `uvx ssite syndicate rss --help`, attempts `uvx ssite syndicate rss blog`, and then runs `uvx --from "ssite[syndicate]" ssite syndicate rss blog`.
*   **Then:** `--help` exits `0` and documents all flags. Executing `ssite syndicate rss blog` without `Pillow` aborts before creating `output_dir` (default `syndicate/`) or copying images, exits with code `1` without a Python traceback, and prints install commands for both `uvx --from "ssite[syndicate]" ssite syndicate rss ...` and `pip install "ssite[syndicate]"`. Invoking with `ssite[syndicate]` loads `Pillow` and generates the RSS feed.

## Technical Plan (Architecture)

The `0.5.0` architecture preserves `ssite`'s flat package layout and `argparse` CLI structure while establishing clear boundaries for cross-platform path/URL conversion, HTML parsing, timezone normalization, UTF-8 LF file I/O, and lazy optional dependency loading.

```text
  uvx ssite [--version] <command> ...
                 |
                 v
        +------------------+
        |   ssite/cli.py   |  (zero Pillow import; stderr logging;
        |  --version, help |   required subparsers -> exit 2)
        +------------------+
         /     |       |         \
        v      v       v          v
   +------+ +------+ +---------+ +------------------------+
   |index | |header| |clean /  | | syndicate/cli.py       |
   |      | |      | |note /   | | (registers rss flags;  |
   |      | |      | |rmblock  | |  lazy-imports rss.py)  |
   +------+ +------+ +---------+ +------------------------+
        |      |          |                   |
        |      |          |        [ModuleNotFoundError: PIL]
        |      |          |         -> uvx/pip hint, exit 1
        v      v          v                   v
   +------------------------------------------------------+
   | Core Cross-Platform Contracts                        |
   |  1. Deterministic OS walk -> POSIX "/" URLs          |
   |  2. BeautifulSoup + stdlib "html.parser"             |
   |  3. python-dateutil + zoneinfo/tzdata (tz-aware)     |
   |  4. Universal-newline read -> UTF-8 LF ("\n") write  |
   +------------------------------------------------------+
```

### 1. Packaging, Metadata & Version Resolution

*   **PEP 621 `pyproject.toml`:** Replace `setup.py` and `requirements.txt` with `pyproject.toml` using `setuptools>=77.0.3` as a build-time-only backend (removing `setuptools` from runtime dependencies), `version = "0.5.0"`, `requires-python = ">=3.11"`, PEP 639 `license = "Apache-2.0"`, and explicit package discovery including `ssite*` while excluding `tests/`.
*   **Dependencies:** Direct runtime dependencies are `beautifulsoup4`, `Jinja2`, `python-dateutil`, and unconditional `tzdata` (ensuring `zoneinfo` works on Windows and minimal Linux environments without OS `/usr/share/zoneinfo`). Move `Pillow>=9.1` into `[project.optional-dependencies]` under `syndicate`, and move `pytest` into `[dependency-groups]` under `dev`. Remove `Dockerfile`.
*   **Version lookup:** `ssite/__init__.py` resolves `__version__` via stdlib `importlib.metadata.version("ssite")` with a `PackageNotFoundError` fallback so uninstalled checkouts import cleanly.

### 2. CLI Dispatch, Diagnostics & Lazy `Pillow` Boundary

*   **Built-in subcommand enforcement:** Both root `ssite/cli.py` and `ssite/syndicate/cli.py` use stdlib `argparse` required subparsers (`required=True`) so bare `ssite` or `ssite syndicate` automatically print usage to `stderr` and exit with code `2`.
*   **CLI observability:** Root CLI adds `--version` and configures `stderr` warning logging so skipped posts and operational errors surface directly to the user.
*   **Single lazy-import boundary for `syndicate rss`:** `ssite/syndicate/cli.py` registers `rss`'s five CLI arguments directly and imports `ssite.syndicate.rss` lazily only when dispatching `rss`. A single `ModuleNotFoundError` handler at that boundary prints `uvx` and `pip` install commands for `ssite[syndicate]` and exits with code `1` before touching `output_dir` (default `syndicate/`). `ssite/syndicate/rss.py` keeps standard top-level `PIL` imports, updates resampling constants to `Image.Resampling.*`, and closes `Image.open(...)` handles via context managers (closing the source image before calling external `gifsicle`, which resizes animated GIFs).

### 3. Cross-Platform Filesystem vs. Web URL Contracts

*   **Path terminology:** `site_root` is the root directory of the static site (passed explicitly to `header`; equal to `os.getcwd()` in `index` so HTML links rewrite relative to the site root). `indexed_dir` (called `index_root` inside `index.py` helpers) is the directory of timestamped posts being indexed; `index_path` defaults to `<indexed_dir>/index.html`.
*   **Deterministic blog discovery (`ssite/blog.py`):** `flatten_dir()` sorts directories and files in-place during `os.walk` and yields POSIX-normalized relative paths (`Path.relative_to().as_posix()`), eliminating both the trailing-slash prefix-truncation bug on all OSes and Windows backslash mismatches against `blogfiles()`. `index.py` and `rss.py` sort entries by `(entry.published, entry.path)` so same-day posts render in identical order across filesystems.
*   **HTML-relative URLs vs. canonical filesystem URLs:**
    *   `blog.calculate_absolute_url()` handles HTML attributes (`href`, `src`, `poster`) where leading `/` denotes site-relative links. It preserves directory-vs-file semantics (`os.path.dirname`), normalizes relative segments to `/`, maps `"."` to `""` without emitting double slashes (`//`), and normalizes `prefix` to end with `"/"`.
    *   `header.py` keeps a self-contained canonical-URL helper using logical absolute paths (`os.path.abspath`, avoiding symlink-chasing `Path.resolve()` failures) and explicit directory trailing-slash handling for `index.html`/`index.htm`, avoiding any collision with `blog.calculate_absolute_url()`'s leading-`/` branch on POSIX.
    *   `HEntry.path` (a post's directory path relative to `indexed_dir`, ending with `"/"`, e.g., `"2016/05/05/note/"`) and syndicated image URLs normalize separators to POSIX `/`.

### 4. HTML Parsing & Timezone-Aware Microformat Extraction

*   **HTML parser:** All BeautifulSoup call sites (`header.py`, `index.py`, `note.py`, `syndicate/rss.py`, alongside existing `clean.py`) pass stdlib `"html.parser"` directly, dropping unmaintained `html5lib`. `index.py:replace_urls_with_absolute` mutates `soup` in place with attribute presence guards and drops its unused `return str(soup)` re-serialization.
*   **Microformat extraction (`HEntry` & `dt-published`):** `hentry.py` extracts microformats2 `h-entry` metadata into `HEntry` records, parsing `dt-published` attributes or element text via `python-dateutil` and localizing naive datetimes (including `path_date` fallbacks) via stdlib `zoneinfo.ZoneInfo(default_timezone)` (`"America/Los_Angeles"` by default). `note.py` constructs current timestamps directly in the target `ZoneInfo` timezone rather than stamping onto host-local `datetime.now()`. Deprecated `logger.warn` calls in `hentry.py` migrate to `logger.warning`.

### 5. Deterministic LF File I/O, Index Safety & Test Hygiene

*   **Universal-newline read, LF-only write:** Every file writer (`index.py`, `header.py`, `clean.py`, `note.py`, `rmblock.py`, `syndicate/rss.py`) reads with universal newlines (`"r"`) and writes via a separate UTF-8 LF handle (`"w", newline="\n"`). Splitting `index.py` off `"r+"` prevents mixed CRLF/LF corruption on Windows checkouts and avoids truncating `index.html` if rendering fails. `header.py` validates and renders all target files in memory before writing.
*   **Fail-fast index guards:** `index.py` verifies `indexed_dir` lies within `site_root` (`os.getcwd()`) up front and aborts with exit code `1` (without modifying `index_path`) if zero blog entries are found.
*   **Warning and test hygiene:** Non-raw regex literals in `tests/rmblock_test.py` migrate to raw strings to eliminate Python 3.12+ `SyntaxWarning`, and dedicated unit tests are added for `header`, `hentry`, `cli`, `blog.blogfiles`, and `rss` paths.

## Alternatives Considered

### Alternative A: Minimal `pkg_resources`-Only Patch

*   **Pros:** Smallest diff (two files: `ssite/__init__.py` and `setup.py`); lowest immediate implementation effort.
*   **Cons:** Leaves `index` and `header` broken on Windows (`blogfiles()` matches zero posts, URLs emit backslashes, and file writers emit CRLF), keeps `Pillow` as a mandatory C-extension dependency that lags Python 3.15 binary wheels, retains unmaintained `html5lib` (2020) and deprecated `pytz`, and leaves `setup.py` and EOL Ubuntu 18.04 `Dockerfile` in place.
*   **Reason for Rejection:** Unblocks `ssite --help` on Linux/macOS only and fails the goal of running `ssite` across Python 3.11–3.15 on Windows, Linux, and macOS.

### Alternative B: Replace `python-dateutil` with Stdlib `datetime.fromisoformat()`

*   **Pros:** Eliminates one third-party runtime dependency (and its `six` transitive dependency).
*   **Cons:** `datetime.fromisoformat()` rejects surrounding whitespace in multiline `<time>` elements, unpadded dates (`2016-5-5`), and human-readable dates (`May 5, 2016`). A single non-ISO historical post or `--published_date` argument would crash `ssite index` or `ssite note`.
*   **Reason for Rejection:** `python-dateutil` is pure Python and already a dependency; keeping it preserves compatibility with existing `dt-published` content without writing custom fallback date parsers.

### Alternative C: Windows-Only `tzdata; sys_platform == "win32"` Marker

*   **Pros:** Avoids installing the ~350 KB `tzdata` wheel on macOS and standard Linux distributions that ship `/usr/share/zoneinfo`.
*   **Cons:** Fails with `ZoneInfoNotFoundError` in minimal Linux containers or stripped Linux environments without OS `tzdata`.
*   **Reason for Rejection:** Unconditional `tzdata` (~350 KB) is pure Python with zero transitive dependencies and guarantees `zoneinfo` works consistently across every OS and container environment.

### Alternative D: Leave `path_date` Fallback Timezone-Naive in `hentry.py`

*   **Pros:** Preserves the exact existing assertion in `tests/index_test.py` (`datetime.datetime(2016, 5, 5)` without `tzinfo`) when `dt-published` is absent.
*   **Cons:** Retains a latent `TypeError: can't compare offset-naive and offset-aware datetimes` crash during `entries.sort(...)` whenever a blog mixes posts with `dt-published` and posts falling back to path dates.
*   **Reason for Rejection:** Localizing `path_date` with `default_timezone` eliminates the mixed-post sorting crash with a minor test expectation update.

### Alternative E: Delete `syndicate rss` Completely

*   **Pros:** Removes ~280 lines dedicated to `syndicate rss` and eliminates `Pillow`/`gifsicle` coupling.
*   **Cons:** Removes an existing CLI subcommand without a deprecation period.
*   **Reason for Rejection:** Keeping `syndicate rss` discoverable behind an optional `ssite[syndicate]` extra preserves CLI continuity at minimal maintenance cost.

### Alternative F: Keep `Pillow` as an Unconditional Runtime Dependency

*   **Pros:** Avoids lazy-import dispatch in `ssite/syndicate/cli.py` and optional-extra packaging metadata.
*   **Cons:** Forces C-extension compilation on newly released Python versions whenever binary `Pillow` wheels are not yet published, breaking `uvx ssite` for users who never invoke `syndicate rss`.
*   **Reason for Rejection:** Moving `Pillow` to `ssite[syndicate]` keeps default `uvx ssite` installs free of mandatory C-extension builds.

### Alternative G: Update `Dockerfile` to a Newer Ubuntu LTS

*   **Pros:** Keeps containerized execution available with `gifsicle` pre-installed.
*   **Cons:** Adds ongoing base-image maintenance for a distribution path superseded by native `uvx ssite` across Windows, Linux, and macOS.
*   **Reason for Rejection:** Container distribution is out of scope for `0.5.0`.

### Alternative H: Use `hatchling` or `flit-core` as PEP 517 Build Backend

*   **Pros:** Pure-Python PEP 517 backends with slightly less configuration boilerplate.
*   **Cons:** Introduces a build backend unfamiliar to the project without reducing runtime dependencies or packaging complexity for a single-package flat layout.
*   **Reason for Rejection:** `setuptools>=77.0.3` (`setuptools.build_meta`) provides standard PEP 621/639 `pyproject.toml` support as a build-time-only dependency.

## Risks & Mitigations

*   **`html.parser` DOM divergence on omitted closing tags:** Because `ssite clean` strips `</p>` tags and `hentry.py` depends on tree hierarchy (`entry.find_all(class_="u-photo", recursive=False)` and `content_elem.children`), switching from `html5lib` to `html.parser` could alter nesting or drop elements on hand-written HTML5.
    *   *Mitigation:* Add unit tests covering omitted `</p>`/`</article>` tags and root-vs-content `u-photo` elements, and treat missing text, elements, or attributes in the pre-publish real-site `git diff` dry run as release blockers.
*   **`MarkupSafe` sdist fallback on brand-new Python releases (3.15):** `Jinja2` depends on `MarkupSafe`, which ships compiled C-extension wheels (`cp3xx`) and falls back to pure Python only during an sdist build when C compilation fails.
    *   *Mitigation:* Verify installation via `uvx --no-cache` directly on Python 3.15 (and/or with `--no-binary markupsafe` without a C compiler) before publishing.
*   **PyPI immutability with broken prior release (`0.4.1`):** PyPI forbids overwriting a version, and yanking a faulty `0.5.0` falls back to `0.4.1` (already broken on `setuptools` without `pkg_resources`).
    *   *Mitigation:* Enforce pre-publish wheel inspection, local `uvx --no-cache --from <abs_wheel>` smoke tests across Python 3.11 and 3.15, and a real-site dry run on a clean git checkout before uploading. Post-publish defects are resolved by yanking `0.5.0`, publishing `0.5.1`, and invoking `uvx --refresh ssite`.
*   **Mid-batch failures during in-place HTML edits:** `ssite header` mutates files in place; an error on file N could leave files `1..N-1` modified.
    *   *Mitigation:* Validate and render all target files in memory before writing any output; static-site repositories also retain `git checkout -- .` rollback.
*   **Trusted local execution scope:** `ssite` operates strictly on local HTML files and Jinja2 templates authored by the user (Jinja2 `autoescape=False` is intentional because templates interpolate raw HTML fragments). Multi-tenant security sandboxing and concurrent/streaming scalability are outside the tool's threat model and scale envelope.

## Non-Functional Requirements

*   **Installability Without a C Compiler:** Default `uvx ssite` dependencies (`beautifulsoup4`, `Jinja2`, `python-dateutil`, `tzdata`, plus transitive dependencies including `MarkupSafe`'s pure-Python fallback) must install without a C compiler on Python 3.11–3.15 across Windows, Linux, and macOS.
*   **Rollout & Rollback:** Execute the pre-publish Verification Plan gates before `uv publish`; roll back site edits via `git checkout -- .` and roll back package defects via PyPI yank + forward-fix `0.5.1` (`uvx --refresh ssite`).

### Future Improvements

*   **Linting and formatting:** Migrate code linting and formatting to `ruff` (replacing legacy `flake8` references).

--------------------------------------------------------------------------------

## Detailed Implementation Plan

Work is partitioned into four incremental phases; each phase leaves the repository buildable and passes its checkpoint before advancing.

### Phase 1: Packaging, Metadata & Obsolete File Cleanup

#### 1. `pyproject.toml` (Create)

*   **Type / Scope:** Build & Package Configuration (PEP 621 / PEP 639 / PEP 735)
*   **Proposed Changes:**
    *   `[build-system]`: `requires = ["setuptools>=77.0.3"]`, `build-backend = "setuptools.build_meta"`.
    *   `[project]`:
        *   `name = "ssite"`, `version = "0.5.0"`, `requires-python = ">=3.11"`.
        *   `description = "Ssite is not a static site generator. It is a collection of scripts to maintain a static site."`.
        *   `readme = "README.md"`, `license = "Apache-2.0"`, `license-files = ["LICENSE"]`.
        *   `authors = [{ name = "Tim Swast", email = "swast@google.com" }]` (carried over from `setup.py`).
        *   `classifiers`: Development Status 3 - Alpha, Python 3 / 3.11–3.15, OS Independent, Topic :: Internet (omit legacy `License :: OSI Approved :: ...` classifier, which conflicts with PEP 639 `license = "Apache-2.0"` on `setuptools>=77`).
        *   `dependencies = ["beautifulsoup4", "Jinja2", "python-dateutil", "tzdata"]`.
    *   `[project.urls]`: `Homepage = "https://github.com/tswast/ssite"`.
    *   `[project.optional-dependencies]`: `syndicate = ["Pillow>=9.1"]`.
    *   `[project.scripts]`: `ssite = "ssite.cli:main"`.
    *   `[dependency-groups]`: `dev = ["pytest"]`.
    *   `[tool.setuptools.packages.find]`: `include = ["ssite*"]` (includes `ssite` and `ssite.syndicate`; excludes `tests/`).

#### 2. `setup.py` (Delete)

*   **Type / Scope:** Legacy Build Configuration
*   **Proposed Changes:** Delete `setup.py`; all package metadata and console scripts move to `pyproject.toml`, and runtime `setuptools>=28.0.0` is dropped.

#### 3. `requirements.txt` (Delete)

*   **Type / Scope:** Legacy Dev Dependencies
*   **Proposed Changes:** Delete `requirements.txt`; `pytest` moves into `[dependency-groups]` in `pyproject.toml` (linting migrates to `ruff` in future work).

#### 4. `Dockerfile` (Delete)

*   **Type / Scope:** Obsolete Container Definition
*   **Proposed Changes:** Delete EOL Ubuntu 18.04 `Dockerfile`.

#### 5. `.gitignore` (Modify)

*   **Type / Scope:** Repository Hygiene
*   **Proposed Changes:** Add `.venv/` and `uv.lock` so local `uv run` commands do not dirty the git working tree.

#### 6. `ssite/__init__.py` (Modify)

*   **Type / Scope:** Package Entrypoint
*   **Proposed Changes:** Replace `from pkg_resources import get_distribution` with `importlib.metadata.version("ssite")` wrapped in `except importlib.metadata.PackageNotFoundError: __version__ = "0.0.0.dev0"`.

*   **Phase 1 Checkpoint:** Run `uv build` and `python -m zipfile -l dist/ssite-0.5.0-py3-none-any.whl` to confirm `ssite/` and `ssite/syndicate/` are packaged and `tests/` is absent; run `uv run python -c "import ssite; print(ssite.__version__)"`.

---

### Phase 2: Core Cross-Platform Paths, HTML Parser, Timezone & LF I/O (`blog`, `hentry`, `header`, `index` + Tests)

#### 7. `ssite/blog.py` (Modify)

*   **Type / Scope:** Cross-Platform Blog Discovery & HTML-Relative URL Resolution
*   **Proposed Changes:**
    *   In `flatten_dir(initial_path)`: sort `dirs.sort()` and `files.sort()` in-place during `os.walk` for deterministic cross-OS traversal, and yield `Path(root, file_path).relative_to(Path(initial_path)).as_posix()` instead of `root[len(initial_path) + 1 :]` + `os.path.join(...)`, fixing both trailing-slash truncation on all OSes and Windows backslashes.
    *   In `calculate_absolute_url(prefix, site_root_path, content_path, target_path)`:
        *   Normalize `prefix` to end with `"/"` when non-empty.
        *   Keep `os.path.dirname(content_path)` (preserving directory-vs-file semantics for trailing-slash `content_path` inputs).
        *   Convert `os.path.relpath(fs_target_path, start=site_root_path)` separators to `/` (`replace(os.sep, "/")`), map `"."` to `""`, and append `"/"` only when `relative_path` is non-empty and `target_path.endswith("/")` (avoiding both `https://example.com/./` and `https://example.com//`).

#### 8. `ssite/header.py` (Modify)

*   **Type / Scope:** Primary Subcommand (`header`)
*   **Proposed Changes:**
    *   Replace local `calculate_absolute_url()` with a self-contained canonical-URL helper `_canonical_url(site, site_root, content_path)` that determines `is_index = os.path.basename(content_path) in ("index.html", "index.htm")`, sets `target = os.path.dirname(content_path)` when `is_index` is `True` else `content_path`, computes `rel = Path(os.path.abspath(target)).relative_to(Path(os.path.abspath(site_root))).as_posix()` (avoiding symlink-chasing `Path.resolve()` failures), maps `"."` to `""`, ensures `site` ends with `"/"`, appends `"/"` when `is_index is True and rel is non-empty`, and returns `f"{site}{rel}"`.
    *   In `is_canonical_link(tag)`: add `and tag.has_attr("href")` so a malformed `<link rel="canonical">` without `href` does not raise `KeyError`.
    *   Switch `bs4.BeautifulSoup(previous_header, "html5lib")` to `"html.parser"`.
    *   In `main(args)`: validate and render all `content_paths` in memory first, then write each updated file with `open(content_path, "w", encoding="utf-8", newline="\n")` only after all files succeed.

#### 9. `ssite/hentry.py` (Modify)

*   **Type / Scope:** Microformats2 (`h-entry`) Extraction & Timezone Normalization
*   **Proposed Changes:**
    *   Replace `import pytz` with `from zoneinfo import ZoneInfo`.
    *   Extract `raw_published = published_elem.get("datetime") or published_elem.get_text(strip=True)` when `published_elem` exists (avoiding crashes on empty `datetime=""` or nested tags inside `<time>`).
    *   Apply timezone localization to final `date = published or path_date`: if `date.tzinfo is None`, set `date = date.replace(tzinfo=ZoneInfo(default_timezone))`, guaranteeing every `HEntry.published` is timezone-aware.
    *   Replace all four `logger.warn(...)` calls with `logger.warning(...)`.

#### 10. `ssite/index.py` (Modify)

*   **Type / Scope:** Primary Subcommand (`index`)
*   **Proposed Changes:**
    *   Remove Python 2 `from __future__ import print_function` and unused imports (`collections`, `datetime`, `re`); add `import logging`, `import sys`, `from pathlib import Path`, and `logger = logging.getLogger(__name__)`.
    *   Switch `bs4.BeautifulSoup(markup, "html5lib")` to `"html.parser"`.
    *   In `replace_urls_with_absolute`: guard attribute access with `has_attr("href")`, `has_attr("src")`, and `has_attr("poster")`, and remove the unused `return str(soup)` (callers rely on in-place mutation of `soup`).
    *   In `summary_from_path`: construct the OS path via `os.path.join(index_root, *path.split("/"))` (or `Path(index_root) / path`) so POSIX relative paths from `flatten_dir()` resolve and open on Windows without separator errors.
    *   In `extract_summary`: compute `relative_path = f"{os.path.dirname(os.path.relpath(path, start=index_root)).replace(os.sep, '/')}/"` to preserve the required trailing `"/"` and handle mixed relative/absolute inputs identically across OSes.
    *   In `main(args)`:
        *   Validate up front that `Path(os.path.abspath(indexed_dir))` is inside `Path(os.path.abspath(site_root))`; if not, log an error to `stderr` instructing the user to run from the site root and call `sys.exit(1)`.
        *   Sort entries deterministically with `entries.sort(key=lambda entry: (entry.published, entry.path), reverse=True)`.
        *   If `entries` is empty, log an error to `stderr` (`"No blog entries found in %s; leaving %s unchanged."`) and call `sys.exit(1)` without touching `index_path`.
        *   Split the single `"r+"` handle into a separate universal-newline read (`open(index_path, "r", encoding="utf-8")`) followed by an LF-only write (`open(index_path, "w", encoding="utf-8", newline="\n")`).
    *   In `add_cli_args`: fix `--template` help text to state `index.html.jinja2` and document that `index` uses the current working directory as `site_root`.

#### 11. `tests/blog_test.py` (Modify)

*   **Type / Scope:** Unit Tests (`blog`)
*   **Proposed Changes:** Keep `import datetime` (needed for `blogfiles()` assertions). Keep existing `test_flatten_dir` and `test_calculate_absolute_url` tests passing on Windows, Linux, and macOS. Add tests for `flatten_dir` called with a trailing slash, `blogfiles()` matching `YYYY/MM/DD/<slug>/index.html` and returning expected `BlogPath` datetimes while skipping non-matching files, and `calculate_absolute_url` site-root `"./"` returning `prefix` without `/./` or `//` plus `prefix` without trailing `/`.

#### 12. `tests/index_test.py` (Modify)

*   **Type / Scope:** Unit & Integration Tests (`index`)
*   **Proposed Changes:** Remove unused `import os.path`. Update `test_extract_summary_returns_summary` to assert timezone-aware `datetime.datetime(2016, 5, 5, tzinfo=ZoneInfo("America/Los_Angeles"))`. Add end-to-end `index.main()` tests (using `monkeypatch.chdir(tmp_path)`) verifying: CRLF input files write back as pure LF (`b"\r\n" not in index_path.read_bytes()`), mixed `dt-published` and path-date posts sort deterministically (including same-day tie-breaking by path), posts with omitted `</p>` tags parse without errors and produce expected HTML, generated URLs use POSIX `/` on Windows, empty post directories exit `1` without modifying `index.html`, and `indexed_dir` outside CWD exits `1`.

#### 13. `tests/header_test.py` (Create)

*   **Type / Scope:** Unit & Integration Tests (`header`)
*   **Proposed Changes:** Add tests covering `replace_header` and `header.main`: preserving existing `<link rel="canonical">`, ignoring `<link rel="canonical">` missing `href`, generating canonical links for site-root `index.html` (`https://example.com/`), nested `index.html` and `index.htm` (`https://example.com/blog/post/`), non-index `.html` (`https://example.com/about.html`), and `site` without trailing `/`; raising `ValueError` when `<title>` is missing without mutating earlier files in a batch; and converting CRLF inputs to pure LF (`b"\r\n"` absent) on write.

#### 14. `tests/hentry_test.py` (Create)

*   **Type / Scope:** Unit Tests (`hentry`)
*   **Proposed Changes:** Add tests covering `extract_hentry`: ISO `datetime` attribute parsing, empty `datetime=""` fallback to inner text, whitespace-padded and human-readable inner text via `python-dateutil`, nested tags inside `<time class="dt-published">`, naive `dt-published` localization via `ZoneInfo`, offset-aware `dt-published` preservation, `path_date` fallback localization, mixed aware/fallback sorting, and omitted `</p>`/`</article>` tags plus root-vs-content `u-photo` extraction under `"html.parser"`.

*   **Phase 2 Checkpoint:** Run `uv run pytest -W error tests/blog_test.py tests/index_test.py tests/header_test.py tests/hentry_test.py` on Windows; all tests must pass with zero warnings.

---

### Phase 3: CLI, Optional `syndicate` Extra & Secondary Subcommands (`cli`, `syndicate`, `note`, `clean`, `rmblock` + Tests)

#### 15. `ssite/cli.py` (Modify)

*   **Type / Scope:** Root CLI Dispatcher
*   **Proposed Changes:**
    *   Add a module docstring describing `ssite` for `argparse`'s `description=__doc__`.
    *   Remove Python 2 `from __future__ import print_function`; import `logging` and `ssite`.
    *   Change signature to `def main(argv=None):` passing `argv` to `parser.parse_args(argv)`.
    *   Add `-V` / `--version` (`action="version"`, `version=f"%(prog)s {ssite.__version__}"`).
    *   Pass `required=True` to `parser.add_subparsers(title="commands", dest="command", required=True)` so missing subcommands print usage to `stderr` and exit with code `2`.
    *   Configure `logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")` in `main()`.

#### 16. `ssite/syndicate/cli.py` (Modify)

*   **Type / Scope:** Syndicate Subcommand Router & Lazy `Pillow` Boundary
*   **Proposed Changes:**
    *   Remove top-level `from . import rss`.
    *   Register `rss`'s five CLI arguments (`--output_dir`, `--site_url`, `--syndication_url`, `-t`/`--template`, `indexed_dir`) directly inside `add_cli_args(parser)` with `subparsers = parser.add_subparsers(title="syndication commands", dest="syndicate", required=True)`.
    *   In `main(args)`: when `args.syndicate == "rss"`, lazily execute `from . import rss`; catch `ModuleNotFoundError as exc` when `exc.name == "PIL"` (or starts with `"PIL."`), write install commands for both `uvx --from "ssite[syndicate]" ssite syndicate rss ...` and `pip install "ssite[syndicate]"` to `sys.stderr`, and raise `SystemExit(1)` before `rss.main(args)` runs.

#### 17. `ssite/syndicate/rss.py` (Modify)

*   **Type / Scope:** Optional Subcommand (`syndicate rss`)
*   **Proposed Changes:**
    *   Retain top-level `from PIL import Image, ImageSequence` (now lazily reached via `ssite/syndicate/cli.py`).
    *   Update `Image.NEAREST` / `Image.LANCZOS` to `Image.Resampling.NEAREST` / `Image.Resampling.LANCZOS`.
    *   Wrap both `Image.open(original_path)` (in `resize_image`) and `Image.open(destination_resized)` (in `syndicate_images`) in `with` context managers, ensuring `original_path` is closed *before* invoking `resize_animation()` (`gifsicle`) on Windows.
    *   Switch `bs4.BeautifulSoup(markup, "html5lib")` to `"html.parser"`.
    *   Resolve `summary_from_path` via `os.path.join(index_root, *path.split("/"))`, normalize `HEntry.path` in `extract_summary` via `f"{os.path.dirname(os.path.relpath(path, start=index_root)).replace(os.sep, '/')}/"`, normalize syndicated `img["src"]` separators to POSIX `/`, sort entries by `(entry.published, entry.path)`, remove unused `site_url` local variable in `main()`, and open `xml_path` with `encoding="utf-8", newline="\n"`.

#### 18. `ssite/note.py` (Modify)

*   **Type / Scope:** Secondary Subcommand (`note`)
*   **Proposed Changes:** Remove unused `import re` and `import pytz`; import `ZoneInfo` from `zoneinfo`. Switch `"html5lib"` to `"html.parser"`. When `--published_date` is omitted, use `datetime.datetime.now(ZoneInfo(args.published_timezone)).replace(microsecond=0)` (fixing host-timezone mismatch); when provided and naive, attach `ZoneInfo(args.published_timezone)` via `.replace(tzinfo=...)`. Open `note_path` with `encoding="utf-8", newline="\n"`.

#### 19. `ssite/clean.py` (Modify)

*   **Type / Scope:** Secondary Subcommand (`clean`)
*   **Proposed Changes:** Remove Python 2 `from __future__ import print_function`. Update `open(output, "w", encoding="utf-8")` to pass `newline="\n"`.

#### 20. `ssite/rmblock.py` (Modify)

*   **Type / Scope:** Secondary Subcommand (`beta_rmblock`)
*   **Proposed Changes:** Update `open(content_path, "w", encoding="utf-8")` to pass `newline="\n"`.

#### 21. `tests/rmblock_test.py` (Modify)

*   **Type / Scope:** Unit Tests (`rmblock`)
*   **Proposed Changes:** Convert non-raw regex literals `"\[START\]$"` and `"\[END\]$"` to raw strings `r"\[START\]$"` and `r"\[END\]$"` to eliminate Python 3.12+ `SyntaxWarning`.

#### 22. `tests/cli_test.py` (Create)

*   **Type / Scope:** CLI Smoke & Optional-Extra Tests (`cli`, `syndicate`)
*   **Proposed Changes:** Add tests calling `ssite.cli.main(argv)` verifying: `["--help"]` exits `0`; `["--version"]` prints `ssite.__version__` and exits `0`; `[]` exits `2`; `["syndicate"]` exits `2`; `["syndicate", "rss", "--help"]` exits `0` when `PIL` is blocked via monkeypatch; `["syndicate", "rss", str(tmp_path)]` exits `1`, prints both `uvx --from "ssite[syndicate]"` and `pip install "ssite[syndicate]"` to `stderr`, and creates no `syndicate/` directory when `PIL` is blocked; and `rss.extract_summary` produces a trailing-slash POSIX `HEntry.path` (skipped only if `PIL` is not installed in the test env, or verified via stubbed `PIL`).

*   **Phase 3 Checkpoint:** Run `uv run pytest -W error` across all 7 test files; all tests must pass with zero warnings.

---

### Phase 4: Documentation, Wheel Verification & Release

#### 23. `README.md` (Modify)

*   **Type / Scope:** User & Contributor Documentation
*   **Proposed Changes:** Document Python 3.11+ support, `uvx ssite` usage (`--help`, `--version`, `index`, `header`), `pip install --upgrade ssite`, optional `ssite[syndicate]` extra (`uvx --from "ssite[syndicate]" ssite syndicate rss ...`) plus the external `gifsicle` prerequisite for animated GIFs, and running tests via `uv run pytest`.

### Verification Plan

*   **Build & Wheel Inspection:**
    *   Run `uv build` to generate `dist/ssite-0.5.0-py3-none-any.whl` and `dist/ssite-0.5.0.tar.gz`.
    *   Run `python -m zipfile -l dist/ssite-0.5.0-py3-none-any.whl` and verify `ssite/` and `ssite/syndicate/` are present and `tests/` is absent.
*   **Unit & Integration Tests (Multi-Version Python):**
    *   Mandatory floor on Windows: run `uv run --isolated --no-lock --python 3.11 pytest -W error` and `uv run --isolated --no-lock --python 3.15 pytest -W error` (using `[dependency-groups]` `dev` automatically).
    *   Additional versions (best-effort across intermediate releases): repeat for Python 3.12, 3.13, and 3.14 via `uv run --isolated --no-lock --python 3.1X pytest -W error`, and on Linux/macOS if accessible. All 7 test files must pass with zero warnings.
*   **Built-Wheel `uvx` Smoke Tests:**
    *   Using the absolute path to `dist/ssite-0.5.0-py3-none-any.whl`:
        *   Run `uvx --no-cache --from <abs_wheel> ssite --help`, `ssite --version`, and `ssite syndicate rss --help` on Python 3.11 and 3.15 (confirm exit `0` without `Pillow` and zero warnings).
        *   In a separate scratch directory, run `uvx --no-cache --from <abs_wheel> ssite syndicate rss .` (confirm exit `1`, install commands printed to `stderr`, and no `syndicate/` directory created).
        *   Verify the optional `[syndicate]` extra resolves and imports `Pillow` via `uv run --isolated --no-project --python 3.11 --with "<abs_wheel>[syndicate]" python -c "import ssite.syndicate.rss"`.
        *   Verify `MarkupSafe` installs without a C compiler on Python 3.15 (or via `--no-binary markupsafe`).
*   **Pre-Publish Real-Site Dry Run:**
    *   On a clean git checkout of the author's static site, run `uvx --no-cache --from <abs_wheel> ssite index ...` and `ssite header ...` and inspect `git diff`.
    *   Pass criteria: zero CRLF (`\r\n`) changes, zero backslash URLs, preserved canonical links, and zero missing text, elements, attributes, or broken `u-photo` entries (minor serializer formatting diffs such as attribute quoting or void-tag spacing are acceptable; any structural or missing-content diff blocks release).
*   **Post-Publish PyPI Verification:**
    *   Upload `0.5.0` via `uv publish`, then run `uvx --refresh ssite --version` and `uvx --refresh ssite --help` to confirm live PyPI resolution.

--------------------------------------------------------------------------------

*Drafted with EGM*
