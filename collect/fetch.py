"""Copy new recordings from the server to this computer, over SSH, and delete the ones people asked us to delete.

    python collect/fetch.py ubuntu@SERVER            copies to recordings/volunteers
    python collect/fetch.py ubuntu@SERVER --clear    also removes them from the server afterwards
    python collect/fetch.py --tar recordings.tar     the same from a file made by `host.sh pack`, for servers without SSH

Run it often, at least once a week: it is also how a deletion reaches this computer.
"""
import argparse
import hashlib
import io
import re
import shutil
import subprocess
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
NAME = re.compile(r"recordings/([A-HJ-NP-Z2-9]{8})\.zip")
REMOTE = "/srv/eqraa/data"


def ssh(host, key, command, data=None):
    options = ["-i", str(key)] if key else []
    return subprocess.run(["ssh", *options, host, command], input=data, stdout=subprocess.PIPE, check=True).stdout


def unpack(tar_bytes, folder):
    """Save the zips from the server's tar, and apply deleted.txt. Returns ({code: sha256}, deleted codes)."""
    got, deleted = {}, set()
    folder.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(tar_bytes)) as tar:
        for m in tar:                      # names are checked, so nothing can be written anywhere else
            name = m.name.removeprefix("./")
            if m.isfile() and (hit := NAME.fullmatch(name)):
                data = tar.extractfile(m).read()
                (folder / f"{hit[1]}.zip").write_bytes(data)
                got[hit[1]] = hashlib.sha256(data).hexdigest()
            elif m.isfile() and name == "deleted.txt":
                deleted = {c for c in tar.extractfile(m).read().decode().split() if NAME.fullmatch(f"recordings/{c}.zip")}
    for code in deleted:
        (folder / f"{code}.zip").unlink(missing_ok=True)
        shutil.rmtree(folder / code, ignore_errors=True)     # an unpacked copy
        got.pop(code, None)
    return got, deleted


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("host", nargs="?")
    ap.add_argument("--tar", type=Path)
    ap.add_argument("--key", type=Path, help="the SSH key file, if ssh doesn't find it by itself")
    ap.add_argument("--to", type=Path, default=HERE / "recordings/volunteers")
    ap.add_argument("--clear", action="store_true")
    args = ap.parse_args()
    if bool(args.host) == bool(args.tar) or args.tar and args.clear:
        ap.error("Give either a server or --tar. --clear needs a server.")
    data = args.tar.read_bytes() if args.tar else ssh(args.host, args.key, f"sudo tar -C {REMOTE} -cf - --exclude='.part-*' .")
    got, deleted = unpack(data, args.to)
    print(f"{len(got)} recordings copied to {args.to}. {len(deleted)} deletions applied.")
    if args.clear and got:
        # Remove a file only if it is still the one we copied: someone may have sent more clips since.
        lines = "".join(f"{sha}  {code}.zip\n" for code, sha in got.items()).encode()
        ssh(args.host, args.key, f"cd {REMOTE} && sudo sh -c 'cd recordings && while read -r sha name; do "
                       "echo \"$sha  $name\" | sha256sum -c --status && rm -- \"$name\"; done; true'", lines)
        print("Removed them from the server.")


if __name__ == "__main__":
    main()
