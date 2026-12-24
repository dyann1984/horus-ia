"""Accounts and stored conversations on Supabase, used only when SUPABASE_URL and SUPABASE_ANON_KEY are set.

The browser never talks to Supabase: this module does, with the publishable key and the visitor's own access token, so
row level security (deploy/supabase.sql) decides what each person can read. There is no service key in this project.
Tokens live in HttpOnly cookies, out of reach of page scripts, and are never logged or returned.
"""
from __future__ import annotations

import base64
import json
import os
import re
import time
import uuid
from urllib.parse import quote

import httpx

from amonra import config

ACCESS, REFRESH = "horus_at", "horus_rt"
EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,180}\.[^@\s]{2,24}$")
MAX_BODY = 600_000


class AccountError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def settings() -> tuple[str, str] | None:
    url, key = os.environ.get("SUPABASE_URL", "").strip().rstrip("/"), os.environ.get("SUPABASE_ANON_KEY", "").strip()
    if not key or not re.match(r"^https://[a-z0-9.-]+$", url):
        return None
    if key.startswith("sb_secret_") or _claims(key).get("role") == "service_role":
        return None  # that key bypasses row level security: refuse to run with it
    return url, key


def configured() -> bool:
    return settings() is not None


def _claims(token: str) -> dict:
    """The unverified body of a JWT: used only to read an expiry or a role, never to decide who somebody is."""
    try:
        body = token.split(".")[1]
        out = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        return out if isinstance(out, dict) else {}
    except (IndexError, ValueError):
        return {}


def client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=12, follow_redirects=False)


async def _call(method: str, path: str, token: str | None = None, body=None, headers=None):
    conf = settings()
    if conf is None:
        raise AccountError("Las cuentas no están activas en este servidor.", 503)
    url, key = conf
    head = {"apikey": key, **(headers or {})}
    if token or key.count(".") == 2:  # the newer sb_publishable_ keys are not tokens and only go in apikey
        head["Authorization"] = f"Bearer {token or key}"
    try:
        async with client() as c:
            r = await c.request(method, url + path, json=body, headers=head)
    except httpx.HTTPError as exc:
        raise AccountError("El servicio de cuentas no responde. Inténtalo de nuevo.", 503) from exc
    try:
        data = r.json() if r.content else None
    except ValueError:
        data = None
    return r.status_code, data


def _session(data) -> dict:
    return {"access": data["access_token"], "refresh": data["refresh_token"], "email": (data.get("user") or {}).get("email", "")}


def home(origin: str | None) -> str:
    """Where the confirmation link must bring the person back: the very site they signed up on. Without it Supabase uses the one
    address of its settings, which sent people of this version to an older one. Supabase only honours addresses its owner allowed."""
    ok = re.match(r"^(https://[a-z0-9.-]+|http://(?:localhost|127\.0\.0\.1)(?::\d+)?)$", origin or "")
    return f"{origin}/consulta" if ok else ""


async def enter(kind: str, email: str, password: str, origin: str | None = None) -> dict:
    """kind: login or signup. Returns the session, or {"confirm": True} when the address must be confirmed first."""
    if not EMAIL.match(email):
        raise AccountError("Escribe un correo válido.", 422)
    if len(password) < 10:
        raise AccountError("La contraseña necesita 10 caracteres o más.", 422)
    path = "/auth/v1/signup" if kind == "signup" else "/auth/v1/token?grant_type=password"
    if kind == "signup" and home(origin):
        path += "?redirect_to=" + quote(home(origin), safe="")
    status, data = await _call("POST", path, body={"email": email, "password": password})
    if status == 429:
        raise AccountError("Demasiados intentos. Espera unos minutos.", 429)
    if status >= 500:
        raise AccountError("El servicio de cuentas no responde. Inténtalo de nuevo.", 503)
    if status >= 400:
        code = str((data or {}).get("error_code") or "")
        if code == "email_not_confirmed":
            raise AccountError("Confirma primero tu correo con el enlace que te enviamos.", 403)
        raise AccountError("No se pudo crear la cuenta con esos datos." if kind == "signup" else
                           "El correo o la contraseña no coinciden.", 401)
    return _session(data) if data and data.get("access_token") else {"confirm": True}


async def refresh(token: str) -> dict | None:
    status, data = await _call("POST", "/auth/v1/token?grant_type=refresh_token", body={"refresh_token": token})
    if status >= 500:
        raise AccountError("El servicio de cuentas no responde. Inténtalo de nuevo.", 503)
    return _session(data) if status < 400 and data and data.get("access_token") else None


