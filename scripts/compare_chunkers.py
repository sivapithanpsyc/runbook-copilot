"""Print chunk counts, section paths, and text lengths for chunker comparison."""

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.services.chunking import chunk_markdown


FENCED_FIXTURE = """# Operations
Intro text before the first subheading.
~~~markdown
# comment inside a fence
## also not a heading
~~~
## Rollback
Restore the previous release.
"""


def report(label: str, text: str, source_name: str) -> None:
    chunks = chunk_markdown(text, source_name)
    print(f"{label}: count={len(chunks)}")
    for chunk in chunks:
        print(
            f"  index={chunk.chunk_index} header_path={chunk.header_path!r} "
            f"chars={len(chunk.text)}"
        )


if __name__ == "__main__":
    sample = (ROOT / "samples" / "deploy.md").read_text(encoding="utf-8")
    report("samples/deploy.md", sample, "deploy.md")
    report("fenced fixture", FENCED_FIXTURE, "fenced.md")
