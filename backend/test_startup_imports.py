"""The cheapest possible guard against shipping an app that cannot start.

v2.32.22 went out with an empty `version.py` and the container crash-looped
on `ImportError: cannot import name 'VERSION'`. Every unit test passed —
none of them imported the startup path. This one does nothing else.

    docker exec mediaassistant-dev python /app/test_startup_imports.py
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main() -> int:
    failed = []

    def check(label, fn):
        try:
            fn()
            print(f"  ok    {label}")
        except Exception as e:
            failed.append(label)
            print(f"  FAIL  {label}: {type(e).__name__}: {e}")

    def version():
        from version import VERSION, VERSION_DATE
        assert VERSION and VERSION.count(".") == 2, f"unplausible Version: {VERSION!r}"
        assert VERSION_DATE, "VERSION_DATE fehlt"

    def app():
        import main
        assert main.app.routes, "keine Routen registriert"

    def pipeline():
        from pipeline import run_pipeline  # noqa: F401

    def watcher():
        from filewatcher import start_filewatcher  # noqa: F401

    def exiftool():
        import subprocess
        out = subprocess.run(["exiftool", "-ver"], capture_output=True, text=True, timeout=30).stdout.strip()
        found = tuple(int(x) for x in out.split("."))
        assert not (13, 20) <= found < (13, 68), f"ExifTool {out}: CVE-2026-151084, ab 13.68 behoben"

    def packages():
        from importlib.metadata import distributions

        def norm(name):
            return re.sub(r"[-_.]+", "-", name).lower()

        def lines(name):
            with open(os.path.join(HERE, name)) as f:
                return [x for x in (line.split("#")[0].strip() for line in f) if x]

        fixed = {}
        for line in lines("requirements.txt"):
            m = re.fullmatch(r"([A-Za-z0-9._-]+)==([A-Za-z0-9.+!]+)", line)
            assert m, f"ohne feste Version: {line}"
            fixed[norm(m[1])] = m[2]
        needed = {norm(re.match(r"[A-Za-z0-9._-]+", line)[0]) for line in lines("requirements.in")}
        assert needed <= set(fixed), f"fehlt in requirements.txt: {sorted(needed - set(fixed))}"
        installed = {norm(d.metadata["Name"]): d.version for d in distributions()}
        for tool in ("pip", "setuptools", "wheel"):  # part of the Python image
            installed.pop(tool, None)
        other = sorted(f"{n} {fixed.get(n)} / {installed.get(n)}"
                       for n in set(fixed) | set(installed) if fixed.get(n) != installed.get(n))
        assert not other, f"requirements.txt / installiert: {other}"

    check("version.py liefert VERSION und VERSION_DATE", version)
    check("main.py importiert und registriert Routen", app)
    check("pipeline importiert", pipeline)
    check("filewatcher importiert", watcher)
    check("ExifTool führt keinen Code aus Bildern aus (CVE-2026-151084)", exiftool)
    check("Pakete: alle mit fester Version, genau so installiert", packages)

    print(f"\n{6 - len(failed)}/6 bestanden")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
