#!/usr/bin/env python3
"""Match FinaSU's optional directory-entry checks to the selected SUSFS source."""

import re
import sys
from pathlib import Path


def align_api(driver: str, susfs: str) -> str:
    # Match definitions, not prototypes or comments. Backports make the kernel
    # version alone insufficient to determine which API is linked.
    susfs = re.sub(r"//[^\n]*|/\*.*?\*/", "", susfs, flags=re.S)
    fuse = "susfs_is_fuse_dirent_sus_path"
    if fuse in driver and not re.search(rf"\bbool\s+{fuse}\s*\([^;{{}}]*\)\s*{{", susfs):
        # Like SUSFS readdir, leave the entry alone when ilookup misses.
        driver = driver.replace(f"extern bool {fuse}(struct super_block *sb, u64 ino);\n", "")
        driver = driver.replace(f"return {fuse}(sb, ino);", "return false;")
        if fuse in driver:
            raise ValueError("unrecognized FUSE helper reference")

    inode = "susfs_is_inode_sus_path"
    if inode in driver:
        signature = re.search(rf"\bbool\s+{inode}\s*\(([^;{{}}]*)\)\s*{{", susfs)
        if not signature:
            raise ValueError("missing SUSFS inode helper definition")
        args = signature[1]
        if re.fullmatch(r"\s*struct\s+inode\s*\*\s*\w+\s*", args):
            # Select the existing single-argument declaration and call together,
            # including on 6.6 and newer kernels.
            driver = re.sub(
                rf"^#if LINUX_VERSION_CODE >= KERNEL_VERSION\(6, 6, 0\)\n"
                rf"[^\n]*{inode}\([^\n]+\n#else\n([^\n]*{inode}\([^\n]+)\n#endif$",
                r"\1", driver, flags=re.M,
            )
            if re.search(rf"\b{inode}\s*\([^;{{}}]*,", driver):
                raise ValueError("unrecognized two-argument inode helper reference")
        elif not re.fullmatch(r"\s*struct\s+mnt_idmap\s*\*\s*\w+\s*,\s*struct\s+inode\s*\*\s*\w+\s*", args):
            raise ValueError("unsupported SUSFS inode helper signature")
    return driver


def main(path: Path, susfs: Path) -> None:
    if not path.exists():  # FinaSU before 2.2
        return
    original = path.read_text(encoding="utf-8")
    try:
        updated = align_api(original, susfs.read_text(encoding="utf-8"))
    except ValueError as error:
        sys.exit(f"::error::FinaSU {path.name}: {error}")
    if updated != original:
        path.write_text(updated, encoding="utf-8", newline="\n")
        print("Aligned FinaSU directory-entry checks with the selected SUSFS API")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
