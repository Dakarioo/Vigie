"""Check an installed package: « vigie app » starts, and serves its interface and its API.

    python scripts/smoke_app.py path/to/vigie

Only the standard library is used, so that it runs outside the development environment.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path


def main() -> None:
    command = Path(sys.argv[1]).absolute()  # the working directory changes below
    environment = {**os.environ, "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1"}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        process = subprocess.Popen(
            [command, "app", "--no-browser", "--port", "8765"],
            cwd=folder,
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding="utf-8",
        )
        try:
            assert process.stdout
            lines = []
            for line in process.stdout:
                lines.append(line)
                if found := re.search(r"http://\S+", line):
                    check(found.group())
                    return
            raise SystemExit("vigie app stopped:\n" + "".join(lines))
        finally:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/PID", str(process.pid), "/T", "/F"], capture_output=True
                )
            else:
                process.terminate()
            process.wait(20)


def check(address: str) -> None:
    origin = address.split("/session")[0]
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))

    def read(path: str) -> bytes:
        with opener.open(path, timeout=20) as response:
            return response.read()

    page = read(address).decode()
    script = re.search(r'src="(/assets/[^"]+\.js)"', page)
    if script is None:
        raise SystemExit("The interface is missing from the package.")
    size = len(read(origin + script.group(1)))
    info = json.loads(read(f"{origin}/api/v1/system/info"))
    print(f"Vigie {info['version']} : interface ({size // 1024} Ko) et API disponibles.")


if __name__ == "__main__":
    main()