async def user(token: str) -> dict | None:
    """Supabase validates the token; its answer is the only source of identity here."""
    status, data = await _call("GET", "/auth/v1/user", token)
    return {"id": data["id"], "email": data.get("email", "")} if status == 200 and data and data.get("id") else None


async def logout(token: str) -> None:
    try:
        await _call("POST", "/auth/v1/logout?scope=local", token)
    except AccountError:
        pass  # the cookies are cleared in any case


def expired(token: str) -> bool:
    return float(_claims(token).get("exp") or 0) < time.time() + 30


# ---------------------------------------------------------------- conversations (row level security does the filtering)
def _id(cid: str) -> str:
    try:
        return str(uuid.UUID(cid))
    except ValueError as exc:
        raise AccountError("Ese identificador no es válido.", 422) from exc


def _ok(status: int, data):
    if status == 401:
        raise AccountError("Tu sesión caducó. Entra de nuevo.", 401)
    if status >= 400:
        raise AccountError("No se pudo guardar o leer la conversación.", 502 if status >= 500 else 400)
    return data


async def listing(token: str) -> list:
    return _ok(*await _call("GET", "/rest/v1/conversations?select=id,title,space,updated&order=updated.desc&limit=100", token)) or []


async def load(token: str, cid: str) -> dict | None:
    rows = _ok(*await _call("GET", f"/rest/v1/conversations?id=eq.{_id(cid)}&select=id,title,space,updated,body", token))
    return rows[0] if rows else None


async def save(token: str, cid: str, title: str, space: str, updated: int, body) -> None:
    if len(json.dumps(body, ensure_ascii=False)) > MAX_BODY:
        raise AccountError("La conversación es demasiado grande para guardarla.", 413)
    row = {"id": _id(cid), "title": title[:160], "space": space[:30], "updated": updated, "body": body}
    _ok(*await _call("POST", "/rest/v1/conversations?on_conflict=id", token, row,
                     {"Prefer": "resolution=merge-duplicates,return=minimal"}))


async def remove(token: str, cid: str) -> None:
    _ok(*await _call("DELETE", f"/rest/v1/conversations?id=eq.{_id(cid)}", token))


async def take_message(token: str) -> bool:
    """Counts one model message of this person today. False when the daily allowance is used up."""
    status, data = await _call("POST", "/rest/v1/rpc/take_message", token, {"allowed": config.MEMBER_CHAT_PER_DAY})
    return _ok(status, data) is True


# ---------------------------------------------------------------- projects (deploy/supabase-v9.sql). Never a result: only what is needed to calculate it
def _project_ok(status: int, data):
    if status == 404 and str((data or {}).get("code", "")).startswith("PGRST2"):  # the table or the function is not there yet
        raise AccountError("Los proyectos en la cuenta todavía no están activos en este servidor.", 503)
    if status == 401:
        raise AccountError("Tu sesión caducó. Entra de nuevo.", 401)
    if status >= 400 and "project limit" in str((data or {}).get("message", "")):
        raise AccountError("Tu cuenta ya tiene 60 proyectos. Borra alguno para guardar otro.", 409)
    if status >= 400:
        raise AccountError("No se pudo guardar o leer el proyecto.", 502 if status >= 500 else 400)
    return data


async def projects(token: str) -> list:
    return _project_ok(*await _call("GET", "/rest/v1/projects?select=id,name,version,rev,updated&order=updated.desc&limit=100", token)) or []


async def project(token: str, pid: str) -> dict | None:
    rows = _project_ok(*await _call("GET", f"/rest/v1/projects?id=eq.{_id(pid)}&select=id,name,version,rev,updated,body,versions:project_versions(n,at,note,body)&versions.order=n.asc", token))
    return rows[0] if rows else None


async def project_known(token: str, pid: str) -> set[int]:
    """The versions already kept, so that only the new ones are calculated and sent."""
    rows = _project_ok(*await _call("GET", f"/rest/v1/project_versions?project_id=eq.{_id(pid)}&select=n", token)) or []
    return {r["n"] for r in rows}


async def project_save(token: str, pid: str, base: int, name: str, version: int, updated: int, body: dict, versions: list) -> int:
    """The new revision, or 0 when another change was saved first."""
    row = {"p_id": _id(pid), "p_base": base, "p_name": name[:120], "p_version": version, "p_updated": updated, "p_body": body, "p_versions": versions}
    return int(_project_ok(*await _call("POST", "/rest/v1/rpc/save_project", token, row)) or 0)


async def project_remove(token: str, pid: str) -> None:
    _project_ok(*await _call("DELETE", f"/rest/v1/projects?id=eq.{_id(pid)}", token))
