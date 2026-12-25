
import subprocess
from pathlib import Path

# Replace with the line-ending conversion commit hash
BAD_COMMIT = "8012ca2d1ce03233be936cf272e6b92ee7878d06"

# Set to False after reviewing the preview
DRY_RUN = False


def git(*args):
    return subprocess.check_output(["git", *args])


good_commit = BAD_COMMIT + "^"

changed_files = git(
    "diff",
    "--name-only",
    "--diff-filter=M",
    "-z",
    good_commit,
    BAD_COMMIT,
    "--",
    "*.png"
).decode("utf-8").split("\0")

restored = 0
skipped = 0

for filename in filter(None, changed_files):
    path = Path(filename)

    if not path.is_file():
        print(f"SKIPPED (deleted): {filename}")
        skipped += 1
        continue

    original = git("show", f"{good_commit}:{filename}")
    corrupted = git("show", f"{BAD_COMMIT}:{filename}")
    current = path.read_bytes()

    # Confirm the change was purely CRLF -> LF
    if original.replace(b"\r\n", b"\n") != corrupted:
        print(f"SKIPPED (other changes): {filename}")
        skipped += 1
        continue

    # Avoid overwriting subsequent texture changes
    if current != corrupted:
        print(f"SKIPPED (modified since): {filename}")
        skipped += 1
        continue

    if not DRY_RUN:
        path.write_bytes(original)

    action = "WOULD RESTORE" if DRY_RUN else "RESTORED"
    #print(f"{action}: {filename}")
    restored += 1

print(f"\nTextures eligible for restoration: {restored}")
print(f"Textures skipped: {skipped}")

if DRY_RUN:
    print("Dry run only. No files were modified.")