"""Multilingual Hybrid Semantic Reranker (Cohere v3.5 + Local ONNX FlashRank) & Confidence Gate.

Implements Spec 03 (§5.B Khối 5) & Deep Track 2 (§2.4) Semantic Reranking with optional
Cohere `rerank-v3.5` primary scoring, upgraded local `ms-marco-MiniLM-L-12-v2` FlashRank
cross-encoder, active abstention gate, and graceful fail-safe fallback to token-overlap scoring.
"""

from __future__ import annotations

import re
import time
from typing import Any

import httpx
import structlog
from api.core.config import settings

logger = structlog.get_logger(__name__)

DEFAULT_FLASHRANK_MODEL = "ms-marco-MiniLM-L-12-v2"
COHERE_RERANK_URL = "https://api.cohere.com/v2/rerank"


class SemanticRerankerService:
    """Hybrid Semantic Reranker (Cohere rerank-v3.5 -> FlashRank ONNX -> Token Overlap)."""

    _shared_rankers: dict[tuple[str, str], Any] = {}
    _failed_rankers: set[tuple[str, str]] = set()

    def __init__(
        self,
        model_name: str = DEFAULT_FLASHRANK_MODEL,
        cache_dir: str = "/tmp",
        confidence_threshold: float = 0.65,
        abstain_threshold: float = 0.35,
    ) -> None:
        self.model_name = model_name
        self.cache_dir = cache_dir
        self.confidence_threshold = confidence_threshold
        self.abstain_threshold = abstain_threshold

    def _rerank_with_cohere(
        self,
        query: str,
        candidates: list[dict[str, Any]],
    ) -> list[dict[str, Any]] | None:
        """Attempt Cohere rerank-v3.5 when configured outside test env; fail safe to None."""
        if getattr(settings, "ENVIRONMENT", "development") == "test":
            return None

        raw_key_cfg = getattr(settings, "COHERE_API_KEY", None)
        if raw_key_cfg is None:
            return None
        api_key = (
            raw_key_cfg.get_secret_value().strip()
            if hasattr(raw_key_cfg, "get_secret_value")
            else str(raw_key_cfg).strip()
        )
        if not api_key:
            return None

        documents = [
            str(c.get("content") or c.get("text_content") or c.get("text") or "")
            for c in candidates
        ]
        cohere_model = getattr(settings, "COHERE_RERANK_MODEL", None) or "rerank-v3.5"

        try:
            payload: Any = None
            with httpx.Client(timeout=20.0) as client:
                for attempt in range(3):
                    resp = client.post(
                        COHERE_RERANK_URL,
                        headers={
                            "Authorization": f"Bearer {api_key}",
                            "Content-Type": "application/json",
                            "Accept": "application/json",
                        },
                        json={
                            "model": cohere_model,
                            "query": query,
                            "documents": documents,
                            "top_n": len(candidates),
                        },
                    )
                    if resp.status_code == 429 and attempt < 2:
                        time.sleep(0.8 * (attempt + 1))
                        continue
                    resp.raise_for_status()
                    payload = resp.json()
                    break

            results = payload.get("results") if isinstance(payload, dict) else None
            if not isinstance(results, list) or not results:
                return None

            scored: list[dict[str, Any]] = []
            for item in results:
                idx = item.get("index")
                if idx is None or not (0 <= int(idx) < len(candidates)):
                    continue
                cand_copy = dict(candidates[int(idx)])
                score_val = float(item.get("relevance_score", 0.0))
                cand_copy["rerank_score"] = score_val
                cand_copy["score"] = score_val
                cand_copy["rerank_provider"] = "cohere"
                scored.append(cand_copy)

            if not scored:
                return None

            scored.sort(key=lambda x: x.get("rerank_score", 0.0), reverse=True)
            return scored
        except Exception as ex:
            logger.warning(
                "cohere_rerank_failed_falling_back",
                model=cohere_model,
                error=str(ex),
            )
            return None

    @classmethod
    def _get_ranker(cls, model_name: str, cache_dir: str) -> Any:
        cache_key = (model_name, str(cache_dir))
        if cache_key in cls._shared_rankers:
            return cls._shared_rankers[cache_key]
        if cache_key in cls._failed_rankers:
            return None
        try:
            from flashrank import Ranker

            ranker = Ranker(model_name=model_name, cache_dir=cache_dir)
            cls._shared_rankers[cache_key] = ranker
            return ranker
        except Exception as ex:
            logger.warning(
                "flashrank_ranker_init_failed",
                model=model_name,
                cache_dir=cache_dir,
                error=str(ex),
            )
            cls._failed_rankers.add(cache_key)
            return None

    def _token_overlap_scoring(
        self,
        query: str,
        candidates: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Fallback token-overlap scoring when ONNX cross-encoder is unavailable."""
        stopwords = {
            "the",
            "a",
            "an",
            "in",
            "on",
            "of",
            "for",
            "to",
            "and",
            "or",
            "is",
            "are",
            "was",
            "were",
            "what",
            "how",
            "why",
            "when",
            "where",
            "which",
            "who",
            "whom",
            "của",
            "và",
            "là",
            "trong",
            "có",
            "cho",
            "với",
            "các",
            "những",
            "này",
            "thế",
            "nào",
            "gì",
            "ở",
            "tại",
            "theo",
            "được",
            "bài",
            "báo",
            "tôi",
            "muốn",
            "bạn",
        }
        raw_tokens = re.findall(r"[a-zA-Z0-9_\-]+", query.lower())
        q_terms = [t for t in raw_tokens if len(t) >= 2 and t not in stopwords]
        q_set = set(q_terms)

        scored: list[dict[str, Any]] = []
        for cand in candidates:
            cand_copy = dict(cand)
            content = str(
                cand.get("content") or cand.get("text_content") or cand.get("text") or ""
            ).lower()
            if not content or not q_set:
                score = 0.0
            else:
                c_tokens = set(re.findall(r"[a-zA-Z0-9_\-]+", content))
                overlap = len(q_set & c_tokens)
                score = min(1.0, overlap / len(q_set))
            s_val = round(float(score), 4)
            cand_copy["rerank_score"] = s_val
            cand_copy["score"] = s_val
            scored.append(cand_copy)

        scored.sort(key=lambda x: x.get("rerank_score", 0.0), reverse=True)
        return scored

    def rerank(
        self,
        query: str,
        candidates: list[dict[str, Any]],
        top_k: int = 5,
        score_threshold: float | None = None,
        filter_by_confidence: bool = False,
    ) -> tuple[list[dict[str, Any]], bool]:
        """Rerank candidate chunks against the query using FlashRank ONNX cross-encoder.

        Args:
            query: The search query string.
            candidates: List of candidate chunk dictionaries.
            top_k: Maximum number of top chunks to return.
            score_threshold: Explicit minimum rerank score threshold.
            filter_by_confidence: Whether to filter candidates below confidence threshold.
                If True and score_threshold is None, uses self.confidence_threshold.

        Returns:
            tuple[list[dict[str, Any]], bool]:
                - List of ranked candidates up to top_k, each with 'rerank_score' attached.
                - abstain: True if max rerank score < abstain_threshold (0.35) or empty candidates.
        """
        if not query or not query.strip() or not candidates:
            return [], True

        scored_candidates: list[dict[str, Any]] = self._rerank_with_cohere(query, candidates) or []

        if not scored_candidates:
            ranker = self._get_ranker(self.model_name, self.cache_dir)
            if ranker is not None:
                try:
                    from flashrank import RerankRequest

                    passages = [
                        {
                            "id": str(c.get("id") or c.get("chunk_id") or idx),
                            "text": str(
                                c.get("content") or c.get("text_content") or c.get("text") or ""
                            ),
                            "_orig_idx": idx,
                        }
                        for idx, c in enumerate(candidates)
                    ]
                    req = RerankRequest(query=query, passages=passages)
                    results = ranker.rerank(req)
                    for res in results:
                        orig_idx = res.get("_orig_idx")
                        cand = candidates[orig_idx] if orig_idx is not None else None
                        if cand is not None:
                            cand_copy = dict(cand)
                            s = float(res.get("score", 0.0))
                            cand_copy["rerank_score"] = s
                            cand_copy["score"] = s
                            cand_copy["rerank_provider"] = "flashrank"
                            scored_candidates.append(cand_copy)
                except Exception as ex:
                    logger.warning("flashrank_rerank_runtime_failed", error=str(ex))
                    scored_candidates = []

        if not scored_candidates:
            scored_candidates = self._token_overlap_scoring(query, candidates)

        max_score = max((c.get("rerank_score", 0.0) for c in scored_candidates), default=0.0)
        abstain = bool(max_score < self.abstain_threshold)

        should_filter = filter_by_confidence or (score_threshold is not None)
        if should_filter:
            cutoff = score_threshold if score_threshold is not None else self.confidence_threshold
            filtered = [c for c in scored_candidates if c.get("rerank_score", 0.0) >= cutoff]
            return filtered[:top_k], abstain

        return scored_candidates[:top_k], abstain
