"""Copy new recordings from the server to this computer, over SSH, and delete the ones people asked us to delete.

    python collect/fetch.py ubuntu@SERVER            copies to recordings/volunteers
    python collect/fetch.py ubuntu@SERVER --clear    also removes them from the server afterwards
    python collect/fetch.py --tar recordings.tar     the same from a file made by `host.sh pack`, for servers without SSH

Run it often, at least once a week: it is also how a deletion reaches this computer.
"""
import argparse
import hashlib
import re
import shutil
import subprocess
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
NAME = re.compile(r"recordings/([A-HJ-NP-Z2-9]{8})\.zip")
REMOTE = "/srv/eqraa/data"
PIECE = 1 << 20


def ssh_command(host, key, command):
    return ["ssh", *(["-i", str(key)] if key else []), host, command]


def unpack(stream, folder, finished=lambda: None):
    """Save the zips from the server's tar, and apply deleted.txt. Returns ({code: sha256}, deleted codes).
    The tar is read piece by piece, never all in memory. The zips wait in .part until the whole tar has arrived and
    finished() has agreed (it raises an error if not), so a transfer that was cut short changes and deletes nothing."""
    got, deleted = {}, set()
    part = folder / ".part"
    shutil.rmtree(part, ignore_errors=True)                  # left by a run that was killed
    part.mkdir(parents=True, exist_ok=True)
    try:
        with tarfile.open(fileobj=stream, mode="r|*", bufsize=PIECE) as tar:
            for m in tar:                  # names are checked, so nothing can be written anywhere else
                name = m.name.removeprefix("./")
                if m.isfile() and (hit := NAME.fullmatch(name)):
                    sha, data = hashlib.sha256(), tar.extractfile(m)
                    with open(part / f"{hit[1]}.zip", "wb") as out:
                        while piece := data.read(PIECE):
                            sha.update(piece)
                            out.write(piece)
                    got[hit[1]] = sha.hexdigest()
                elif m.isfile() and name == "deleted.txt":
                    deleted = {c for c in tar.extractfile(m).read().decode().split() if NAME.fullmatch(f"recordings/{c}.zip")}
            # A tar ends with two empty blocks, and the loop has read one. It also stops, without an error, where a tar was cut between two files.
            if tar.fileobj.read(tarfile.BLOCKSIZE) != bytes(tarfile.BLOCKSIZE):
                raise tarfile.ReadError("The tar is not complete. Nothing was changed.")
        finished()
        for code in deleted:
            (folder / f"{code}.zip").unlink(missing_ok=True)
            shutil.rmtree(folder / code, ignore_errors=True)     # an unpacked copy
            got.pop(code, None)
        for code in got:
            (part / f"{code}.zip").replace(folder / f"{code}.zip")
    finally:
        shutil.rmtree(part, ignore_errors=True)
    return got, deleted


def unpack_ssh(command, folder):
    """unpack() straight from what an ssh command prints."""
    with subprocess.Popen(command, stdout=subprocess.PIPE) as ssh:
        def finished():
            while ssh.stdout.read(PIECE):                    # let it finish: tar pads its end
                pass
            if ssh.wait():
                raise subprocess.CalledProcessError(ssh.returncode, command)
        try:
            return unpack(ssh.stdout, folder, finished)
        except tarfile.ReadError:
            finished()                                       # if the connection failed, say that instead
            raise
        except BaseException:
            ssh.kill()                                       # such as a full disk: don't wait for the rest
            raise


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
    if args.tar:
        with open(args.tar, "rb") as file:
            got, deleted = unpack(file, args.to)
    else:
        got, deleted = unpack_ssh(ssh_command(args.host, args.key, f"sudo tar -C {REMOTE} -cf - --exclude='.part-*' ."), args.to)
    print(f"{len(got)} recordings copied to {args.to}. {len(deleted)} deletions applied.")
    if args.clear and got:
        # Remove a file only if it is still the one we copied: someone may have sent more clips since.
        lines = "".join(f"{sha}  {code}.zip\n" for code, sha in got.items()).encode()
        subprocess.run(ssh_command(args.host, args.key, f"cd {REMOTE} && sudo sh -c 'cd recordings && while read -r sha name; do "
                       "echo \"$sha  $name\" | sha256sum -c --status && rm -- \"$name\"; done; true'"), input=lines, stdout=subprocess.PIPE, check=True)
        print("Removed them from the server.")


if __name__ == "__main__":
    main()
