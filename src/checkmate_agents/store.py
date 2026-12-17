"""Artifact store addressed by content hash. Writing the same bytes twice is a no-op."""

from __future__ import annotations

from pathlib import Path

from checkmate_agents.hashing import sha256_bytes


class ArtifactCorrupted(RuntimeError):
    pass


class ArtifactStore:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, digest: str) -> Path:
        return self.root / digest[:2] / digest

    def put(self, data: bytes) -> str:
        digest = sha256_bytes(data)
        path = self._path(digest)
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_bytes(data)
            tmp.replace(path)
        return digest

    def put_text(self, text: str) -> str:
        return self.put(text.encode("utf-8"))

    def get(self, digest: str) -> bytes:
        data = self._path(digest).read_bytes()
        if sha256_bytes(data) != digest:
            raise ArtifactCorrupted(f"artifact {digest[:12]} does not match its hash")
        return data

    def get_text(self, digest: str) -> str:
        return self.get(digest).decode("utf-8")

    def has(self, digest: str) -> bool:
        return self._path(digest).exists()
