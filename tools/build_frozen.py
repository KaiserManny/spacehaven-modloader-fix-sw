"""Build a frozen Mod Loader with checkout-relative traceback paths."""
import os
from pathlib import Path
import subprocess
import sys

from cx_Freeze import setup


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    sys.path.insert(0, str(root))
    subprocess.run([sys.executable, "tools/date_text_fix/build_patch.py"], check=True)
    setup(
        options={"build_exe": {"replace_paths": [(str(root), "."), ("*", ".")]}},
        script_args=["build_exe", *sys.argv[1:]],
    )
