from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import Any


@dataclass
class IngestedChunk:
    chunk_id: str
    document_id: str
    parent_chunk_id: str | None
    tenant_id: str
    access_roles: list[str]
    strategy: str
    chunk_index: int
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class IngestedDocument:
    document_id: str
    tenant_id: str
    title: str
    source_uri: str
    source_type: str
    content_hash: str
    version: int
    access_roles: list[str]
    raw_text: str
    metadata: dict[str, Any] = field(default_factory=dict)


def parse_source(content: str | bytes, source_type: str) -> str:
    text = content.decode("utf-8", errors="replace") if isinstance(content, bytes) else str(content)
    if source_type == "json":
        try:
            obj = json.loads(text)
            return json.dumps(obj, indent=2)
        except Exception:
            return text
    # Clean whitespace & control chars
    return re.sub(r"\s+", " ", text).strip()


def content_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def shingle_set(text: str, k: int = 3) -> set[str]:
    words = text.lower().split()
    if len(words) < k:
        return set(words)
    return {" ".join(words[i : i + k]) for i in range(len(words) - k + 1)}


def is_near_duplicate(text_a: str, text_b: str, threshold: float = 0.9) -> bool:
    sa, sb = shingle_set(text_a), shingle_set(text_b)
    if not sa or not sb:
        return False
    jaccard = len(sa & sb) / len(sa | sb)
    return jaccard >= threshold


def chunk_text(
    text: str,
    *,
    document_id: str,
    tenant_id: str,
    access_roles: list[str],
    strategy: str = "recursive",
    chunk_size: int = 320,
    overlap: int = 40,
) -> list[IngestedChunk]:
    chunks: list[IngestedChunk] = []
    if strategy == "semantic":
        sentences = re.split(r"(?<=[.!?])\s+", text)
        buf = ""
        idx = 0
        for sent in sentences:
            if len(buf) + len(sent) > chunk_size and buf:
                chunks.append(
                    IngestedChunk(
                        chunk_id=f"{document_id}-sem-{idx}",
                        document_id=document_id,
                        parent_chunk_id=None,
                        tenant_id=tenant_id,
                        access_roles=access_roles,
                        strategy="semantic",
                        chunk_index=idx,
                        content=buf.strip(),
                    )
                )
                idx += 1
                buf = sent
            else:
                buf = f"{buf} {sent}".strip()
        if buf:
            chunks.append(
                IngestedChunk(
                    chunk_id=f"{document_id}-sem-{idx}",
                    document_id=document_id,
                    parent_chunk_id=None,
                    tenant_id=tenant_id,
                    access_roles=access_roles,
                    strategy="semantic",
                    chunk_index=idx,
                    content=buf.strip(),
                )
            )
        return chunks

    if strategy == "hierarchical":
        parent_size = chunk_size * 2
        p_idx = 0
        c_idx = 0
        for p_start in range(0, max(1, len(text)), parent_size):
            p_text = text[p_start : p_start + parent_size].strip()
            if not p_text:
                continue
            p_id = f"{document_id}-par-{p_idx}"
            chunks.append(
                IngestedChunk(
                    chunk_id=p_id,
                    document_id=document_id,
                    parent_chunk_id=None,
                    tenant_id=tenant_id,
                    access_roles=access_roles,
                    strategy="hierarchical_parent",
                    chunk_index=p_idx,
                    content=p_text,
                )
            )
            for c_start in range(0, len(p_text), chunk_size):
                c_text = p_text[c_start : c_start + chunk_size].strip()
                if c_text:
                    chunks.append(
                        IngestedChunk(
                            chunk_id=f"{document_id}-ch-{c_idx}",
                            document_id=document_id,
                            parent_chunk_id=p_id,
                            tenant_id=tenant_id,
                            access_roles=access_roles,
                            strategy="hierarchical_child",
                            chunk_index=c_idx,
                            content=c_text,
                        )
                    )
                    c_idx += 1
            p_idx += 1
        return chunks

    # Default: recursive
    step = max(1, chunk_size - overlap)
    idx = 0
    for start in range(0, max(1, len(text)), step):
        part = text[start : start + chunk_size].strip()
        if part:
            chunks.append(
                IngestedChunk(
                    chunk_id=f"{document_id}-rec-{idx}",
                    document_id=document_id,
                    parent_chunk_id=None,
                    tenant_id=tenant_id,
                    access_roles=access_roles,
                    strategy="recursive",
                    chunk_index=idx,
                    content=part,
                )
            )
            idx += 1
    return chunks
