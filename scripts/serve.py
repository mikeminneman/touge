"""Serve the local presentation only, with fast refresh during development."""

import argparse
import webbrowser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import ClassVar
from urllib.request import urlopen


class Local(SimpleHTTPRequestHandler):
    extensions_map: ClassVar = {
        **SimpleHTTPRequestHandler.extensions_map,
        ".webp": "image/webp",
        ".geojson": "application/geo+json",
        ".js": "text/javascript",
        ".mjs": "text/javascript",
    }

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def list_directory(self, path):
        self.send_error(404)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8711)
    parser.add_argument("--open", action="store_true", help="Open the local dashboard")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1] / "site"
    url = f"http://127.0.0.1:{args.port}/"
    if args.open:
        try:
            with urlopen(url + "progress.json", timeout=1) as response:
                if response.read() == (root / "progress.json").read_bytes():
                    webbrowser.open(url)
                    raise SystemExit
        except OSError:
            pass
    with ThreadingHTTPServer(
        ("127.0.0.1", args.port), partial(Local, directory=str(root))
    ) as server:
        print(f"Touge · {url}")
        if args.open:
            webbrowser.open(url)
        server.serve_forever()
