#!/usr/bin/env python
# coding: utf-8

# Copyright 2018, The Ssite Authors.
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

"""Replace the header (before title tag) in HTML files. (Beta)"""

import logging
import os
import os.path
from pathlib import Path
import re
import subprocess
import sys

import bs4
import jinja2


logger = logging.getLogger(__name__)

_IGNORED_DIRS = {".bzr", ".dat", ".hg", ".git", ".svn", ".venv", "venv", "node_modules"}
_TEMPLATE_SUFFIXES = (
    ".jinja2.html",
    ".jinja2.htm",
    ".jinja.html",
    ".jinja.htm",
    ".j2.html",
    ".j2.htm",
)


def _collect_content_paths(content_paths):
    collected = []
    seen = set()
    for raw_path in content_paths:
        if os.path.isdir(raw_path):
            for root, dirs, files in os.walk(raw_path):
                dirs[:] = sorted(d for d in dirs if d not in _IGNORED_DIRS)
                for filename in sorted(files):
                    lower = filename.lower()
                    if lower.endswith((".html", ".htm")) and not lower.endswith(
                        _TEMPLATE_SUFFIXES
                    ):
                        full = os.path.join(root, filename)
                        key = os.path.normcase(os.path.abspath(full))
                        if key not in seen:
                            seen.add(key)
                            collected.append(full)
        else:
            key = os.path.normcase(os.path.abspath(raw_path))
            if key not in seen:
                seen.add(key)
                collected.append(raw_path)
    return collected


def _git_changed_files(site_root):
    try:
        top = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=site_root,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()
        status = subprocess.run(
            ["git", "status", "--porcelain=v1", "-z", "-uall"],
            cwd=site_root,
            check=True,
            capture_output=True,
        ).stdout
    except FileNotFoundError:
        logger.error("git is required when using --git-changed.")
        sys.exit(1)
    except subprocess.CalledProcessError as exc:
        stderr = (
            exc.stderr.decode("utf-8", errors="replace")
            if isinstance(exc.stderr, bytes)
            else (exc.stderr or "")
        )
        logger.error("Failed to query git status in %s: %s", site_root, stderr.strip())
        sys.exit(1)

    git_root = Path(top)
    changed = set()
    tokens = status.split(b"\x00")
    i = 0
    while i < len(tokens):
        entry = tokens[i]
        i += 1
        if not entry:
            continue
        xy = entry[:2].decode("ascii", errors="replace")
        rel_path = entry[3:].decode("utf-8", errors="surrogateescape")
        if xy[0] in ("R", "C") or xy[1] in ("R", "C"):
            # Consume the extra original-path NUL field for renames/copies.
            i += 1
        if "D" in xy:
            continue
        full_path = git_root / rel_path
        changed.add(os.path.normcase(os.path.abspath(str(full_path))))
    return changed


def _canonical_url(site, site_root, content_path):
    filename = os.path.basename(content_path)
    is_index = filename in ("index.html", "index.htm")
    target = os.path.dirname(content_path) if is_index else content_path
    rel = (
        Path(os.path.abspath(target))
        .relative_to(Path(os.path.abspath(site_root)))
        .as_posix()
    )
    if rel == ".":
        rel = ""
    if site and not site.endswith("/"):
        site = f"{site}/"
    if is_index and rel:
        rel += "/"
    return f"{site}{rel}"


def is_canonical_link(tag):
    return (
        tag.name == "link"
        and tag.has_attr("rel")
        and "canonical" in tag["rel"]
        and tag.has_attr("href")
    )


def replace_header(content_path, site, site_root, header_template):
    with open(content_path, "r", encoding="utf-8") as in_file:
        content = in_file.read()
    header_lines = []
    output_lines = []
    end_prog = re.compile(r"^\s*<title>")
    header_ended = False

    for line in content.split("\n"):
        if end_prog.match(line):
            header_ended = True
        if header_ended:
            output_lines.append(line)
        else:
            header_lines.append(line)

    if not header_ended:
        raise ValueError(f"no <title> tag found in {content_path}")
    previous_header = "\n".join(header_lines)

    canonical_link = None
    soup = bs4.BeautifulSoup(previous_header, "html.parser")
    canonical_links = soup.find_all(is_canonical_link)
    if canonical_links:
        # Use the existing canonical link if present
        canonical_link = canonical_links[0]["href"]
    else:
        # Otherwise, calculate a link to the content itself.
        canonical_link = _canonical_url(site, site_root, content_path)

    new_header = header_template.render(rel_canonical=canonical_link)
    return "\n".join([new_header] + output_lines)


def main(args):
    with open(args.template_path, "r", encoding="utf-8") as ft:
        header_template = jinja2.Template(ft.read())
    site_root = os.path.abspath(args.site_root)
    content_paths = _collect_content_paths(args.content_path)
    if getattr(args, "git_changed", False):
        changed = _git_changed_files(site_root)
        content_paths = [
            p
            for p in content_paths
            if os.path.normcase(os.path.abspath(p)) in changed
        ]
    rendered = []
    for content_path in content_paths:
        content = replace_header(
            os.path.abspath(content_path),
            args.site,
            site_root,
            header_template,
        )
        rendered.append((content_path, content))
    for content_path, content in rendered:
        with open(content_path, "w", encoding="utf-8", newline="\n") as out_file:
            out_file.write(content)


def add_cli_args(parser):
    parser.add_argument(
        "--git-changed",
        action="store_true",
        help="only update files with uncommitted or untracked git changes",
    )
    parser.add_argument("site", help="base URL of site")
    parser.add_argument("site_root", help="path to site root directory")
    parser.add_argument("template_path", help="path to header template (jinja2)")
    parser.add_argument(
        "content_path",
        help="path to HTML file(s) or directory(ies) to update",
        nargs="+",
    )
