import os
import json
import numpy as np
from openai import OpenAI


class KnowledgeBase:
    def __init__(self, kb_path: str = "data/knowledge", embedding_config: dict = None, rerank_config: dict = None):
        self.kb_path = kb_path
        self.documents = []
        self.embeddings = []
        emb_cfg = embedding_config or {}
        self.embedding_model = emb_cfg.get("model", "")
        emb_api_key = emb_cfg.get("api_key", "")
        emb_api_base = emb_cfg.get("api_base", "")
        self.emb_client = OpenAI(api_key=emb_api_key, base_url=emb_api_base) if emb_api_key and emb_api_base else None
        self.rerank_config = rerank_config or {}
        rerank_api_key = self.rerank_config.get("api_key", "")
        rerank_api_base = self.rerank_config.get("api_base", "")
        self.rerank_model = self.rerank_config.get("model", "")
        self.rerank_client = OpenAI(api_key=rerank_api_key, base_url=rerank_api_base) if rerank_api_key and rerank_api_base else None
        os.makedirs(kb_path, exist_ok=True)
        self._load()

    def _load(self):
        self.documents = []
        self.embeddings = []
        for fname in sorted(os.listdir(self.kb_path)):
            if fname.endswith(".json"):
                with open(os.path.join(self.kb_path, fname), "r", encoding="utf-8") as f:
                    doc = json.load(f)
                    doc["file"] = fname
                    self.documents.append(doc)
                    emb = doc.get("embedding", None)
                    self.embeddings.append(emb if emb else None)

    def _get_embedding(self, text: str) -> list:
        if not self.emb_client or not self.embedding_model:
            return None
        try:
            resp = self.emb_client.embeddings.create(model=self.embedding_model, input=text[:8000])
            return resp.data[0].embedding
        except:
            return None

    def _rerank(self, query: str, documents: list, top_k: int = 3) -> list:
        if self.rerank_client and self.rerank_model:
            try:
                resp = self.rerank_client.rerank.create(model=self.rerank_model, query=query, documents=documents, top_n=top_k)
                return [documents[r.index] for r in resp.results]
            except:
                pass
        local_url = self.rerank_config.get("local_url", "")
        if local_url:
            try:
                import requests
                resp = requests.post(local_url, json={"query": query, "documents": documents}, timeout=10)
                data = resp.json()
                results = data.get("results", [])
                sorted_results = sorted(results, key=lambda x: x["score"], reverse=True)
                return [documents[r["index"]] for r in sorted_results[:top_k]]
            except:
                pass
        return documents[:top_k]

    def add(self, title: str, content: str, tags: list = None):
        text = title + " " + content
        embedding = self._get_embedding(text)
        doc = {"title": title, "content": content, "tags": tags or [], "embedding": embedding}
        self.documents.append(doc)
        self.embeddings.append(embedding)
        fname = title.replace("/", "_").replace("\\", "_") + ".json"
        with open(os.path.join(self.kb_path, fname), "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=2)

    def remove(self, fname: str):
        path = os.path.join(self.kb_path, fname)
        if os.path.exists(path):
            os.remove(path)
        self._load()

    def search(self, query: str, top_k: int = 3) -> list:
        candidates = []
        query_emb = self._get_embedding(query)
        if query_emb and any(e is not None for e in self.embeddings):
            scores = []
            for emb in self.embeddings:
                if emb is None:
                    scores.append(0)
                else:
                    a = np.array(query_emb)
                    b = np.array(emb)
                    sim = np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-8)
                    scores.append(sim)
            top_indices = np.argsort(scores)[-top_k * 3:][::-1]
            for i in top_indices:
                if scores[i] > 0.3:
                    candidates.append(self.documents[i]["content"][:500])
        if not candidates:
            keywords = query.lower().split()
            scored = []
            for doc in self.documents:
                text = (doc["title"] + " " + doc["content"] + " " + " ".join(doc.get("tags", []))).lower()
                score = sum(1 for kw in keywords if kw in text)
                if score > 0:
                    scored.append((score, doc["content"][:500]))
            scored.sort(key=lambda x: x[0], reverse=True)
            candidates = [r[1] for r in scored[:top_k * 3]]
        if candidates and (self.rerank_client or self.rerank_config.get("local_url")):
            return self._rerank(query, candidates, top_k)
        return candidates[:top_k]