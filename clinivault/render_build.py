"""Build the hosted demo exclusively from the pinned public MITRE dataset."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from concurrent.futures import ThreadPoolExecutor
from http.client import IncompleteRead
from time import sleep
from urllib.request import Request, urlopen

from .pipeline import build
from .query import count, RESEARCH_QUERY

BASE = "https://synthea-open-data.s3.amazonaws.com/coherent/unzipped/csv/"
FILES = {
    "patients.csv": "74d1c883ff5642b615709c3c5baae3772904840cd98f17317026ca424e8bfac3",
    "conditions.csv": "f2bf7d3ac48c8ef13ba24d3ab27eb6a2936e1ef117d458b6ac75af5dc2122203",
    "medications.csv": "24b77210359a7a68fdb040913c701d3500d7fce6902770d707160409345764c1",
    "observations.csv": "ef55fdfdb58fa4c7320bc335daba41ebde87c5891d544fac6c8d85642f5ab8d7",
}
DB = Path("outputs/render.sqlite")


CHUNK = 4 * 1024 * 1024


def fetch_part(url, start, stop):
    req = Request(url, headers={"Range": f"bytes={start}-{stop - 1}"})
    for attempt in range(3):
        try:
            with urlopen(req, timeout=60) as response:
                data = response.read(stop - start + 1)
                if response.status != 206 or len(data) != stop - start:
                    raise OSError("Incomplete dataset range")
                return data
        except (OSError, IncompleteRead):
            if attempt == 2:
                raise
            sleep(2 ** attempt)


def download(source):
    with ThreadPoolExecutor(max_workers=4) as pool:
        for name, expected in FILES.items():
            url = BASE + name
            with urlopen(Request(url, method="HEAD"), timeout=60) as response:
                size = int(response.headers["Content-Length"])
            digest = sha256()
            with (source / name).open("wb") as out:
                # Bound memory and retry individual ranges on slow connections.
                for offset in range(0, size, 4 * CHUNK):
                    parts = [pool.submit(fetch_part, url, i, min(i + CHUNK, size))
                             for i in range(offset, min(offset + 4 * CHUNK, size), CHUNK)]
                    for part in parts:
                        data = part.result()
                        digest.update(data)
                        out.write(data)
                    print(name, out.tell(), "/", size, flush=True)
            if digest.hexdigest() != expected:
                raise ValueError(f"Unexpected dataset version for {name}")
            print("Verified", name, flush=True)


def prepare():
    with TemporaryDirectory() as tmp:
        source = Path(tmp)
        download(source)
        build(source, DB, source / "privacy.key", shift_dates=True,
              progress=lambda table, _: print("Loaded", table, flush=True))
    if count(DB, RESEARCH_QUERY).get("count") != 66:
        raise ValueError("Unexpected benchmark result")


if __name__ == "__main__":
    prepare()
