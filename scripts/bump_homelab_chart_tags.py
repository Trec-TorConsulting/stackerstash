#!/usr/bin/env python3
"""Bump stackerstash image tags in the live HomeLab values.yaml."""

from __future__ import annotations

import argparse
import pathlib
import re
import sys


def _replace_section_image(text: str, section: str, image_name: str, tag: str) -> str:
    pattern = (
        rf"({re.escape(section)}:\n(?:.*\n)*?"
        rf"  image: registry\.maddscientist\.com/{re.escape(image_name)}:)[^\s]+"
    )
    updated, count = re.subn(pattern, rf"\g<1>{tag}", text, count=1)
    if count != 1:
        raise SystemExit(f"could not update {section}.image ({image_name}) in values.yaml")
    return updated


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("values", type=pathlib.Path, help="Path to HomeLab values.yaml")
    parser.add_argument("--backend-tag", default="", help="Backend image tag")
    parser.add_argument("--frontend-tag", default="", help="Frontend image tag")
    args = parser.parse_args()

    if not args.backend_tag and not args.frontend_tag:
        raise SystemExit("pass --backend-tag and/or --frontend-tag")
    if not args.values.is_file():
        raise SystemExit(f"missing values file: {args.values}")

    text = args.values.read_text()
    if args.backend_tag:
        text = _replace_section_image(text, "backend", "stackerstash-backend", args.backend_tag)
        print(f"backend -> {args.backend_tag}")
    if args.frontend_tag:
        text = _replace_section_image(text, "frontend", "stackerstash-frontend", args.frontend_tag)
        print(f"frontend -> {args.frontend_tag}")

    args.values.write_text(text)
    print(f"Updated {args.values}")
    print("Commit this file in HomeLab-Redo before: make deploy")
    return 0


if __name__ == "__main__":
    sys.exit(main())
