# -*- coding: utf-8 -*-
"""Write the current film roadshow script to the local sample file."""
from pathlib import Path

from example_scripts import FILM_EXAMPLE_SCRIPT


def main() -> Path:
    output = Path(__file__).with_name("sample_script.txt")
    output.write_text(FILM_EXAMPLE_SCRIPT.strip() + "\n", encoding="utf-8")
    print(f"示例剧本已写入：{output}")
    return output


if __name__ == "__main__":
    main()
