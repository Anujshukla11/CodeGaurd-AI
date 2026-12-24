"""Defensive ZIP archive validation and extraction for repository uploads.

Protects against:
- Invalid/corrupted ZIP files
- Oversized uploads and decompression bombs (streaming byte cap)
- Excessive file/entry counts
- Path traversal (`..`), absolute paths, Windows drive prefixes, backslash escapes
- Symbolic links stored via POSIX external attributes
"""

from __future__ import annotations

from pathlib import Path, PurePosixPath
import shutil
import stat
import zipfile

MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 MB compressed upload cap
MAX_UNCOMPRESSED_BYTES = 60 * 1024 * 1024  # 60 MB total extracted cap
MAX_ZIP_ENTRIES = 1500
MAX_SINGLE_FILE_BYTES = 10 * 1024 * 1024  # 10 MB per extracted file
_CHUNK_SIZE = 65536


class ZipSecurityError(ValueError):
    """Raised when an uploaded archive violates safety or validity rules."""


class ZipLimitError(ZipSecurityError):
    """Raised when an archive exceeds size or entry-count limits (HTTP 413)."""


def _validate_member_path(raw_name: str, dest_root: Path) -> Path:
    if "\x00" in raw_name:
        raise ZipSecurityError(f"Archive entry contains null byte: {raw_name!r}")
    normalized = raw_name.replace("\\", "/")
    if not normalized or normalized.startswith("/"):
        raise ZipSecurityError(f"Archive entry uses an absolute path: {raw_name!r}")
    # Reject Windows drive letters like `C:/evil.java` or `C:foo`
    if len(normalized) >= 2 and normalized[1] == ":" and normalized[0].isalpha():
        raise ZipSecurityError(f"Archive entry uses a drive prefix: {raw_name!r}")

    pure = PurePosixPath(normalized)
    if any(part == ".." for part in pure.parts):
        raise ZipSecurityError(f"Archive entry attempts path traversal: {raw_name!r}")

    rel_parts = [p for p in pure.parts if p not in ("", ".")]
    if not rel_parts:
        raise ZipSecurityError(f"Archive entry has invalid empty path: {raw_name!r}")

    resolved_root = dest_root.resolve()
    target = (resolved_root / Path(*rel_parts)).resolve()
    try:
        target.relative_to(resolved_root)
    except ValueError as exc:
        raise ZipSecurityError(f"Archive entry escapes extraction directory: {raw_name!r}") from exc
    return target


def _is_symlink_info(info: zipfile.ZipInfo) -> bool:
    mode = (info.external_attr >> 16) & 0o170000
    return mode == stat.S_IFLNK


def _unwrap_single_root(dest_root: Path) -> Path:
    """If a GitHub-style ZIP contains a single top-level folder, return that folder."""
    entries = [p for p in dest_root.iterdir()]
    if len(entries) == 1 and entries[0].is_dir():
        return entries[0]
    return dest_root


def safe_extract_zip(
    zip_path: Path,
    dest_root: Path,
    *,
    max_upload_bytes: int = MAX_UPLOAD_BYTES,
    max_uncompressed_bytes: int = MAX_UNCOMPRESSED_BYTES,
    max_entries: int = MAX_ZIP_ENTRIES,
    max_single_file_bytes: int = MAX_SINGLE_FILE_BYTES,
) -> Path:
    """Validate and stream-extract `zip_path` into `dest_root`. Returns repository root."""
    if not zip_path.is_file():
        raise ZipSecurityError("Uploaded archive file is missing.")
    upload_size = zip_path.stat().st_size
    if upload_size == 0:
        raise ZipSecurityError("Uploaded ZIP file is empty.")
    if upload_size > max_upload_bytes:
        raise ZipLimitError(
            f"ZIP archive exceeds maximum allowed upload size ({max_upload_bytes // (1024 * 1024)} MB)."
        )

    dest_root.mkdir(parents=True, exist_ok=True)
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            infos = zf.infolist()
            if not infos:
                raise ZipSecurityError("ZIP archive contains no files.")
            if len(infos) > max_entries:
                raise ZipLimitError(
                    f"ZIP archive contains {len(infos)} entries, exceeding limit of {max_entries}."
                )

            # Pre-validate headers before extracting any byte
            declared_total = 0
            validated: list[tuple[zipfile.ZipInfo, Path]] = []
            for info in infos:
                if _is_symlink_info(info):
                    raise ZipSecurityError(f"Archive contains disallowed symlink entry: {info.filename!r}")
                if info.is_dir():
                    # Validate directory paths too so traversal directories cannot be created
                    _validate_member_path(info.filename, dest_root)
                    continue
                if info.file_size > max_single_file_bytes:
                    raise ZipLimitError(
                        f"Entry '{info.filename}' exceeds single-file limit "
                        f"({max_single_file_bytes // (1024 * 1024)} MB)."
                    )
                declared_total += max(0, info.file_size)
                if declared_total > max_uncompressed_bytes:
                    raise ZipLimitError(
                        f"Declared uncompressed size exceeds limit "
                        f"({max_uncompressed_bytes // (1024 * 1024)} MB)."
                    )
                target = _validate_member_path(info.filename, dest_root)
                validated.append((info, target))

            if not validated:
                raise ZipSecurityError("ZIP archive contains directories only (no files).")

            # Stream-extract while enforcing real uncompressed byte caps (blocks spoofed headers!)
            total_written = 0
            for info, target in validated:
                target.parent.mkdir(parents=True, exist_ok=True)
                file_written = 0
                with zf.open(info, "r") as src, target.open("wb") as dst:
                    while True:
                        chunk = src.read(_CHUNK_SIZE)
                        if not chunk:
                            break
                        file_written += len(chunk)
                        total_written += len(chunk)
                        if file_written > max_single_file_bytes:
                            raise ZipLimitError(
                                f"Actual extracted size of '{info.filename}' exceeds single-file limit."
                            )
                        if total_written > max_uncompressed_bytes:
                            raise ZipLimitError(
                                f"Actual extracted size exceeds limit "
                                f"({max_uncompressed_bytes // (1024 * 1024)} MB)."
                            )
                        dst.write(chunk)
    except (zipfile.BadZipFile, zipfile.LargeZipFile, RuntimeError) as exc:
        shutil.rmtree(dest_root, ignore_errors=True)
        raise ZipSecurityError(f"Invalid or unsupported ZIP archive: {exc}") from exc
    except Exception:
        shutil.rmtree(dest_root, ignore_errors=True)
        raise

    return _unwrap_single_root(dest_root)

