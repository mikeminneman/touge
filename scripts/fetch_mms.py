"""Resume the large FY2019 Kojiri archive in checked 16 MiB S3 ranges."""

import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests

URL = "https://virtual-shizuoka.s3.ap-northeast-1.amazonaws.com/"


def main():
    info = next(
        s
        for s in json.loads(Path("data/processed/hakone/tiles.json").read_bytes())[
            "08MF8048"
        ]["sources"]
        if s["key"] == "2019/MMS/Ground/08/MF/80/08MF8048.zip"
    )
    archive = Path("data/raw") / info["key"]
    archive.parent.mkdir(parents=True, exist_ok=True)
    if archive.is_file() and archive.stat().st_size == info["bytes"]:
        print("cached", flush=True)
        return
    part = archive.with_suffix(".part")
    state = part.with_suffix(".progress")
    size = info["bytes"]
    chunk = 16 * 1024**2
    count = (size + chunk - 1) // chunk
    if (
        not part.is_file()
        or part.stat().st_size != size
        or not state.is_file()
        or not state.read_text().startswith(info["etag"] + "\n")
    ):
        with part.open("wb") as f:
            f.truncate(size)
        state.write_text(info["etag"] + "\n")
    done = {int(s) for s in state.read_text().splitlines()[1:] if s}
    started = time.monotonic()

    def worker(i):
        a = i * chunk
        b = min(size, a + chunk) - 1
        h = {"Range": f"bytes={a}-{b}", "If-Match": f'"{info["etag"]}"'}
        for attempt in range(5):
            try:
                with requests.get(
                    URL + info["key"], headers=h, stream=True, timeout=(15, 75)
                ) as r:
                    r.raise_for_status()
                    if (
                        r.status_code != 206
                        or r.headers.get("Content-Range") != f"bytes {a}-{b}/{size}"
                    ):
                        raise OSError("S3 did not honor the requested byte range")
                    with part.open("r+b") as f:
                        f.seek(a)
                        for piece in r.iter_content(512 * 1024):
                            f.write(piece)
                        if f.tell() != b + 1:
                            raise OSError("Incomplete MMS download range")
                return i
            except (OSError, requests.RequestException) as e:
                print("retry", i, attempt, e, flush=True)
                if attempt == 4:
                    raise
                time.sleep(2**attempt)

    with ThreadPoolExecutor(10) as pool:
        pending = [pool.submit(worker, i) for i in range(count) if i not in done]
        for task in as_completed(pending):
            i = task.result()
            done.add(i)
            with state.open("a") as f:
                f.write(f"{i}\n")
            if len(done) % 10 == 0 or len(done) == 1:
                print(
                    len(done), count, round(time.monotonic() - started, 2), flush=True
                )
    if done == set(range(count)):
        part.replace(archive)
        print("complete", round(time.monotonic() - started), flush=True)


if __name__ == "__main__":
    main()
