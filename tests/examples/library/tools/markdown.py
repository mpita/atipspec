"""Shows a page of docs/ in a terminal, without its marks: python tools/markdown.py docs/requirements.md"""

import re
import sys
from pathlib import Path


def plain(text):
    return re.sub(r"(?m)^#+ |[*`]", "", text)


if __name__ == "__main__":
    print(plain(Path(sys.argv[1]).read_text(encoding="utf-8")))
