"""Хранилище черновика матчей: локальная папка или приватный GitHub-репо.

Выбор бэкенда:
- GitHub, если заданы GH_TOKEN и DATA_REPO (секреты Streamlit или env);
- иначе локальная папка data/ рядом с приложением.

GitHub-бэкенд использует contents API: draft.json и фото — обычные файлы
репо, каждое сохранение = один коммит (история правок сохраняется).
"""
import base64
import json
import os
import time

import requests

DRAFT_PATH = "draft.json"
PHOTO_DIR = "photos"


class LocalStorage:
    def __init__(self, root):
        self.root = root
        os.makedirs(os.path.join(root, PHOTO_DIR), exist_ok=True)

    def load_draft(self):
        path = os.path.join(self.root, DRAFT_PATH)
        if not os.path.exists(path):
            return {"matches": []}
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    def save_draft(self, draft):
        os.makedirs(self.root, exist_ok=True)
        path = os.path.join(self.root, DRAFT_PATH)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(draft, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path)

    def put_photo(self, path, data):
        full = os.path.join(self.root, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "wb") as f:
            f.write(data)

    def delete_photo(self, path):
        full = os.path.join(self.root, path)
        if os.path.exists(full):
            os.remove(full)

    def get_photo(self, path):
        with open(os.path.join(self.root, path), "rb") as f:
            return f.read()


class GitHubStorage:
    def __init__(self, token, repo):
        self.api = f"https://api.github.com/repos/{repo}/contents"
        self.session = requests.Session()
        self.session.headers.update({
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
        })

    def _get(self, path):
        """(sha, bytes) или (None, None), если файла нет."""
        r = self.session.get(f"{self.api}/{path}", timeout=30)
        if r.status_code == 404:
            return None, None
        r.raise_for_status()
        info = r.json()
        if info.get("content") is None:  # каталог, а не файл
            return info.get("sha"), b""
        return info["sha"], base64.b64decode(info["content"])

    def _put(self, path, data, message):
        body = {"message": message,
                "content": base64.b64encode(data).decode()}
        sha, _ = self._get(path)
        if sha:
            body["sha"] = sha
        for _ in range(3):
            r = self.session.put(f"{self.api}/{path}", json=body, timeout=60)
            if r.status_code in (200, 201):
                return
            if r.status_code == 409:  # sha устарел (параллельная правка)
                sha, _ = self._get(path)
                if sha:
                    body["sha"] = sha
                elif "sha" in body:
                    del body["sha"]
                time.sleep(1)
                continue
            r.raise_for_status()
        raise RuntimeError(f"GitHub: не удалось записать {path} после 3 попыток")

    def load_draft(self):
        _, data = self._get(DRAFT_PATH)
        if not data:
            return {"matches": []}
        return json.loads(data)

    def save_draft(self, draft):
        data = json.dumps(draft, ensure_ascii=False, indent=1).encode()
        self._put(DRAFT_PATH, data, "Черновик матчей")

    def put_photo(self, path, data):
        self._put(path, data, f"Фото: {os.path.basename(path)}")

    def delete_photo(self, path):
        sha, _ = self._get(path)
        if sha is None:
            return
        r = self.session.delete(f"{self.api}/{path}", json={
            "message": f"Удалено фото {os.path.basename(path)}", "sha": sha,
        }, timeout=30)
        if r.status_code not in (200, 404):
            r.raise_for_status()

    def get_photo(self, path):
        r = self.session.get(f"{self.api}/{path}",
                             headers={"Accept": "application/vnd.github.raw"},
                             timeout=30)
        r.raise_for_status()
        return r.content


def make_storage():
    """GitHub, если есть GH_TOKEN и DATA_REPO, иначе локальная папка data/."""
    try:
        import streamlit as st
        token = st.secrets.get("GH_TOKEN")
        repo = st.secrets.get("DATA_REPO")
    except Exception:
        token = repo = None
    token = token or os.environ.get("GH_TOKEN")
    repo = repo or os.environ.get("DATA_REPO")
    if token and repo:
        return GitHubStorage(token, repo)
    here = os.path.dirname(os.path.abspath(__file__))
    return LocalStorage(os.path.join(here, "data"))
