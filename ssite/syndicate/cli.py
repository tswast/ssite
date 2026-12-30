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

"""Commands to syndicate content to other platforms."""

import sys


def _add_rss_cli_args(parser):
    parser.add_argument(
        "--output_dir",
        help="path to write blog.xml and syndicated images to. ",
        default="syndicate/",
    )
    parser.add_argument(
        "--site_url",
        help="URL of site (must end in /)",
        default="https://www.timswast.com/",
    )
    parser.add_argument(
        "--syndication_url",
        help="URL of syndication site (must end in /)",
        default="http://syndicate.timswast.com/",
    )
    parser.add_argument(
        "-t",
        "--template",
        help="path to index blog.xml template.",
        default="syndicate/blog.jinja2.xml",
    )
    parser.add_argument("indexed_dir", help="path to root of a directory to be indexed")


def add_cli_args(parser):
    subparsers = parser.add_subparsers(
        title="syndication commands", dest="syndicate", required=True
    )
    rss_parser = subparsers.add_parser("rss", help="Syndicate content to an RSS file.")
    _add_rss_cli_args(rss_parser)


def main(args):
    if args.syndicate == "rss":
        try:
            from . import rss
        except ModuleNotFoundError as exc:
            if exc.name == "PIL" or (exc.name and exc.name.startswith("PIL.")):
                print(
                    'Pillow is required for "ssite syndicate rss".\n'
                    "Run with uvx:\n"
                    '  uvx --from "ssite[syndicate]" ssite syndicate rss ...\n'
                    "Or install with pip:\n"
                    '  pip install "ssite[syndicate]"',
                    file=sys.stderr,
                )
                raise SystemExit(1) from None
            raise
        rss.main(args)
