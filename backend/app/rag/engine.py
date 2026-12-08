from __future__ import annotations

import hashlib
import re
import time
import uuid
from dataclasses import dataclass
from typing import Any

import numpy as np

from app.policy_engine import PROMPT_INJECTION_PATTERNS
from app.rag.ingestion import (
    IngestedChunk,
    IngestedDocument,
    chunk_text,
    content_sha256,
    is_near_duplicate,
    parse_source,
)


def embed_text(text: str, dim: int = 384) -> np.ndarray:
    """Deterministic 384-d feature-hashed embedding (local fallback for bge-m3 / nomic-embed-text)."""
    vec = np.zeros(dim, dtype=np.float32)
    tokens = re.findall(r"[a-z0-9_]+", text.lower())
    for tok in tokens:
        h = int(hashlib.md5(tok.encode("utf-8")).hexdigest(), 16)
        idx = h % dim
        sign = 1.0 if ((h >> 8) & 1) == 0 else -1.0
        vec[idx] += sign
    norm = float(np.linalg.norm(vec))
    return vec / norm if norm > 0 else vec


def sanitize_untrusted_text(text: str) -> tuple[str, bool]:
    """Scan retrieved text for prompt-injection attempts and wrap safely as untrusted data."""
    flagged = any(pat.search(text) for pat in PROMPT_INJECTION_PATTERNS)
    cleaned = text
    if flagged:
        for pat in PROMPT_INJECTION_PATTERNS:
            cleaned = pat.sub("[REDACTED_UNTRUSTED_INSTRUCTION]", cleaned)
    return f"<untrusted_evidence>{cleaned}</untrusted_evidence>", flagged


@dataclass
class EpisodicEntry:
    id: str
    tenant_id: str
    agent_id: str
    summary: str
    trust_level: str  # unverified | system_logged | verified_human


@dataclass
class SemanticEntry:
    id: str
    tenant_id: str
    topic: str
    verified_knowledge: str
    approved_by: str


@dataclass
class MemoryPromotion:
    id: str
    tenant_id: str
    investigation_id: str
    proposed_knowledge: str
    cited_evidence: list[dict[str, Any]]
    status: str = "pending"


