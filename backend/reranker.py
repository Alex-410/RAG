"""
Local cross-encoder reranker using sentence-transformers.
Replaces the now-unavailable Ollama /api/rerank endpoint.
"""
import os
import logging

logger = logging.getLogger(__name__)

_MODEL = None


def get_model():
    global _MODEL
    if _MODEL is not None:
        return _MODEL

    model_name = os.getenv('RERANK_MODEL', 'BAAI/bge-reranker-v2-m3')
    if not model_name:
        return None

    try:
        from sentence_transformers import CrossEncoder
        device = 'cuda' if os.getenv('USE_CUDA', '').lower() == 'true' else 'cpu'
        _MODEL = CrossEncoder(
            model_name,
            device=device,
        )
        logger.info(f'Rerank model loaded: {model_name}')
    except Exception as e:
        logger.warning(f'Failed to load rerank model {model_name}: {e}')
        _MODEL = None

    return _MODEL


def rerank(query, documents, top_k=3):
    """
    Rerank documents using a cross-encoder model.
    Returns list of (index, score) tuples sorted by relevance descending.
    Score range: depends on model (typically 0-1 for BGE, logits for others).
    """
    model = get_model()
    if model is None:
        return [(i, 0) for i in range(min(top_k, len(documents)))]

    if not documents:
        return []

    try:
        pairs = [[query, doc] for doc in documents]
        scores = model.predict(pairs)
        scored = list(enumerate(scores))
        scored.sort(key=lambda x: x[1], reverse=True)
        return [(idx, float(score)) for idx, score in scored[:top_k]]
    except Exception as e:
        logger.warning(f'Rerank inference failed: {e}')
        return [(i, 0) for i in range(min(top_k, len(documents)))]
