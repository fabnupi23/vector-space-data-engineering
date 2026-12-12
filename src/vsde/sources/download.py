"""Verified, atomic downloads of pinned sources.

The file is streamed to ``<name>.part``, hashed while it is written, checked against the
pinned size and SHA-256, and only then renamed into place. A file that is already present
is re-hashed instead of downloaded again.
"""

from __future__ import annotations

import hashlib
import logging
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from vsde.hashing import sha256_file
from vsde.sources.registry import SourceSpec

log = logging.getLogger(__name__)
_CHUNK = 1 << 20
_USER_AGENT = "vsde-downloader/0.1 (+reproducible research pipeline)"


class IntegrityError(RuntimeError):
    """The bytes on disk do not match the pinned size or hash."""


class UnpinnedSourceError(RuntimeError):
    """The source has no pinned hash; refusing to use unverifiable bytes."""


@dataclass(frozen=True, slots=True)
class DownloadResult:
    path: Path
    sha256: str
    size_bytes: int
    downloaded: bool


def verify(path: Path, spec: SourceSpec) -> str:
    size = path.stat().st_size
    if spec.size_bytes is not None and size != spec.size_bytes:
        raise IntegrityError(f"{path.name}: size {size} != pinned {spec.size_bytes}")
    digest = sha256_file(path)
    if spec.sha256 is not None and digest != spec.sha256:
        raise IntegrityError(f"{path.name}: sha256 {digest} != pinned {spec.sha256}")
    return digest


def fetch(spec: SourceSpec, raw_dir: Path, *, allow_unpinned: bool = False) -> DownloadResult:
    if not spec.pinned and not allow_unpinned:
        raise UnpinnedSourceError(
            f"source '{spec.name}' has no pinned sha256/size; pin it in configs/sources.yaml "
            "or pass allow_unpinned=True to record the observed hash"
        )
    if spec.url.scheme != "https":
        raise ValueError(f"source '{spec.name}': only https URLs are allowed")

    target = spec.local_path(raw_dir)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        digest = verify(target, spec)
        log.info("source already present and verified", extra={"source": spec.name})
        return DownloadResult(target, digest, target.stat().st_size, downloaded=False)

    part = target.with_name(target.name + ".part")
    request = urllib.request.Request(str(spec.url), headers={"User-Agent": _USER_AGENT})  # noqa: S310
    hasher = hashlib.sha256()
    size = 0
    log.info("downloading source", extra={"source": spec.name, "url": str(spec.url)})
    try:
        with urllib.request.urlopen(request, timeout=60) as response, part.open("wb") as out:  # noqa: S310 - https enforced above
            while chunk := response.read(_CHUNK):
                out.write(chunk)
                hasher.update(chunk)
                size += len(chunk)
        observed = hasher.hexdigest()
        if spec.size_bytes is not None and size != spec.size_bytes:
            raise IntegrityError(f"{spec.name}: downloaded {size} bytes, pinned {spec.size_bytes}")
        if spec.sha256 is not None and observed != spec.sha256:
            raise IntegrityError(f"{spec.name}: sha256 {observed} != pinned {spec.sha256}")
        part.replace(target)
    finally:
        part.unlink(missing_ok=True)
    log.info("source downloaded", extra={"source": spec.name, "bytes": size, "sha256": observed})
    return DownloadResult(target, observed, size, downloaded=True)
