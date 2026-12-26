"""Run the fixed candidate engineering workflow using the bundled reference runtime."""
import argparse
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tempfile
import zipfile


def run(output):
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    bundle = Path(__file__).resolve().parents[1] / "engines" / "reference-runtime.zip"
    with tempfile.TemporaryDirectory() as directory:
        runtime = Path(directory)
        with zipfile.ZipFile(bundle) as archive:
            seen = set()
            for item in archive.infolist():
                path = PurePosixPath(item.filename)
                if (str(path) != item.filename or path.is_absolute() or
                        any(p in (".", "..") for p in path.parts) or
                        "\\" in item.filename or ":" in item.filename or
                        item.filename.casefold() in seen or
                        item.external_attr >> 16 != 0o100644):
                    raise ValueError("Unsafe runtime ZIP member")
                seen.add(item.filename.casefold())
                target = runtime.joinpath(*path.parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.read(item))
        commands = [
            ("engine", ["-m", "engineering", "engine", "--out", str(output / "engine")]),
            ("catalog", ["-m", "engineering.v003_workbench", "catalog"]),
            ("compare", ["-m", "engineering.v003_workbench", "compare", "A", "C"]),
            ("export", ["-m", "engineering.v003_workbench", "export", str(output / "workbench")]),
            ("verify", ["-m", "engineering.v003_workbench", "verify", str(output / "workbench")]),
        ]
        for name, args in commands:
            result = subprocess.run([sys.executable, "-E", "-B", *args], cwd=runtime,
                                    capture_output=True, check=True, timeout=60)
            (output / (name + ".stdout.txt")).write_bytes(result.stdout)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output")
    run(parser.parse_args().output)
