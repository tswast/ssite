# Copyright 2026, The Ssite Authors.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#    http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Create a new article-type post from Markdown."""

from collections.abc import Callable
from dataclasses import dataclass
import datetime
import logging
import os
import os.path
from pathlib import Path
import posixpath
import re
import shutil
import sys
import urllib.parse
import warnings as py_warnings
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import bs4
import dateutil.parser
import jinja2
import markdown_it
from markdown_it.token import Token
import markupsafe

import ssite.blog as blog
import ssite.hentry as hentry


logger = logging.getLogger(__name__)

DEFAULT_ARTICLE_TIMEZONE = "America/Chicago"
DEFAULT_ARTICLE_TEMPLATE = "article.jinja2.html"

_SUPPORTED_IMAGE_EXTENSIONS = frozenset(
    {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".avif"}
)
_SUPPORTED_MEDIA_EXTENSIONS = _SUPPORTED_IMAGE_EXTENSIONS | frozenset(
    {
        ".webm",
        ".mp4",
        ".m4v",
        ".mov",
        ".ogv",
        ".ogg",
        ".mp3",
        ".wav",
        ".m4a",
        ".flac",
        ".opus",
    }
)
_VAULT_IGNORED_NON_DOT_DIRS = frozenset({"venv", "node_modules"})
_WINDOWS_RESERVED_NAMES = frozenset(
    {
        "con",
        "prn",
        "aux",
        "nul",
        *(f"com{i}" for i in range(1, 10)),
        *(f"lpt{i}" for i in range(1, 10)),
    }
)
_WINDOWS_DRIVE_RE = re.compile(r"^[A-Za-z]:")
_FRONTMATTER_OPEN_RE = re.compile(r"^---[ \t]*$")
_FRONTMATTER_CLOSE_RE = re.compile(r"^(?:---|\.\.\.)[ \t]*$")
_OBSIDIAN_SIZE_RE = re.compile(r"^(\d+)(?:[xX](\d+))?$")


class ArticleValidationError(Exception):
    """Raised when Phase 1 validation finds one or more article errors."""

    def __init__(self, errors: tuple[str, ...]):
        self.errors = errors
        super().__init__("\n".join(errors))


@dataclass(frozen=True)
class ArticleAsset:
    source_path: Path
    dest_filename: str


@dataclass(frozen=True)
class RenderedArticle:
    title: str
    content: str
    summary_text: str
    photos: tuple[hentry.Photo, ...]
    assets: tuple[ArticleAsset, ...]
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class CreatedArticle:
    index_path: Path
    copied_assets: tuple[ArticleAsset, ...]


