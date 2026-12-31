"""Copy new recordings from the private Hugging Face bucket to this computer, and delete the ones people asked us to delete.

    pip install huggingface_hub && hf auth login          once, with a key that can read the bucket
    python collect/fetch.py NAME/eqraa-recordings         copies to recordings/volunteers

Run it often, at least once a week: it is also how a deletion reaches this computer.
"""
import argparse
import io
import re
import shutil
import tempfile
import zipfile
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
CODE = "[A-HJ-NP-Z2-9]{8}"
PART = re.compile(rf"recordings/({CODE})/(\d+)-of-(\d+)\.zip")
DELETED = re.compile(rf"index/({CODE})\.deleted")


def join(parts):
    """One zip from the parts that the page sent: consent.json, then every clip once."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for part in parts:
            with zipfile.ZipFile(part) as p:
                for name in p.namelist():
                    if name not in z.namelist():
                        z.writestr(zipfile.ZipInfo(name), p.read(name))
    return out.getvalue()


def copy(paths, download, folder):
    """`paths` are the bucket's file names. `download` gets [(name, place on this computer)]. Returns (new, incomplete, deleted) codes."""
    folder.mkdir(parents=True, exist_ok=True)
    found, new, incomplete = defaultdict(dict), [], []
    for hit in filter(None, map(PART.fullmatch, paths)):
        found[hit[1]][int(hit[3]), int(hit[2])] = hit[0]
    deleted = {hit[1] for hit in map(DELETED.fullmatch, paths) if hit}
    for code in deleted:
        found.pop(code, None)
        (folder / f"{code}.zip").unlink(missing_ok=True)
        shutil.rmtree(folder / code, ignore_errors=True)     # an unpacked copy
    for code, parts in found.items():
        # A phone may lose its connection halfway, and send again with a different number of parts. We want a complete set.
        whole = [n for n, _ in parts if all((n, i) in parts for i in range(1, n + 1))]
        if not whole:
            incomplete.append(code)
        elif not (folder / f"{code}.zip").exists():
            with tempfile.TemporaryDirectory() as temp:
                n = max(whole)
                places = [(parts[n, i], Path(temp) / f"{i}.zip") for i in range(1, n + 1)]
                download(places)
                whole_set = join([place for _, place in places])      # stops with an error if a part was cut
            (folder / f".{code}.part").write_bytes(whole_set)
            (folder / f".{code}.part").replace(folder / f"{code}.zip")
            new.append(code)
    return new, incomplete, deleted


def main():
    from huggingface_hub import HfApi
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("bucket")
    ap.add_argument("--to", type=Path, default=HERE / "recordings/volunteers")
    args = ap.parse_args()
    api = HfApi()
    paths = [f.path for f in api.list_bucket_tree(args.bucket, recursive=True) if f.type == "file"]
    new, incomplete, deleted = copy(paths, lambda files: api.download_bucket_files(args.bucket, files, raise_on_missing_files=True), args.to)
    print(f"{len(new)} new recordings copied to {args.to}. {len(deleted)} deletions applied. {len(incomplete)} were not sent completely.")


if __name__ == "__main__":
    main()
