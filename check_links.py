# /AI - Vygenerováno s pomocí AI pro kontrolu odkazů na screenshoty
import re
import sys
from pathlib import Path

DEFAULT_FILES = [Path("notes.md"), Path("README.md")]
LINK_PATTERN = re.compile(r"\((screenshots/[^)\s]+)\)")


def exists_case_sensitive(path: Path) -> bool:
    """Ověří existenci souboru včetně přesné shody velikosti písmen (důležité pro GitHub)."""
    if not path.exists():
        return False
    current = Path(".")
    for part in path.parts:
        entries = {p.name for p in current.iterdir()}
        if part not in entries:
            return False
        current = current / part
    return True


def main() -> None:
    files = [Path(arg) for arg in sys.argv[1:]] if len(sys.argv) > 1 else DEFAULT_FILES

    total_links = 0
    dead_links: list[tuple[Path, int, str]] = []

    for md_file in files:
        if not md_file.exists():
            print(f"[CHYBA] Soubor nenalezen: {md_file}")
            sys.exit(2)

        lines = md_file.read_text(encoding="utf-8").splitlines()
        file_links = 0

        for line_no, line in enumerate(lines, start=1):
            for match in LINK_PATTERN.finditer(line):
                rel_path = match.group(1)
                total_links += 1
                file_links += 1
                target = Path(rel_path)

                if not exists_case_sensitive(target):
                    dead_links.append((md_file, line_no, rel_path))

        print(f"{md_file}: nalezeno {file_links} odkazů")

    print("-" * 50)
    print(f"Celkem odkazů: {total_links} | Mrtvých odkazů: {len(dead_links)}")

    if dead_links:
        print("\nNalezené mrtvé odkazy:")
        for md_file, line_no, rel_path in dead_links:
            print(f"  - {md_file}:{line_no} -> {rel_path}")
        sys.exit(1)
    else:
        print("Všechny odkazy jsou platné.")


if __name__ == "__main__":
    main()