def _normalize_single_line(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _split_stem_ext(name: str) -> tuple[str, str]:
    """Split basename into ``(stem, lowercased_ext)`` on the final ``.``."""
    base = os.path.basename(name.replace("\\", "/"))
    if "." in base:
        stem, ext = base.rsplit(".", 1)
        if ext:
            return stem, f".{ext.lower()}"
    return base, ""


def parse_published_datetime(
    published_date: str | None,
    published_timezone: str = DEFAULT_ARTICLE_TIMEZONE,
) -> datetime.datetime:
    """Parse ``published_date`` into a timezone-aware ``datetime.datetime``."""
    if published_date:
        with py_warnings.catch_warnings():
            py_warnings.simplefilter("error", dateutil.parser.UnknownTimezoneWarning)
            try:
                dt = dateutil.parser.parse(published_date)
            except dateutil.parser.UnknownTimezoneWarning as exc:
                raise ValueError(
                    f"Unrecognized timezone in published date: {published_date!r}"
                ) from exc
        if dt.tzinfo is not None:
            return dt
        tz = ZoneInfo(published_timezone)
        return dt.replace(tzinfo=tz)

    tz = ZoneInfo(published_timezone)
    return datetime.datetime.now(tz).replace(microsecond=0)


def strip_frontmatter(text: str) -> str:
    """Normalize line endings to LF and strip leading YAML frontmatter if closed."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")
    if not lines or not _FRONTMATTER_OPEN_RE.match(lines[0]):
        return normalized

    for idx in range(1, len(lines)):
        if _FRONTMATTER_CLOSE_RE.match(lines[idx]):
            return "\n".join(lines[idx + 1 :])

    return normalized


def build_markdown_parser(
    markdown_path: str,
    warnings: list[str],
    errors: list[str],
) -> markdown_it.MarkdownIt:
    """Create a CommonMark + GFM table/strikethrough parser with Obsidian rules."""
    md = markdown_it.MarkdownIt(
        "commonmark", {"html": True, "breaks": False}
    ).enable(["table", "strikethrough"])

    def _obsidian_comment_block(state, startLine, endLine, silent):
        if state.sCount[startLine] - state.blkIndent >= 4:
            return False
        start = state.bMarks[startLine] + state.tShift[startLine]
        maximum = state.eMarks[startLine]
        if state.src[start:maximum].rstrip(" \t") != "%%":
            return False
        if silent:
            return True

        next_line = startLine + 1
        while next_line < endLine:
            pos = state.bMarks[next_line] + state.tShift[next_line]
            max_pos = state.eMarks[next_line]
            if state.src[pos:max_pos].rstrip(" \t") == "%%":
                state.line = next_line + 1
                return True
            next_line += 1

        warnings.append(
            f"{markdown_path}: Unclosed Obsidian comment block (%%) extends to end of file"
        )
        state.line = endLine
        return True

    def _obsidian_comment_inline(state, silent):
        if not state.src.startswith("%%", state.pos):
            return False
        end = state.src.find("%%", state.pos + 2, state.posMax)
        if end != -1:
            state.pos = end + 2
            return True
        if not silent:
            token = state.push("text", "", 0)
            token.content = "%%"
            warnings.append(
                f"{markdown_path}: Unclosed inline Obsidian comment (%%) left as literal text"
            )
        state.pos += 2
        return True

    def _obsidian_embed(state, silent):
        if not state.src.startswith("![[", state.pos):
            return False
        end = state.src.find("]]", state.pos + 3, state.posMax)
        if end == -1:
            return False

        raw_token = state.src[state.pos : end + 2]
        inner = state.src[state.pos + 3 : end]
        if not inner.strip():
            return False

        parts = [part.strip() for part in inner.split("|")]
        raw_target = parts[0]
        if not raw_target:
            return False
        modifiers = parts[1:]

        _, raw_ext = _split_stem_ext(raw_target)
        if raw_ext in _SUPPORTED_IMAGE_EXTENSIONS:
            path_part = raw_target
            fragment_part = ""
        elif "#" in raw_target:
            path_part, fragment_part = raw_target.split("#", 1)
        else:
            path_part = raw_target
            fragment_part = ""

        base_for_ext = path_part.split("?", 1)[0]
        _, base_ext = _split_stem_ext(base_for_ext)
        if base_ext not in _SUPPORTED_IMAGE_EXTENSIONS:
            if not silent:
                errors.append(
                    f"{markdown_path}: Unsupported non-image Obsidian embed: {raw_token}"
                )
            state.pos = end + 2
            return True

        width: str | None = None
        height: str | None = None
        alt_segments = modifiers
        if modifiers:
            size_match = _OBSIDIAN_SIZE_RE.fullmatch(modifiers[-1])
            if size_match:
                width = size_match.group(1)
                height = size_match.group(2)
                alt_segments = modifiers[:-1]
        alt_text = "|".join(seg for seg in alt_segments if seg)

        encoded_src = urllib.parse.quote(path_part, safe="/")
        if fragment_part:
            encoded_src = f"{encoded_src}#{fragment_part}"

        if not silent:
            token = state.push("image", "img", 0)
            token.attrSet("src", encoded_src)
            token.attrSet("alt", "")
            if width is not None:
                token.attrSet("width", width)
            if height is not None:
                token.attrSet("height", height)
            child = Token("text", "", 0)
            child.content = alt_text
            token.children = [child]

        state.pos = end + 2
        return True

    def _obsidian_wikilink(state, silent):
        if not state.src.startswith("[[", state.pos):
            return False
        end = state.src.find("]]", state.pos + 2, state.posMax)
        if end == -1:
            return False

        raw_token = state.src[state.pos : end + 2]
        inner = state.src[state.pos + 2 : end]
        if not inner.strip():
            return False

        display_text = ""
        if "|" in inner:
            target_raw, alias_raw = inner.split("|", 1)
            display_text = alias_raw.strip()
        else:
            target_raw = inner

        if not display_text:
            if "#" in target_raw:
                target_part, section_part = target_raw.split("#", 1)
                display_text = target_part.strip() or section_part.strip()
            else:
                display_text = target_raw.strip()

        if not silent:
            token = state.push("text", "", 0)
            token.content = display_text
            warnings.append(
                f'{markdown_path}: Unwrapped Obsidian wikilink {raw_token} to plain text "{display_text}"'
            )

        state.pos = end + 2
        return True

    md.block.ruler.before(
        "paragraph",
        "obsidian_comment_block",
        _obsidian_comment_block,
        {"alt": ["paragraph", "reference", "blockquote", "list"]},
    )
    md.inline.ruler.before("link", "obsidian_comment_inline", _obsidian_comment_inline)
    md.inline.ruler.before("link", "obsidian_embed", _obsidian_embed)
    md.inline.ruler.before("link", "obsidian_wikilink", _obsidian_wikilink)
    return md


def sanitize_filename(filename: str) -> str:
    """Normalize an image basename into a safe lowercase POSIX filename."""
    stem_raw, ext = _split_stem_ext(filename)
    stem = stem_raw.lower()
    cleaned = re.sub(r"[^a-z0-9._-]+", "-", stem)
    cleaned = re.sub(r"-+", "-", cleaned).strip("-.")
    if not cleaned:
        cleaned = "image"

    result = f"{cleaned}{ext}"
    if result.casefold() == "index.html":
        raise ValueError(
            "Sanitized destination filename cannot overwrite reserved 'index.html'"
        )

    base_stem = cleaned.split(".", 1)[0]
    if base_stem in _WINDOWS_RESERVED_NAMES:
        raise ValueError(
            f"Sanitized filename {result!r} uses Windows-reserved device name {base_stem!r}"
        )

    return result


def sanitize_slug(stem: str) -> str:
    """Normalize a Markdown filename stem into a URL-safe cross-platform slug."""
    if "/" in stem or "\\" in stem:
        raise ValueError(f"Invalid article slug {stem!r}: must not contain path separators")
    cleaned = re.sub(r"[^a-z0-9._-]+", "-", stem.lower())
    cleaned = re.sub(r"-+", "-", cleaned).strip("-.")
    if not cleaned or cleaned in (".", ".."):
        raise ValueError(f"Invalid article slug derived from {stem!r}")

    base = cleaned.split(".", 1)[0]
    if base in _WINDOWS_RESERVED_NAMES:
        raise ValueError(
            f"Invalid article slug {cleaned!r}: uses Windows-reserved device name {base!r}"
        )

    return cleaned


def build_vault_index(vault_root: Path) -> dict[str, list[Path]]:
    """Build a case-insensitive bare-filename index under ``vault_root``."""
    index: dict[str, list[Path]] = {}
    for root, dirs, files in os.walk(vault_root, followlinks=False):
        dirs[:] = sorted(
            d
            for d in dirs
            if not d.startswith(".") and d not in _VAULT_IGNORED_NON_DOT_DIRS
        )
        for filename in sorted(files):
            candidate = Path(root) / filename
            if candidate.is_file():
                index.setdefault(filename.casefold(), []).append(candidate)
    return index


def resolve_local_image(
    raw_src: str,
    markdown_path: Path,
    vault_root: Path | None,
    get_vault_index: Callable[[], dict[str, list[Path]]],
) -> tuple[Path | None, str | None, str]:
    """Resolve a local image ``src`` relative to ``markdown_path`` or ``vault_root``."""
    parsed = urllib.parse.urlsplit(raw_src)
    fragment = f"#{parsed.fragment}" if parsed.fragment else ""
    decoded_path = urllib.parse.unquote(parsed.path).replace("\\", "/")

    normalized_path = decoded_path
    while normalized_path.startswith("./"):
        normalized_path = normalized_path[2:]

    if not normalized_path:
        return (None, f"Empty local image path in src {raw_src!r}", fragment)

    rel_candidate = markdown_path.parent / normalized_path
    if rel_candidate.is_file():
        return (rel_candidate, None, fragment)

    if vault_root is None:
        return (
            None,
            (
                f"Missing local image {raw_src!r}: not found at {rel_candidate}. "
                "Pass --vault-root <path> to resolve images stored elsewhere in an Obsidian vault."
            ),
            fragment,
        )

    if "/" in normalized_path:
        vault_candidate = vault_root / normalized_path
        if vault_candidate.is_file():
            return (vault_candidate, None, fragment)
        return (
            None,
            (
                f"Missing local image {raw_src!r}: checked {rel_candidate} "
                f"and {vault_candidate}"
            ),
            fragment,
        )

    vault_index = get_vault_index()
    matches = vault_index.get(normalized_path.casefold(), [])
    if len(matches) == 1:
        return (matches[0], None, fragment)
    if len(matches) > 1:
        joined = ", ".join(str(p) for p in matches)
        return (
            None,
            f"Ambiguous vault image {raw_src!r}: multiple matches in {vault_root}: {joined}",
            fragment,
        )
    return (
        None,
        (
            f"Missing local image {raw_src!r}: checked {rel_candidate} "
            f"and vault root {vault_root}"
        ),
        fragment,
    )


def _next_meaningful_sibling(tag: bs4.Tag) -> bs4.Tag | bs4.NavigableString | None:
    sib = tag.next_sibling
    while sib is not None:
        if isinstance(
            sib, (bs4.Comment, bs4.ProcessingInstruction, bs4.Declaration)
        ):
            sib = sib.next_sibling
            continue
        if isinstance(sib, bs4.NavigableString) and not str(sib).strip():
            sib = sib.next_sibling
            continue
        return sib
    return None


def _add_class(tag: bs4.Tag, class_name: str) -> None:
    classes = list(tag.attrs.get("class", []))
    if class_name not in classes:
        classes.append(class_name)
    tag.attrs["class"] = classes


def resolve_source_root_image(
    raw_src: str,
    source_root: Path | None,
) -> tuple[Path | None, str | None, str]:
    """Resolve a site-relative ``/...`` image ``src`` under ``source_root``."""
    parsed = urllib.parse.urlsplit(raw_src)
    fragment = f"#{parsed.fragment}" if parsed.fragment else ""
    decoded_path = urllib.parse.unquote(parsed.path).replace("\\", "/")
    rel_part = decoded_path.lstrip("/")

    if not rel_part:
        return (None, f"Empty site-relative image path in src {raw_src!r}", fragment)

    if source_root is None:
        return (
            None,
            (
                f"Cannot resolve site-relative image {raw_src!r} without --source-root. "
                "Pass --source-root <path> to copy site-relative images from a source directory."
            ),
            fragment,
        )

    candidate = source_root / rel_part
    if candidate.is_file():
        return (candidate, None, fragment)
    return (
        None,
        f"Missing site-relative image {raw_src!r}: not found at {candidate}",
        fragment,
    )


def enhance_article_html(
    html_fragment: str,
    markdown_path: Path,
    vault_root: Path | None,
    warnings: list[str],
    errors: list[str],
    source_root: Path | None = None,
) -> RenderedArticle:
    """Extract metadata, validate/resolve local assets, and rewrite article HTML."""
    soup = bs4.BeautifulSoup(html_fragment, "html.parser")

    valid_vault_root: Path | None = vault_root
    if vault_root is not None and not vault_root.is_dir():
        errors.append(
            f"--vault-root does not exist or is not a directory: {vault_root}"
        )
        valid_vault_root = None

    valid_source_root: Path | None = source_root
    if source_root is not None and not source_root.is_dir():
        errors.append(
            f"--source-root does not exist or is not a directory: {source_root}"
        )
        valid_source_root = None

    # Prune comment-emptied <p> tags before inspecting <h1> siblings.
    for p in list(soup.find_all("p")):
        if not any(isinstance(child, bs4.Tag) for child in p.children):
            if not p.get_text().strip():
                p.decompose()

    # Title & <h1> extraction.
    title = ""
    summary_text = ""
    first_h1 = soup.find("h1")
    if first_h1 is None:
        errors.append(
            f"{markdown_path}: Draft must contain an '# ' H1 heading for the article title"
        )
    else:
        next_sib = _next_meaningful_sibling(first_h1)
        title = _normalize_single_line(hentry.extract_plain_text(first_h1))
        first_h1.decompose()
        if not title:
            errors.append(
                f"{markdown_path}: First '# ' H1 heading must not be empty"
            )

        extra_h1s = soup.find_all("h1")
        if extra_h1s:
            warnings.append(
                f"{markdown_path}: Found {len(extra_h1s)} additional <h1> heading(s) in article body"
            )

        if isinstance(next_sib, bs4.Tag) and next_sib.name == "p":
            candidate_summary = _normalize_single_line(
                hentry.extract_plain_text(next_sib)
            )
            if candidate_summary:
                summary_text = candidate_summary
                _add_class(next_sib, "p-summary")
            else:
                warnings.append(
                    f"{markdown_path}: No lead text paragraph found after <h1> to tag with class='p-summary'"
                )
        else:
            warnings.append(
                f"{markdown_path}: No lead text paragraph found after <h1> to tag with class='p-summary'"
            )

    # Local and source-root media discovery, validation, and resolution.
    vault_index_cache: dict[str, list[Path]] | None = None

    def _get_vault_index() -> dict[str, list[Path]]:
        nonlocal vault_index_cache
        if vault_index_cache is None:
            assert valid_vault_root is not None
            vault_index_cache = build_vault_index(valid_vault_root)
        return vault_index_cache

    media_targets: list[tuple[bs4.Tag, str, frozenset[str], bool]] = []
    for tag in soup.find_all(("img", "video", "audio", "source")):
        tag_name = (tag.name or "").lower()
        if tag_name == "img":
            media_targets.append((tag, "src", _SUPPORTED_IMAGE_EXTENSIONS, True))
        elif tag_name == "video":
            if tag.has_attr("src"):
                media_targets.append((tag, "src", _SUPPORTED_MEDIA_EXTENSIONS, False))
            if tag.has_attr("poster"):
                media_targets.append((tag, "poster", _SUPPORTED_IMAGE_EXTENSIONS, False))
        elif tag_name in ("audio", "source"):
            media_targets.append((tag, "src", _SUPPORTED_MEDIA_EXTENSIONS, False))

    resolved_media: list[tuple[bs4.Tag, str, Path, str, str, bool]] = []
    for tag, attr_name, allowed_exts, is_photo_img in media_targets:
        raw = (tag.attrs.get(attr_name) or "").strip()
        if not raw:
            continue

        if _WINDOWS_DRIVE_RE.match(raw) or raw.startswith("\\"):
            errors.append(
                f"{markdown_path}: OS-anchored media path is not allowed: {raw!r}"
            )
            continue

        if (
            blog.is_external_or_scheme_url(raw)
            or not urllib.parse.urlsplit(raw).path
        ):
            continue

        if raw.startswith("/"):
            resolved_path, err, fragment = resolve_source_root_image(
                raw, valid_source_root
            )
        else:
            resolved_path, err, fragment = resolve_local_image(
                raw, markdown_path, valid_vault_root, _get_vault_index
            )
        if err is not None or resolved_path is None:
            if err is not None:
                errors.append(err)
            continue

        dest_filename: str | None = None
        try:
            dest_filename = sanitize_filename(resolved_path.name)
        except ValueError as exc:
            errors.append(f"{markdown_path}: Invalid media target {raw!r}: {exc}")
            continue

        _, resolved_ext = _split_stem_ext(resolved_path.name)
        if resolved_ext not in allowed_exts:
            errors.append(
                f"{markdown_path}: Unsupported local media extension {resolved_ext!r} for {raw!r} ({resolved_path})"
            )
            continue

        try:
            with open(resolved_path, "rb"):
                pass
        except OSError as exc:
            errors.append(
                f"{markdown_path}: Unreadable local media {resolved_path}: {exc}"
            )
            continue

        resolved_media.append(
            (tag, attr_name, resolved_path.resolve(), dest_filename, fragment, is_photo_img)
        )

    # Deduplication and case-insensitive destination collision detection.
    canonical_to_dest: dict[Path, str] = {}
    dest_groups: dict[str, list[Path]] = {}
    ordered_assets: list[ArticleAsset] = []

    for _, _, canonical_path, dest_filename, _, _ in resolved_media:
        if canonical_path in canonical_to_dest:
            continue
        canonical_to_dest[canonical_path] = dest_filename
        dest_key = dest_filename.casefold()
        dest_groups.setdefault(dest_key, []).append(canonical_path)
        ordered_assets.append(ArticleAsset(canonical_path, dest_filename))

    for dest_key, sources in dest_groups.items():
        if len(sources) > 1:
            sample_name = canonical_to_dest[sources[0]]
            joined = ", ".join(str(p) for p in sources)
            errors.append(
                f"{markdown_path}: Destination asset filename collision for {sample_name!r}: {joined}"
            )

    # Warn on site-relative non-image links (<a href="/...">) without failing.
    for link in soup.find_all("a"):
        raw_href = (link.attrs.get("href") or "").strip()
        if raw_href.startswith("/") and not raw_href.startswith("//"):
            warnings.append(
                f"{markdown_path}: Site-relative link {raw_href!r} was left unchanged; "
                "verify it exists on the target site"
            )

    if errors:
        raise ArticleValidationError(tuple(errors))

    # Rewrite local media attributes and collect hentry.Photo objects for <img> tags.
    photos: list[hentry.Photo] = []
    for tag, attr_name, canonical_path, dest_filename, fragment, is_photo_img in resolved_media:
        tag.attrs[attr_name] = f"{dest_filename}{fragment}"
        if is_photo_img:
            _add_class(tag, "u-photo")
            photo = hentry.photo_template(tag, is_in_content=True)
            if photo is not None:
                photos.append(photo)

    content = str(soup).lstrip("\n")
    return RenderedArticle(
        title=title,
        content=content,
        summary_text=summary_text,
        photos=tuple(photos),
        assets=tuple(ordered_assets),
        warnings=tuple(warnings),
    )


def render_article_template(
    template_path: Path,
    article: RenderedArticle,
    published: datetime.datetime,
    slug: str,
) -> str:
    """Render ``template_path`` with Jinja2 HTML autoescaping and StrictUndefined."""
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(str(template_path.parent)),
        autoescape=True,
        undefined=jinja2.StrictUndefined,
        keep_trailing_newline=True,
    )
    template = env.get_template(template_path.name)
    return template.render(
        title=article.title,
        content=markupsafe.Markup(article.content),
        summary_text=article.summary_text,
        published=published,
        slug=slug,
        photos=article.photos,
    )


def check_rendered_hentry(
    rendered_soup: bs4.BeautifulSoup,
    rel_index_path: str,
    published: datetime.datetime,
    published_timezone: str,
    expect_summary: bool,
) -> list[str]:
    """Run an advisory ``ssite.hentry.extract_hentry`` check on rendered HTML."""
    advisory_warnings: list[str] = []
    try:
        parsed = hentry.extract_hentry(
            rel_index_path,
            published,
            rendered_soup,
            default_timezone=published_timezone,
        )
    except (ValueError, OverflowError, dateutil.parser.ParserError) as exc:
        advisory_warnings.append(
            f"{rel_index_path}: Advisory h-entry check failed to parse dt-published: {exc}"
        )
        return advisory_warnings

    if parsed is None:
        return advisory_warnings

    if not parsed.name:
        advisory_warnings.append(
            f"{rel_index_path}: Rendered HTML h-entry is missing a non-empty p-name"
        )
    if expect_summary and not parsed.summary:
        advisory_warnings.append(
            f"{rel_index_path}: Rendered HTML h-entry is missing p-summary/e-summary"
        )
    return advisory_warnings


def find_unreferenced_files(
    destination_dir: Path,
    rendered_soup: bs4.BeautifulSoup,
) -> list[str]:
    """Return sorted direct sibling filenames in ``destination_dir`` not referenced in HTML."""
    referenced: set[str] = set()
    attr_pairs = (("src",), ("href",), ("poster",))
    for tag in rendered_soup.find_all(True):
        for (attr_name,) in attr_pairs:
            raw_val = tag.attrs.get(attr_name)
            if not isinstance(raw_val, str):
                continue
            val = raw_val.strip()
            if (
                not val
                or val.startswith("#")
                or val.startswith("/")
                or blog.is_external_or_scheme_url(val)
            ):
                continue
            parsed = urllib.parse.urlsplit(val)
            decoded = urllib.parse.unquote(parsed.path).replace("\\", "/")
            if not decoded:
                continue
            norm = posixpath.normpath(decoded)
            if norm in ("", ".") or norm.startswith("../") or norm == "..":
                continue
            referenced.add(norm.casefold())

    unreferenced: list[str] = []
    for entry in destination_dir.iterdir():
        if not entry.is_file():
            continue
        if entry.name.casefold() == "index.html":
            continue
        if entry.name.casefold() not in referenced:
            unreferenced.append(entry.name)

    return sorted(unreferenced)


def create_article(
    template_path: Path | None,
    markdown_path: Path,
    published: datetime.datetime,
    published_timezone: str = DEFAULT_ARTICLE_TIMEZONE,
    blog_dir: Path = Path("."),
    vault_root: Path | None = None,
    source_root: Path | None = None,
    force: bool = False,
) -> CreatedArticle:
    """Validate, render, and write a scaffolded article and its local images."""
    blog_dir = Path(blog_dir)
    template_path = (
        Path(template_path)
        if template_path is not None
        else blog_dir / DEFAULT_ARTICLE_TEMPLATE
    )
    markdown_path = Path(markdown_path)
    vault_root = Path(vault_root) if vault_root is not None else None
    source_root = Path(source_root) if source_root is not None else None

    # Phase 1: Validate and render with zero filesystem writes.
    if not template_path.is_file():
        raise FileNotFoundError(f"Article template not found: {template_path}")
    slug = sanitize_slug(markdown_path.stem)
    rel_dir = Path(
        published.strftime("%Y"),
        published.strftime("%m"),
        published.strftime("%d"),
        slug,
    )
    destination_dir = blog_dir / rel_dir
    index_path = destination_dir / "index.html"
    if index_path.exists() and not force:
        raise FileExistsError(
            f"Destination already exists: {index_path}. Pass --force to overwrite."
        )

    raw_text = markdown_path.read_text(encoding="utf-8-sig")
    body_md = strip_frontmatter(raw_text)

    warnings_list: list[str] = []
    errors_list: list[str] = []
    md_parser = build_markdown_parser(str(markdown_path), warnings_list, errors_list)
    html_fragment = md_parser.render(body_md)

    article = enhance_article_html(
        html_fragment,
        markdown_path=markdown_path,
        vault_root=vault_root,
        warnings=warnings_list,
        errors=errors_list,
        source_root=source_root,
    )
    rendered_html = render_article_template(template_path, article, published, slug)

    # Phase 2: File-level writes and advisory post-write checks.
    existed = destination_dir.exists()
    destination_dir.mkdir(parents=True, exist_ok=True)

    for asset in article.assets:
        dest_path = destination_dir / asset.dest_filename
        if dest_path.exists() and os.path.samefile(asset.source_path, dest_path):
            continue
        shutil.copyfile(asset.source_path, dest_path)

    with open(index_path, "w", encoding="utf-8", newline="\n") as out_file:
        out_file.write(rendered_html)

    rendered_soup = bs4.BeautifulSoup(rendered_html, "html.parser")
    rel_index_posix = (rel_dir / "index.html").as_posix()
    post_warnings = list(article.warnings)
    post_warnings.extend(
        check_rendered_hentry(
            rendered_soup,
            rel_index_path=rel_index_posix,
            published=published,
            published_timezone=published_timezone,
            expect_summary=bool(article.summary_text),
        )
    )

    if existed:
        unreferenced = find_unreferenced_files(destination_dir, rendered_soup)
        if unreferenced:
            post_warnings.append(
                f"{destination_dir}: Unreferenced file(s) present in post directory: "
                + ", ".join(unreferenced)
            )

    for warning_msg in post_warnings:
        logger.warning("%s", warning_msg)

    return CreatedArticle(index_path=index_path, copied_assets=article.assets)


def add_cli_args(parser):
    parser.add_argument(
        "--blog-dir",
        help="path to root directory for YYYY/MM/DD/<slug>/index.html output",
        default=".",
    )
    parser.add_argument(
        "--published-date",
        help="publication date/time string (defaults to now in --published-timezone)",
        default=None,
    )
    parser.add_argument(
        "--published-timezone",
        help=(
            "IANA timezone name when --published-date is omitted or lacks an offset "
            f"(default: {DEFAULT_ARTICLE_TIMEZONE})"
        ),
        default=DEFAULT_ARTICLE_TIMEZONE,
    )
    parser.add_argument(
        "--vault-root",
        help="optional Obsidian vault root directory for resolving vault-wide image references",
        default=None,
    )
    parser.add_argument(
        "--source-root",
        help="optional source site root directory for resolving site-relative (/...) image references",
        default=None,
    )
    parser.add_argument(
        "-t",
        "--template",
        help=(
            "path to article Jinja2 template "
            f"(default: {DEFAULT_ARTICLE_TEMPLATE} in --blog-dir)"
        ),
        default=None,
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="overwrite existing index.html and copied images while keeping unrelated sibling files",
    )
    parser.add_argument("markdown_path", help="path to input Markdown draft")


def main(args):
    try:
        published = parse_published_datetime(
            args.published_date, args.published_timezone
        )
        result = create_article(
            template_path=Path(args.template) if args.template else None,
            markdown_path=Path(args.markdown_path),
            published=published,
            published_timezone=args.published_timezone,
            blog_dir=Path(args.blog_dir),
            vault_root=Path(args.vault_root) if args.vault_root else None,
            source_root=Path(args.source_root) if args.source_root else None,
            force=bool(args.force),
        )
    except ArticleValidationError as exc:
        for err in exc.errors:
            logger.error("%s", err)
        sys.exit(1)
    except (
        FileExistsError,
        ValueError,
        dateutil.parser.ParserError,
        ZoneInfoNotFoundError,
        jinja2.TemplateError,
        OSError,
    ) as exc:
        logger.error("%s", exc)
        sys.exit(1)

    print(
        f"Created {result.index_path} (copied {len(result.copied_assets)} asset(s))"
    )
