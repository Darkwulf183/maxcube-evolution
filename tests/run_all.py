"""Run every test script in its own interpreter (each installs its own stubs).

    pip install "maxcube-api==0.4.3"
    python tests/run_all.py

Set MAXCUBE_API_PATH to a maxcube-api source checkout to use that instead.
"""
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
failed = []
for script in sorted(HERE.glob("test_*.py")):
    result = subprocess.run([sys.executable, "-I", str(script)], capture_output=True, text=True)
    status = "ok" if result.returncode == 0 else "FAILED"
    print(f"{status:6} {script.name}")
    if result.returncode != 0:
        failed.append(script.name)
        print(result.stdout[-3000:], result.stderr[-3000:], sep="\n")
print(f"\n{len(failed)} failed" if failed else "\nall tests passed")
sys.exit(1 if failed else 0)
