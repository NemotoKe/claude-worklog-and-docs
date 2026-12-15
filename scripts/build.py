"""Build the portable installer from the same files used by repository installs."""
from pathlib import Path
import runpy

PROJECT = Path(__file__).resolve().parents[1]
SETUP = PROJECT / "claude_setup.py"
OUTPUT = PROJECT / "dist" / SETUP.name


def literal(body):
    # Keep Markdown and Python readable when opening the standalone installer.
    quote = "'" * 3
    if quote in body or not body.endswith("\n"):
        return repr(body)
    return "r" + quote + body + quote


def main():
    source = SETUP.read_text(encoding="utf-8")
    begin = source.index("# BEGIN PROJECT FILES\n")
    end = source.index("# END PROJECT FILES\n") + len("# END PROJECT FILES\n")
    files = runpy.run_path(str(SETUP))["FILES"]
    entries = "".join(f'\n    "{name}": {literal(body)},\n' for name, body in files.items())
    bundle = source[:begin] + "FILES={\n" + entries + "}\n" + source[end:]
    compile(bundle, str(OUTPUT), "exec")
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text(bundle, encoding="utf-8")
    print(OUTPUT)


if __name__ == "__main__":
    main()
