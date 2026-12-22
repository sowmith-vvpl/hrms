"""
Copy the real Aptos font (Regular + Bold) into backend/app/letters/fonts/ so letters print exactly
like the originals, even on a server that does not have Microsoft 365.

Run on any PC where Microsoft 365 (Word, Excel...) has been used:  python install_letter_fonts.py
Safe to run again. The copied files are git-ignored, so they are never committed.
"""

import shutil
import sys

from app.letters import fonts


def main() -> int:
    found = fonts.find_aptos()
    if not found:
        print("Aptos was not found on this PC. Open Word once with an internet connection so Microsoft 365")
        print("downloads it, then run this again.")
        return 1

    fonts.FONT_DIR.mkdir(parents=True, exist_ok=True)
    for source, name in ((found[0], fonts.EXACT_REGULAR), (found[1], fonts.EXACT_BOLD)):
        shutil.copyfile(source, fonts.FONT_DIR / name)
        print(f"Copied {name}")
    print("Done. Restart the backend.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