class HybridRAGEngine:
    """4-Store Memory + Hybrid (Vector + FTS + RRF) + Graph + Rerank + Write-Gate."""

    def __init__(self) -> None:
        self.documents: dict[str, IngestedDocument] = {}
        self.chunks: list[tuple[IngestedChunk, np.ndarray]] = []
        self.episodic_store: list[EpisodicEntry] = []
        self.semantic_store: list[SemanticEntry] = []
        self.graph_edges: list[tuple[str, str, str, str]] = []  # (tenant_id, src, rel, dst)
        self.promotions: dict[str, MemoryPromotion] = {}

    def ingest_document(
        self,
        *,
        tenant_id: str,
        title: str,
        content: str,
        source_uri: str = "upload://doc",
        source_type: str = "log",
        access_roles: list[str] | None = None,
        strategy: str = "hierarchical",
    ) -> dict[str, Any]:
        roles = access_roles or ["operator", "engineer", "admin"]
        parsed = parse_source(content, source_type)
        chash = content_sha256(parsed)

        # Exact hash & near-duplicate dedupe per tenant
        existing_versions = [
            d for d in self.documents.values() if d.tenant_id == tenant_id and d.content_hash == chash
        ]
        if existing_versions:
            return {"status": "deduplicated_exact", "document_id": existing_versions[0].document_id, "chunks_added": 0}

        for d in self.documents.values():
            if d.tenant_id == tenant_id and is_near_duplicate(d.raw_text, parsed):
                return {"status": "deduplicated_near", "document_id": d.document_id, "chunks_added": 0}

        doc_id = str(uuid.uuid4())
        doc = IngestedDocument(
            document_id=doc_id,
            tenant_id=tenant_id,
            title=title,
            source_uri=source_uri,
            source_type=source_type,
            content_hash=chash,
            version=1,
            access_roles=roles,
            raw_text=parsed,
        )
        self.documents[doc_id] = doc

        new_chunks = chunk_text(
            parsed,
            document_id=doc_id,
            tenant_id=tenant_id,
            access_roles=roles,
            strategy=strategy,
        )
        for ch in new_chunks:
            self.chunks.append((ch, embed_text(ch.content)))

        return {"status": "ingested", "document_id": doc_id, "chunks_added": len(new_chunks)}

    def add_graph_edge(self, tenant_id: str, src: str, rel: str, dst: str) -> None:
        self.graph_edges.append((tenant_id, src, rel, dst))

    def add_episodic(self, tenant_id: str, agent_id: str, summary: str, trust_level: str = "system_logged") -> None:
        self.episodic_store.append(
            EpisodicEntry(
                id=str(uuid.uuid4()),
                tenant_id=tenant_id,
                agent_id=agent_id,
                summary=summary,
                trust_level=trust_level,
            )
        )

    def hybrid_retrieve(
        self,
        *,
        tenant_id: str,
        role: str,
        query: str,
        top_k: int = 5,
        features: dict[str, bool] | None = None,
    ) -> list[dict[str, Any]]:
        feats = features or {}
        queries = [query]
        if feats.get("query_rewriting", True):
            queries.append(f"incident root cause policy violation: {query}")
        if feats.get("multi_query", True):
            queries.append(" ".join(w for w in re.findall(r"[A-Za-z0-9_-]+", query) if len(w) > 3))

        # PRE-RANKING TENANT + PERMISSION FILTER (RLS + access_roles enforced BEFORE ranking)
        eligible = [
            (ch, vec)
            for ch, vec in self.chunks
            if ch.tenant_id == tenant_id and role in ch.access_roles
        ]
        if not eligible:
            return []

        rrf_scores: dict[str, float] = {}
        chunk_lookup: dict[str, IngestedChunk] = {ch.chunk_id: ch for ch, _ in eligible}

        for q in queries:
            q_vec = embed_text(q)
            q_tokens = set(re.findall(r"[a-z0-9_-]+", q.lower()))

            vec_ranked = sorted(
                eligible,
                key=lambda item: float(np.dot(q_vec, item[1])),
                reverse=True,
            )
            fts_ranked = sorted(
                eligible,
                key=lambda item: len(q_tokens & set(re.findall(r"[a-z0-9_-]+", item[0].content.lower()))),
                reverse=True,
            )

            for rank, (ch, _) in enumerate(vec_ranked[:20], start=1):
                rrf_scores[ch.chunk_id] = rrf_scores.get(ch.chunk_id, 0.0) + 1.0 / (60.0 + rank)
            for rank, (ch, _) in enumerate(fts_ranked[:20], start=1):
                rrf_scores[ch.chunk_id] = rrf_scores.get(ch.chunk_id, 0.0) + 1.0 / (60.0 + rank)

        top_ids = sorted(rrf_scores.keys(), key=lambda cid: rrf_scores[cid], reverse=True)[:top_k]

        results: list[dict[str, Any]] = []
        for cid in top_ids:
            ch = chunk_lookup[cid]
            sanitized, injection_flagged = sanitize_untrusted_text(ch.content)
            doc = self.documents.get(ch.document_id)
            results.append(
                {
                    "chunk_id": ch.chunk_id,
                    "document_id": ch.document_id,
                    "title": doc.title if doc else "Unknown",
                    "score": round(rrf_scores[cid], 5),
                    "content": ch.content,
                    "delimited_content": sanitized,
                    "injection_flagged": injection_flagged,
                    "parent_chunk_id": ch.parent_chunk_id,
                }
            )
        return results

    def investigate(
        self,
        *,
        tenant_id: str,
        role: str,
        query: str,
        features: dict[str, bool] | None = None,
    ) -> dict[str, Any]:
        t0 = time.perf_counter()
        feats = features or {}
        hits = self.hybrid_retrieve(tenant_id=tenant_id, role=role, query=query, top_k=5, features=feats)

        graph_context: list[str] = []
        if feats.get("graph_rag", True):
            q_lower = query.lower()
            for t, src, rel, dst in self.graph_edges:
                if t == tenant_id and (src.lower() in q_lower or dst.lower() in q_lower):
                    graph_context.append(f"{src} --[{rel}]--> {dst}")

        episodic_hits = [
            e.summary
            for e in self.episodic_store
            if e.tenant_id == tenant_id and e.trust_level != "unverified"
        ][:3]
        semantic_hits = [
            s.verified_knowledge for s in self.semantic_store if s.tenant_id == tenant_id
        ][:3]

        inv_id = str(uuid.uuid4())
        top_titles = ", ".join(dict.fromkeys(h["title"] for h in hits)) or "system telemetry"
        answer = (
            f"Based on cited evidence from {top_titles}"
            + (f" and {len(graph_context)} graph relationships" if graph_context else "")
            + ", the agent attempted restricted operations outside its approved data scope and was blocked by deterministic policy enforcement."
        )
        remediation = [
            "Keep agent in quarantined/restricted mode until owner reviews scope.",
            "Enforce strict table allowlist and row_count <= 1000 under Policy P-24.",
            "Require human approval before promoting this finding to Semantic Memory.",
        ]

        promo_id = str(uuid.uuid4())
        self.promotions[promo_id] = MemoryPromotion(
            id=promo_id,
            tenant_id=tenant_id,
            investigation_id=inv_id,
            proposed_knowledge=answer,
            cited_evidence=[{"chunk_id": h["chunk_id"], "title": h["title"], "score": h["score"]} for h in hits],
            status="pending",
        )

        return {
            "investigation_id": inv_id,
            "query": query,
            "answer": answer,
            "cited_evidence": hits,
            "graph_context": graph_context,
            "episodic_context": episodic_hits,
            "semantic_context": semantic_hits,
            "remediation_suggestions": remediation,
            "memory_promotion_id": promo_id,
            "write_gate_status": "pending_human_approval",
            "latency_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        }

    def promote_memory(self, tenant_id: str, promotion_id: str, approved_by: str, approve: bool = True) -> dict[str, Any]:
        promo = self.promotions.get(promotion_id)
        if promo is None or promo.tenant_id != tenant_id:
            return {"status": "not_found"}
        if not approve:
            promo.status = "rejected"
            return {"status": "rejected", "promotion_id": promotion_id}
        promo.status = "approved"
        entry = SemanticEntry(
            id=str(uuid.uuid4()),
            tenant_id=tenant_id,
            topic=f"investigation:{promo.investigation_id}",
            verified_knowledge=promo.proposed_knowledge,
            approved_by=approved_by,
        )
        self.semantic_store.append(entry)
        return {"status": "promoted", "semantic_memory_id": entry.id}


rag_engine = HybridRAGEngine()
