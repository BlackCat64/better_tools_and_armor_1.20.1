
import subprocess
import io
import struct
import zlib
from pathlib import Path
from PIL import Image

# Configuration
ROOT = Path("src")
DRY_RUN = False
USE_GIT_HISTORY = True

VALID_HEADER = b"\x89PNG\r\n\x1a\n"
BROKEN_HEADER = b"\x89PNG\n\x1a\n"


def git(*args):
    return subprocess.check_output(
        ["git", *args],
        stderr=subprocess.DEVNULL
    )


def is_valid_png(data):
    if not data.startswith(VALID_HEADER):
        return False

    # Validate every PNG chunk and its CRC checksum.
    try:
        offset = len(VALID_HEADER)

        while offset + 12 <= len(data):
            length = struct.unpack_from(">I", data, offset)[0]
            end = offset + 12 + length

            if end > len(data):
                return False

            chunk_type = data[offset + 4:offset + 8]
            chunk_data = data[offset + 8:end - 4]

            expected_crc = struct.unpack_from(
                ">I", data, end - 4
            )[0]

            actual_crc = zlib.crc32(
                chunk_type + chunk_data
            ) & 0xFFFFFFFF

            if expected_crc != actual_crc:
                return False

            offset = end

            if chunk_type == b"IEND":
                if length != 0 or offset != len(data):
                    return False
                break
        else:
            return False

        # Validate image structure.
        with Image.open(io.BytesIO(data)) as image:
            if image.format != "PNG":
                return False
            image.verify()

        # Ensure pixel data can actually be decoded.
        with Image.open(io.BytesIO(data)) as image:
            image.load()

        return True

    except Exception:
        return False


def repair_header(data):
    if not data.startswith(BROKEN_HEADER):
        return None

    repaired = VALID_HEADER + data[len(BROKEN_HEADER):]

    if is_valid_png(repaired):
        return repaired

    return None


def repair_from_git(path, current):
    filename = path.as_posix()

    try:
        commits = git(
            "log",
            "--format=%H",
            "HEAD",
            "--",
            filename
        ).decode().splitlines()

    except subprocess.CalledProcessError:
        return None, None

    for commit in commits:
        try:
            historical = git(
                "show",
                f"{commit}:{filename}"
            )
        except subprocess.CalledProcessError:
            continue

        # Check whether this historical version is
        # the exact original before CRLF conversion.
        if historical.replace(b"\r\n", b"\n") == current:
            if is_valid_png(historical):
                return historical, commit

    return None, None


def main():
    total = 0
    valid = 0
    header_fixed = 0
    git_fixed = 0
    failed = []

    for path in sorted(ROOT.rglob("*.png")):
        total += 1
        current = path.read_bytes()

        if is_valid_png(current):
            valid += 1
            continue

        # Method 1: Repair the PNG signature.
        repaired = repair_header(current)

        if repaired is not None:
            if not DRY_RUN:
                path.write_bytes(repaired)

            header_fixed += 1
            action = "WOULD FIX" if DRY_RUN else "FIXED"

            print(f"{action} (header): {path}")
            continue

        # Method 2: Recover exact original from Git.
        if USE_GIT_HISTORY:
            repaired, commit = repair_from_git(path, current)

            if repaired is not None:
                if not DRY_RUN:
                    path.write_bytes(repaired)

                git_fixed += 1
                action = "WOULD FIX" if DRY_RUN else "FIXED"

                print(f"{action} (git): {path}")
                print(f"  Commit: {commit[:8]}")
                continue

        # Neither repair method succeeded.
        failed.append(path)
        print(f"UNREPAIRABLE: {path}")

    print("\n" + "=" * 50)
    print("TEXTURE REPAIR SUMMARY")
    print("=" * 50)

    print(f"Total textures:       {total}")
    print(f"Already valid:        {valid}")
    print(f"Header repairs:       {header_fixed}")
    print(f"Git repairs:          {git_fixed}")
    print(f"Total repairable:     {header_fixed + git_fixed}")
    print(f"Unrepairable:         {len(failed)}")

    if failed:
        print("\nRemaining corrupted textures:")

        for path in failed:
            print(f"  {path}")

    if DRY_RUN:
        print("\nDRY RUN: No files were modified.")
        print("Set DRY_RUN = False to apply repairs.")


if __name__ == "__main__":
    main()
