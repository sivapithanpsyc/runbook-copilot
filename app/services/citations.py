import json
import logging
import re

from app.services.retrieval import SearchHit


logger = logging.getLogger("runbookcopilot")
_CHUNK_CITATION_RE = re.compile(r"[^\[\]\r\n]+#\d+")


class CitationFilter:
    """Keep only inline chunk references that belong to retrieved hits."""

    def __init__(self, hits: list[SearchHit]):
        self.hits = {
            f"{hit.source_name}#{hit.chunk_index}": hit
            for hit in hits
        }
        self.pending = ""
        self.cited_ids: list[str] = []

    def feed(self, text: str) -> str:
        value = self.pending + text
        self.pending = ""
        output: list[str] = []
        cursor = 0

        while cursor < len(value):
            opening = value.find("[", cursor)
            if opening < 0:
                output.append(value[cursor:])
                break

            output.append(value[cursor:opening])
            closing = value.find("]", opening + 1)
            if closing < 0:
                candidate = value[opening:]
                if len(candidate) > 256:
                    output.append(candidate[:-256])
                    self.pending = candidate[-256:]
                else:
                    self.pending = candidate
                break

            chunk_id = value[opening + 1 : closing]
            if _CHUNK_CITATION_RE.fullmatch(chunk_id):
                if chunk_id in self.hits:
                    output.append(value[opening : closing + 1])
                    if chunk_id not in self.cited_ids:
                        self.cited_ids.append(chunk_id)
                else:
                    logger.warning(
                        "citation.invalid chunk_id=%s reason=not_retrieved",
                        json.dumps(chunk_id, ensure_ascii=True),
                    )
            else:
                output.append(value[opening : closing + 1])
            cursor = closing + 1

        return "".join(output)

    def finish(self) -> str:
        pending = self.pending
        self.pending = ""
        return pending