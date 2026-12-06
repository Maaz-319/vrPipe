from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from app.rag.types import SourceDoc


@dataclass(frozen=True)
class FileLoader:
    """Load matching files under `root`, using the POSIX relative path as `source_id`."""

    root: Path
    pattern: str

    def load(self) -> Iterator[SourceDoc]:
        if not self.root.is_dir():
            raise FileNotFoundError(f"Source directory {self.root} does not exist")
        for path in sorted(self.root.glob(self.pattern)):
            if path.is_file():
                yield SourceDoc(
                    source_id=path.relative_to(self.root).as_posix(),
                    text=path.read_text(encoding="utf-8"),
                    metadata={},
                )
