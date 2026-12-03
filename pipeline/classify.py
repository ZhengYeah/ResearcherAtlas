"""Transparent keyword baseline and optional real scientific embeddings.

Embeddings are retrieval features, not a calibrated domain classifier. Review
labels before publishing an atlas assembled from an automatic search.
"""
from __future__ import annotations
import re

TOPIC_KEYWORDS = {
    'mpc': ['secure multiparty computation', 'secure multi-party computation', 'multiparty computation', 'multi-party computation', 'secret sharing', 'oblivious transfer', 'garbled circuit'],
    'fhe': ['homomorphic encryption', 'fully homomorphic', 'somewhat homomorphic', 'leveled homomorphic'],
    'psi': ['private set intersection', 'private set union', 'private set operation', 'private set operations', 'circuit-psi'],
    'dp': ['differential privacy', 'differentially private'],
    'zkp': ['zero knowledge', 'zero-knowledge', 'zk-snark', 'zk-stark', 'non-interactive zero'],
    'ppml': ['privacy-preserving machine learning', 'privacy preserving machine learning', 'private inference', 'secure inference', 'privacy-preserving federated', 'differentially private learning'],
    'tee': ['trusted execution environment', 'intel sgx', 'confidential computing', 'secure enclave'],
    'pir': ['private information retrieval', 'oblivious ram', 'oblivious random access', 'searchable encryption', 'encrypted database'],
}


def keyword_topics(title: str, abstract: str = '') -> list[str]:
    text = re.sub(r'\s+', ' ', f'{title} {abstract}'.casefold())
    return [topic for topic, phrases in TOPIC_KEYWORDS.items() if any(phrase in text for phrase in phrases)]


class ScientificEmbedder:
    """Lazy optional models. Downloads happen only when explicitly selected."""
    def __init__(self, model: str = 'bge-m3'):
        self.model_name = model
        if model == 'bge-m3':
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError as exc:
                raise RuntimeError('Install pipeline/requirements-embeddings.txt first') from exc
            self.model = SentenceTransformer('BAAI/bge-m3')
            self.dimension = 1024
        elif model == 'specter2':
            try:
                from adapters import AutoAdapterModel
                from transformers import AutoTokenizer
            except ImportError as exc:
                raise RuntimeError('Install pipeline/requirements-embeddings.txt first') from exc
            self.tokenizer = AutoTokenizer.from_pretrained('allenai/specter2_base')
            self.model = AutoAdapterModel.from_pretrained('allenai/specter2_base')
            self.model.load_adapter('allenai/specter2', source='hf', load_as='specter2', set_active=True)
            self.model.eval()
            self.dimension = 768
        else:
            raise ValueError('model must be bge-m3 or specter2')

    def encode(self, papers: list[dict]) -> list[list[float]]:
        if self.model_name == 'bge-m3':
            texts = [p['title'] + '\n' + (p.get('abstract') or '') for p in papers]
            return self.model.encode(texts, batch_size=16, normalize_embeddings=True, show_progress_bar=True).tolist()
        import torch
        result = []
        for start in range(0, len(papers), 16):
            texts = [p['title'] + self.tokenizer.sep_token + (p.get('abstract') or '') for p in papers[start:start + 16]]
            inputs = self.tokenizer(texts, padding=True, truncation=True, return_tensors='pt', return_token_type_ids=False, max_length=512)
            with torch.no_grad():
                embedding = self.model(**inputs).last_hidden_state[:, 0, :]
                embedding = torch.nn.functional.normalize(embedding, p=2, dim=1)
            result.extend(embedding.tolist())
        return result
