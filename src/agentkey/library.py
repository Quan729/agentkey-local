"""An encrypted profile catalog with compare-and-swap writes and separately sealed tokens."""
import base64
from contextlib import closing
from copy import deepcopy
from dataclasses import asdict
import json
import re
import sqlite3
from uuid import uuid4

from . import Problem, projects, windows
from .settings import Target


CATALOG = b"AgentKey Local/catalog/v1"


def _purpose(code, target):
    return json.dumps(["credential", code, *target.binding()]).encode()


def group(project, service):
    return project["profiles"].get(service, {"default": None, "items": {}})


class Library:
    def __init__(self):
        self.path = windows.database_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=2)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS catalog (slot INTEGER PRIMARY KEY, payload BLOB NOT NULL)")
            row = db.execute("SELECT payload FROM catalog WHERE slot=1").fetchone()
        self._original = row[0] if row else None
        self.projects = {} if not row else json.loads(windows.protect(row[0], CATALOG, unlock=True))

    def _commit(self, updated):
        raw = json.dumps(updated, ensure_ascii=False, separators=(",", ":")).encode()
        new = windows.protect(raw, CATALOG)
        with closing(sqlite3.connect(self.path, timeout=2)) as db, db:
            if self._original is None:
                cursor = db.execute("INSERT OR IGNORE INTO catalog VALUES (1, ?)", (new,))
            else:
                cursor = db.execute("UPDATE catalog SET payload=? WHERE slot=1 AND payload=?",
                                    (new, self._original))
            if cursor.rowcount != 1:
                raise Problem("Another window changed the library. Reload before continuing.")
        self.projects, self._original = updated, new

    def approve(self, directory):
        new = projects.registration(directory)
        if any(entry["root"].casefold() == new["root"].casefold() for entry in self.projects.values()):
            raise Problem("This folder is already registered.")
        code = uuid4().hex
        self._commit({**self.projects, code: new})
        return code

    def forget(self, code):
        updated = self.projects.copy()
        del updated[code]
        self._commit(updated)

    def save(self, code, target, alias, secret, *, editing=None, primary=False):
        target.verify()
        updated = deepcopy(self.projects)
        section = updated[code]["profiles"].setdefault(target.service, {"default": None, "items": {}})
        items = section["items"]
        alias = alias.strip()
        if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}", alias)
                or alias.lower().startswith(("sk-", "aiza"))):
            raise Problem("Use a short alias with letters, numbers, underscores or hyphens.")
        if any(k.casefold() == alias.casefold() for k in items if k != editing):
            raise Problem("That alias is already taken for this service.")
        was_primary = editing is not None and editing == section["default"]
        old = items.pop(editing) if editing is not None else None
        secret = secret.strip()
        if secret:
            if (not re.fullmatch(r"[\x21-\x7e]{1,4096}", secret)
                    or any(secret.casefold() in field.casefold()
                           for field in (target.base, target.model, alias, target.ca))):
                raise Problem("Put the key in the masked field only. Do not include whitespace.")
            token = windows.protect(secret.encode(), _purpose(code, target))
            encoded = base64.b64encode(token).decode()
        elif old and Target(**old["target"]).binding() == target.binding():
            encoded = old["protected"]
        else:
            raise Problem("Enter a key for this destination, protocol and CA.")
        items[alias] = {"target": asdict(target), "protected": encoded}
        if primary or was_primary or (not old and len(items) == 1):
            section["default"] = alias
        self._commit(updated)

    def delete(self, code, service, alias):
        updated = deepcopy(self.projects)
        section = updated[code]["profiles"][service]
        del section["items"][alias]
        if section["default"] == alias:
            section["default"] = None
        self._commit(updated)

    def select(self, code, service, alias=None):
        section = group(self.projects[code], service)
        name = section["default"] if alias is None else alias
        if name not in section["items"]:
            raise Problem("No matching alias or default for this project and service.")
        record = section["items"][name]
        return name, Target(**record["target"])

    def unlock(self, code, service, alias):
        if Library()._original != self._original:
            raise Problem("Selection is stale. Reopen the library and check the destination.")
        name, target = self.select(code, service, alias)
        if target.service != service:
            raise Problem("Service mismatch.")
        target.verify()
        blob = self.projects[code]["profiles"][service]["items"][name]["protected"]
        key = windows.protect(base64.b64decode(blob, validate=True), _purpose(code, target), unlock=True)
        return target, key.decode("ascii")
