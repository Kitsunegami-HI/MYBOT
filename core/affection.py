import os
import json

class AffectionManager:
    def __init__(self, filepath: str = "data/affection.json"):
        self.filepath = filepath
        self.data = {}
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        self.load()

    def load(self):
        if os.path.exists(self.filepath):
            try:
                with open(self.filepath, "r", encoding="utf-8") as f:
                    self.data = json.load(f)
            except:
                self.data = {}
        else:
            self.data = {}

    def save(self):
        with open(self.filepath, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)

    def get(self, user_id: str) -> float:
        return self.data.get(user_id, 0.0)

    def update(self, user_id: str, delta: float) -> float:
        current = self.get(user_id)
        new_val = round(current + delta, 1)
        self.data[user_id] = new_val
        self.save()
        return new_val