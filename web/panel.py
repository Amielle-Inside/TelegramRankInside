"""Painel web administrativo - interface visual completa, localhost apenas."""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
from pathlib import Path
from html import escape

from bot.core.app import RankingApp

# --------------------------------------------------------------------------- #
# Cache de HTML para paginas estaticas (acelera navecao entre abas)
# --------------------------------------------------------------------------- #
_STATIC_CACHE: dict[str, tuple[float, str]] = {}
_STATIC_TTL = 300  # segundos (5 min)

_PAGINAS_ESTATICAS = {
    "/painel/regras",
    "/painel/comandos",
    "/painel/modulos",
    "/painel/config",
}


def _cache_key(path: str, chat_id: int | None) -> str:
    return f"{path}|{chat_id or '-'}"  # chat_id faz parte da chave (seletor de grupos)


def _cache_get(key: str) -> str | None:
    entry = _STATIC_CACHE.get(key)
    if not entry:
        return None
    expires_at, html = entry
    if time.time() > expires_at:
        _STATIC_CACHE.pop(key, None)
        return None
    return html


def _cache_set(key: str, html: str) -> None:
    _STATIC_CACHE[key] = (time.time() + _STATIC_TTL, html)


def _cache_clear() -> None:
    _STATIC_CACHE.clear()




# --------------------------------------------------------------------------- #
# Utilitarios de HTML
# --------------------------------------------------------------------------- #
def _page(title: str, body: str, active: str = "", chat_id: int | None = None, chats: list | None = None) -> str:
    chats = chats or []
    selected = chat_id
    opts = ""
    if chats:
        for c in chats:
            nome = c.get("title") or c.get("username") or f"Chat {c['id']}"
            members = c.get("member_count", "?")
            sel = " selected" if c["id"] == selected else ""
            opts += f"<option value=\"{c['id']}\"{sel}>{escape(nome)} ({members} membros)</option>"
    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{escape(title)} - TelegramRankInside</title>
<style>
  :root{{--bg:#0f172a;--card:#1e293b;--accent:#38bdf8;--text:#e2e8f0;--muted:#94a3b8;--danger:#f87171;--ok:#4ade80;}}
  *{{box-sizing:border-box}}
  body{{font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--text);margin:0}}
  .topbar{{background:var(--card);padding:0.75rem 1.5rem;display:flex;align-items:center;gap:1rem;border-bottom:1px solid #334155}}
  .topbar h1{{font-size:1rem;margin:0;color:var(--accent)}}
  .topbar a{{color:var(--accent);text-decoration:none;margin-left:auto;padding:0.4rem 0.8rem;border:1px solid var(--accent);border-radius:6px;font-size:0.85rem}}
  .topbar a:hover{{background:var(--accent);color:#0f172a}}
  .nav{{display:flex;gap:0.25rem;padding:0.5rem 1.5rem;overflow-x:auto;border-bottom:1px solid #334155}}
  .nav a{{padding:0.5rem 0.9rem;border-radius:6px;color:var(--muted);text-decoration:none;font-size:0.85rem;white-space:nowrap}}
  .nav a:hover{{background:#334155;color:var(--text)}}
  .nav a.active{{background:var(--accent);color:#0f172a}}
  .nav-group{{display:flex;align-items:center;gap:0.5rem;padding:0.5rem 1rem;border-left:1px solid #334155;margin-left:auto}}
  .container{{padding:1rem;max-width:1200px;margin:0 auto}}
  .card{{background:var(--card);border-radius:8px;padding:1rem;margin-bottom:1rem;border:1px solid #334155}}
  .card h2{{font-size:1rem;margin:0 0 0.75rem;color:var(--accent);border-bottom:1px solid #334155;padding-bottom:0.4rem}}
  table{{width:100%;border-collapse:collapse;font-size:0.85rem}}
  th,td{{text-align:left;padding:0.5rem;border-bottom:1px solid #334155}}
  th{{color:var(--muted);font-size:0.75rem;text-transform:uppercase}}
  tr:hover td{{background:#334155}}
  .badge{{display:inline-block;padding:0.1rem 0.5rem;border-radius:4px;font-size:0.75rem;background:#334155;color:var(--muted)}}
  .badge.ok{{background:var(--ok);color:#0f172a}}
  .badge.warn{{background:#fbbf24;color:#0f172a}}
  .badge.danger{{background:var(--danger);color:#0f172a}}
  .btn{{padding:0.4rem 0.8rem;border:1px solid var(--accent);background:transparent;color:var(--accent);border-radius:6px;cursor:pointer;font-size:0.85rem}}
  .btn:hover{{background:var(--accent);color:#0f172a}}
  .btn.danger{{border-color:var(--danger);color:var(--danger)}}
  .btn.danger:hover{{background:var(--danger);color:#fff}}
  .btn.primary{{background:var(--accent);color:#0f172a}}
  input,select{{padding:0.4rem;border:1px solid #334155;border-radius:6px;background:#0f172a;color:var(--text);font-size:0.85rem}}
  .form-group{{margin-bottom:0.75rem}}
  .form-group label{{display:block;font-size:0.8rem;color:var(--muted);margin-bottom:0.25rem}}
  .grid2{{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:1rem}}
  .stat{{background:var(--card);border-radius:8px;padding:1rem;border:1px solid #334155}}
  .stat .v{{font-size:1.5rem;font-weight:bold;color:var(--accent)}}
  .stat .l{{font-size:0.75rem;color:var(--muted)}}
  .alert{{padding:0.75rem;border-radius:6px;margin-bottom:1rem;font-size:0.85rem}}
  .alert.error{{background:#7f1d1d;border:1px solid #991b1b;color:#fecaca}}
  .alert.ok{{background:#14532d;border:1px solid #16a34a;color:#bbf7d0}}
  .alert.info{{background:#1e3a5f;border:1px solid #1d4ed8;color:#bfdbfe}}
  .small{{font-size:0.8rem;color:var(--muted)}}
  .mono{{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:0.8rem}}
  .masked{{color:var(--muted)}}
  .tabs{{display:flex;gap:0.5rem;margin-bottom:1rem}}
  .tabs a{{padding:0.5rem 1rem;border:1px solid #334155;border-radius:6px;text-decoration:none;color:var(--muted);font-size:0.85rem}}
  .tabs a.active{{background:var(--accent);color:#0f172a;border-color:var(--accent)}}
  .pagination{{display:flex;gap:0.25rem;justify-content:center;margin-top:0.75rem}}
  .pagination a{{padding:0.25rem 0.6rem;border:1px solid #334155;border-radius:4px;text-decoration:none;color:var(--accent);font-size:0.8rem}}
  .pagination a.active{{background:var(--accent);color:#0f172a}}
</style>
</head>
<body>
  <div class="topbar">
    <div><strong>TelegramRankInside</strong></div>
    <div style="margin-left:auto;display:flex;align-items:center;gap:0.5rem">
      <span class="badge small">localhost</span>
      <a href="/painel/sair">Sair</a>
    </div>
  </div>
  <div class="nav">
    <a href="/painel/" class="{'active' if active=='overview' else ''}">Visão geral</a>
    <a href="/painel/rankings" class="{'active' if active=='rankings' else ''}">Rankings</a>
    <a href="/painel/ciclos" class="{'active' if active=='ciclos' else ''}">Ciclos e rodadas</a>
    <a href="/painel/participantes" class="{'active' if active=='participantes' else ''}">Participantes</a>
    <a href="/painel/regras" class="{'active' if active=='regras' else ''}">Pontuação e regras</a>
    <a href="/painel/comandos" class="{'active' if active=='comandos' else ''}">Comandos e cooldowns</a>
    <a href="/painel/modulos" class="{'active' if active=='modulos' else ''}">Módulos</a>
    <a href="/painel/operacao" class="{'active' if active=='operacao' else ''}">Operação e diagnósticos</a>
    <a href="/painel/exportar" class="{'active' if active=='exportar' else ''}">Backups e exportações</a>
    <a href="/painel/snapshots" class="{'active' if active=='snapshots' else ''}">Snapshots</a>
    <a href="/painel/auditoria" class="{'active' if active=='auditoria' else ''}">Auditoria</a>
    <a href="/painel/config" class="{'active' if active=='config' else ''}">Configurações e acesso</a>
    <form method="GET" action="/painel/rankings" style="display:flex;align-items:center;gap:0.5rem;margin-left:auto;padding:0 1rem;border-left:1px solid #334155">
      <label style="font-size:0.78rem;color:var(--muted);margin:0;white-space:nowrap">Grupo:</label>
      <select name="chat_id" onchange="this.form.submit()" style="padding:0.3rem 0.5rem;border:1px solid #334155;border-radius:6px;background:#0f172a;color:var(--text);font-size:0.82rem;min-width:170px">{opts}</select>
      <noscript><button class="btn primary" type="submit" style="font-size:0.8rem;padding:0.3rem 0.6rem">Ir</button></noscript>
    </form>
  </div>
  <div class="container">
    {body}
  </div>
</body>
</html>"""


def _alert(kind: str, msg: str) -> str:
    return f'<div class="alert {kind}">{escape(msg)}</div>'


def _table(headers: list, rows: list, page: int = 1, per_page: int = 20, total: int = 0) -> str:
    start = (page - 1) * per_page
    page_rows = rows[start:start + per_page]
    thead = "".join(f"<th>{escape(h)}</th>" for h in headers)
    tbody = ""
    for r in page_rows:
        tbody += "<tr>" + "".join(f"<td>{escape(str(c)) if c is not None else '-'}</td>" for c in r) + "</tr>"
    pages = max(1, (total + per_page - 1) // per_page)
    pag = ""
    if pages > 1:
        for p in range(1, pages + 1):
            cls = ' class="active"' if p == page else ""
            pag += f'<a href="?p={p}"{cls}>{p}</a>'
    return f'<table><thead><tr>{thead}</tr></thead><tbody>{tbody}</tbody></table>' + (f'<div class="pagination">{pag}</div>' if pag else "")


# --------------------------------------------------------------------------- #
# Handler
# --------------------------------------------------------------------------- #
class PanelHandler(BaseHTTPRequestHandler):
    app: RankingApp = None

    # Cache de grupos conhecidos (TTL 5 min) para nao chamar API do Telegram a cada carregamento
    _chats_cache: list = []
    _chats_cache_ts: float = 0
    _chats_ttl: float = 300

    def log_message(self, format, *args):  # noqa: A002
        return

    # ---------------- sessao / auth ---------------- #
    def _current_user(self) -> str | None:
        cookie = self.headers.get("Cookie", "")
        token = None
        for part in cookie.split(";"):
            part = part.strip()
            if part.startswith("session="):
                token = part[8:]
                break
        if not token:
            return None
        row = self.app.storage.fetchone(
            "SELECT username, expires_at FROM web_sessions WHERE token = ?",
            (token,),
        )
        if row is None:
            return None
        if time.time() > float(row["expires_at"]):
            return None
        return row["username"]

    def _require_auth(self) -> bool:
        return self._current_user() is not None

    def _csrf_token(self) -> str | None:
        user = self._current_user()
        if not user:
            return None
        now = time.time()
        # reutiliza token valido existente para este usuario
        row = self.app.storage.fetchone(
            "SELECT token, expires_at FROM web_csrf_tokens WHERE username = ? AND used = 0 AND expires_at > ? ORDER BY created_at DESC LIMIT 1",
            (user, now),
        )
        if row:
            return row["token"]
        # gera um novo
        tok = secrets.token_urlsafe(24)
        with self.app.storage.transaction() as c:
            c.execute(
                "INSERT OR REPLACE INTO web_csrf_tokens (token, username, created_at, expires_at, used) VALUES (?, ?, ?, ?, 0)",
                (tok, user, now, now + 900),
            )
        return tok

    def _verify_csrf(self, token: str) -> bool:
        if not token:
            return False
        user = self._current_user()
        if not user:
            return False
        cookie = self.headers.get("Cookie", "")
        for part in cookie.split(";"):
            part = part.strip()
            if part.startswith("csrf_token="):
                return token == part[11:]
        now = time.time()
        row = self.app.storage.fetchone(
            "SELECT token FROM web_csrf_tokens WHERE token = ? AND username = ? AND used = 0 AND expires_at > ?",
            (token, user, now),
        )
        return row is not None

    def _known_chats(self) -> list:
        """Lista grupos conhecidos pelo banco (updates_received) enriquecidos com dados do Telegram."""
        import json, time
        now = time.time()
        # retorna cache se ainda valido
        if now - self._chats_cache_ts < self._chats_ttl and self._chats_cache:
            return self._chats_cache

        rows = self.app.storage.fetchall("""
            SELECT payload FROM updates_received
            WHERE type = 'message'
            ORDER BY received_at DESC
        """)
        seen = {}
        for r in rows:
            try:
                payload = json.loads(r["payload"])
                msg = payload.get("message") or payload.get("edited_message") or {}
                chat = msg.get("chat", {})
                cid = chat.get("id")
                if not cid or cid in seen:
                    continue
                seen[cid] = {
                    "id": cid,
                    "title": chat.get("title") or chat.get("username") or f"Chat {cid}",
                    "member_count": "?",
                }
            except Exception:
                continue

        chats = []
        for cid, info in seen.items():
            try:
                chat_resp = self.app.telegram.get_chat(cid)
                if chat_resp and chat_resp.get("ok"):
                    res = chat_resp["result"]
                    info["title"] = res.get("title") or res.get("username") or f"Chat {cid}"
            except Exception:
                pass
            try:
                mc = self.app.telegram.get_chat_member_count(cid)
                if mc and mc.get("ok"):
                    result = mc["result"]
                    info["member_count"] = result if isinstance(result, int) else result.get("member_count", "?")
            except Exception:
                pass
            chats.append(info)

        chats.sort(key=lambda c: c["id"])
        self._chats_cache = chats
        self._chats_cache_ts = now
        return chats

    def _send_html(self, code: int, html: str) -> None:
        body = html.encode("utf-8")
        try:
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            # define cookie csrf_token para usuarios autenticados
            csrf = self._csrf_token()
            if csrf:
                self.send_header("Set-Cookie", f"csrf_token={csrf}; Path=/painel; HttpOnly; SameSite=Lax; Max-Age=900")
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _send_json(self, code: int, data: dict) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _redirect(self, path: str) -> None:
        self.send_response(302)
        self.send_header("Location", path)
        self.end_headers()

    # ---------------- rotas ---------------- #
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")
        qs = parse_qs(parsed.query)

        # login / logout (sem auth)
        if path == "/painel/login":
            if self._require_auth():
                self._redirect("/painel/")
                return
            self._send_html(200, _page("Login", self._login_html()))
            return
        if path == "/painel/sair":
            self._redirect("/painel/login")
            return

        if not self._require_auth():
            self._redirect("/painel/login")
            return

        user = self._current_user()
        is_owner = self.app.permissions.is_owner(
            int(user) if user and user.isdigit() else -1
        ) if user and user.isdigit() else False

        # extrai chat_id selecionado e lista de grupos conhecidos
        sel_chat_id = None
        if "chat_id" in qs:
            try:
                sel_chat_id = int(qs["chat_id"][0])
            except (ValueError, TypeError):
                sel_chat_id = None
        chats = self._known_chats()

        if path == "/painel":
            self._send_html(200, _page("Visão geral", self._overview_html(), "overview", sel_chat_id, chats))
        elif path == "/painel/rankings":
            self._send_html(200, _page("Rankings", self._rankings_html(qs), "rankings", sel_chat_id, chats))
        elif path == "/painel/ciclos":
            self._send_html(200, _page("Ciclos e rodadas", self._ciclos_html(qs), "ciclos", sel_chat_id, chats))
        elif path == "/painel/participantes":
            self._send_html(200, _page("Participantes", self._participantes_html(qs), "participantes", sel_chat_id, chats))
        if path == "/painel/regras":
            ckey = _cache_key(path, sel_chat_id)
            cached = _cache_get(ckey)
            if cached is not None:
                self._send_html(200, _page("Pontuação e regras", cached, "regras", sel_chat_id, chats))
                return
            html = self._regras_html()
            _cache_set(ckey, html)
            self._send_html(200, _page("Pontuação e regras", html, "regras", sel_chat_id, chats))
            return
        elif path == "/painel/comandos":
            ckey = _cache_key(path, sel_chat_id)
            cached = _cache_get(ckey)
            if cached is not None:
                self._send_html(200, _page("Comandos e cooldowns", cached, "comandos", sel_chat_id, chats))
                return
            html = self._comandos_html()
            _cache_set(ckey, html)
            self._send_html(200, _page("Comandos e cooldowns", html, "comandos", sel_chat_id, chats))
            return
        elif path == "/painel/modulos":
            ckey = _cache_key(path, sel_chat_id)
            cached = _cache_get(ckey)
            if cached is not None:
                self._send_html(200, _page("Módulos", cached, "modulos", sel_chat_id, chats))
                return
            html = self._modulos_html()
            _cache_set(ckey, html)
            self._send_html(200, _page("Módulos", html, "modulos", sel_chat_id, chats))
            return
        elif path == "/painel/operacao":
            self._send_html(200, _page("Operação e diagnósticos", self._operacao_html(), "operacao", sel_chat_id, chats))
        elif path == "/painel/exportar":
            self._send_html(200, _page("Backups e exportações", self._exportar_html(qs), "exportar", sel_chat_id, chats))
        elif path == "/painel/auditoria":
            self._send_html(200, _page("Auditoria", self._auditoria_html(qs), "auditoria", sel_chat_id, chats))
        elif path == "/painel/snapshots":
            self._send_html(200, _page("Snapshots", self._snapshots_html(qs), "snapshots", sel_chat_id, chats))
        elif path == "/painel/snapshot/download":
            self._snapshot_download(qs)
            return
        elif path == "/painel/config":
            ckey = _cache_key(path, sel_chat_id)
            cached = _cache_get(ckey)
            if cached is not None:
                self._send_html(200, _page("Configurações e acesso", cached, "config", sel_chat_id, chats))
                return
            html = self._config_html(qs, is_owner)
            _cache_set(ckey, html)
            self._send_html(200, _page("Configurações e acesso", html, "config", sel_chat_id, chats))
            return
        else:
            self._send_html(404, _page("Não encontrado", "<p>Página não encontrada.</p>", chats=chats))

    def do_POST(self) -> None:
        try:
            parsed = urlparse(self.path)
            path = parsed.path.rstrip("/")
            qs = parse_qs(parsed.query)

            if path == "/painel/login":
                self._handle_login()
                return

            if not self._require_auth():
                self._send_json(401, {"error": "não autenticado"})
                return

            length = int(self.headers.get("Content-Length", 0))
            body_raw = self.rfile.read(length).decode("utf-8")
            body_params = parse_qs(body_raw)

            csrf = qs.get("csrf", [""])[0] or body_params.get("csrf", [""])[0] or ""
            if not self._verify_csrf(csrf):
                self._send_html(403, _page("CSRF inválido", _alert("error", "Token CSRF inválido ou expirado.")))
                return

            user = self._current_user()
            is_owner = self.app.permissions.is_owner(
                int(user) if user and user.isdigit() else -1
            ) if user and user.isdigit() else False

            if path == "/painel/config/salvar":
                self._config_salvar(body_params, is_owner)
                _cache_clear()
            elif path == "/painel/config/resetar":
                self._config_resetar(body_params, is_owner)
                _cache_clear()
            elif path == "/painel/exportar/gerar":
                self._exportar_gerar(body_params)
            elif path == "/painel/exportar/importar":
                self._exportar_importar()
            elif path == "/painel/auditoria/limpar":
                self._auditoria_limpar()
            elif path == "/painel/snapshots/gerar":
                self._snapshots_gerar(body_params)
            elif path == "/painel/sessao/encerrar":
                self._sessao_encerrar(qs)
            else:
                self._send_json(404, {"error": "não encontrado"})
        except Exception as e:
            traceback.print_exc()
            print(f"[web] erro POST {self.path}: {e}", flush=True)
            try:
                self._send_html(500, _page("Erro", f"<p>Erro interno: {e}</p>"))
            except Exception:
                pass



    # ---------------- login ---------------- #
    def _login_html(self) -> str:
        csrf = self._csrf_token() or ""
        return f"""
        <div class="card" style="max-width:380px;margin:2rem auto">
          <h2 style="margin-top:0">Entrar no painel</h2>
          <form method="POST" action="/painel/login">
            <input type="hidden" name="csrf" value="{escape(csrf)}">
            <div class="form-group">
              <label>Usuário</label>
              <input name="usuario" type="text" required autofocus>
            </div>
            <div class="form-group">
              <label>Senha</label>
              <input name="senha" type="password" required>
            </div>
            <div class="form-group" style="display:flex;align-items:center;gap:0.5rem">
              <input name="lembrar" type="checkbox" id="lembrar">
              <label for="lembrar" style="margin:0;font-size:0.85rem">Lembrar-me (30 dias)</label>
            </div>
            <button class="btn primary" type="submit">Entrar</button>
          </form>
          <p class="small">Acesso restrito a 127.0.0.1</p>
        </div>"""

    def _handle_login(self) -> None:
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length).decode("utf-8")
        params = parse_qs(body)
        usuario = params.get("usuario", [""])[0]
        senha = params.get("senha", [""])[0]

        row = self.app.storage.fetchone(
            "SELECT password_hash FROM web_users WHERE username = ?",
            (usuario,),
        )
        if not row:
            self._send_html(401, _page("Login", _alert("error", "Usuário ou senha inválidos") + self._login_html()))
            return
        pw_hash = hashlib.sha256(senha.encode("utf-8")).hexdigest()
        if pw_hash != row["password_hash"]:
            self._send_html(401, _page("Login", _alert("error", "Usuário ou senha inválidos") + self._login_html()))
            return

        token = secrets.token_urlsafe(32)
        now = time.time()
        lembrar = params.get("lembrar", [""])[0] == "on"
        max_age = 30 * 24 * 3600 if lembrar else 3600  # 30 dias ou 1 hora
        csrf_tok = secrets.token_urlsafe(24)
        with self.app.storage.transaction() as c:
            c.execute(
                "INSERT OR REPLACE INTO web_sessions (token, username, created_at, expires_at, csrf_token) VALUES (?, ?, ?, ?, ?)",
                (token, usuario, now, now + max_age, csrf_tok),
            )
        self.send_response(302)
        self.send_header("Location", "/painel/")
        self.send_header(
            "Set-Cookie",
            f"session={token}; Path=/painel; HttpOnly; SameSite=Lax; Max-Age={max_age}",
        )
        self.end_headers()

    # ---------------- paginas ---------------- #
    def _overview_html(self) -> str:
        storage = self.app.storage
        total_msgs = storage.fetchone("SELECT COUNT(*) as c FROM ranking_messages")["c"]
        total_pts = storage.fetchone("SELECT COUNT(*) as c FROM ranking_points")["c"]
        total_users = storage.fetchone("SELECT COUNT(DISTINCT user_id) as c FROM ranking_messages")["c"]
        rounds = storage.fetchall("SELECT week_start, state FROM ranking_rounds ORDER BY week_start DESC LIMIT 5")
        rounds_html = "".join(
            f"<tr><td>{r['week_start']}</td><td><span class='badge {'ok' if r['state']=='closed' else 'warn'}'>{r['state']}</span></td></tr>"
            for r in rounds
        )
        chats = self._known_chats()
        groups_html = ""
        if chats:
            group_rows = []
            for c in chats:
                cid = c["id"]
                gm = storage.fetchone(
                    "SELECT COUNT(*) as c FROM ranking_messages WHERE chat_id = ?", (cid,)
                )["c"]
                gp = storage.fetchone(
                    "SELECT COUNT(*) as c FROM ranking_points WHERE chat_id = ?", (cid,)
                )["c"]
                group_rows.append([c.get("title") or f"Chat {cid}", cid, c.get("member_count", "?"), gm, gp])
            groups_html = _table(
                ["Grupo", "Chat ID", "Membros", "Mensagens", "Pontos"],
                group_rows,
                total=len(group_rows),
            )
        mods = self.app.modules.list_enabled()
        mod_rows = [[m.module_id, m.version, "Ativo" if m.enabled else "Inativo", ", ".join(c.name for c in m.commands)] for m in mods]
        mod_html = _table(["ID", "Versão", "Estado", "Comandos"], mod_rows, total=len(mod_rows)) if mods else "<p class='small'>Nenhum módulo carregado.</p>"

        # ciclo ativo e termino estimado
        cycle_row = storage.fetchone("SELECT cycle_id, started_at, participants FROM ranking_cycles WHERE state = 'active' ORDER BY started_at DESC LIMIT 1")
        ciclo_html = ""
        if cycle_row:
            import json as _json
            participantes = _json.loads(cycle_row["participants"] or "[]")
            n = len(participantes) if participantes else 0
            semanas = -(-n // 3) if n > 0 else 1
            from datetime import datetime, timedelta, timezone as _tz
            try:
                inicio = datetime.fromisoformat(cycle_row["started_at"])
            except Exception:
                inicio = datetime.now(_tz(timedelta(hours=-3)))
            if not inicio.tzinfo:
                inicio = inicio.replace(tzinfo=_tz(timedelta(hours=-3)))
            termino = inicio + timedelta(weeks=semanas)
            ciclo_html = f"""
        <div class="card">
          <h2>Ciclo atual</h2>
          <p><strong>ID:</strong> {escape(cycle_row['cycle_id'])}</p>
          <p><strong>Iniciado em:</strong> {escape(cycle_row['started_at'])}</p>
          <p><strong>Término estimado:</strong> {termino.strftime('%d/%m/%Y %H:%M')}</p>
          <p><strong>Participantes elegíveis:</strong> {n}</p>
          <p class="small">3 vagas de pódio por semana. Ciclo encerra quando todos passarem pelo top 3.</p>
        </div>"""

        return f"""
        <div class="card">
          <h2>Visão geral</h2>
          <div class="grid2">
            <div class="stat"><div class="v">{total_msgs}</div><div class="l">Mensagens armazenadas</div></div>
            <div class="stat"><div class="v">{total_pts}</div><div class="l">Lançamentos de pontos</div></div>
            <div class="stat"><div class="v">{total_users}</div><div class="l">Usuários únicos</div></div>
            <div class="stat"><div class="v">{len(chats)}</div><div class="l">Grupos monitorados</div></div>
            <div class="stat"><div class="v badge ok">Online</div><div class="l">Bot em execução</div></div>
            <div class="stat"><div class="v">{escape(str(self.app.config.get('WEB_PORT',2020)))}</div><div class="l">Painel em http://127.0.0.1:{self.app.config.get('WEB_PORT',2020)}/painel/</div></div>
          </div>
        </div>
        {ciclo_html}
        <div class="card">
          <h2>Últimas rodadas</h2>
          <table>
            <thead><tr><th>Semana</th><th>Estado</th></tr></thead>
            <tbody>{rounds_html or '<tr><td colspan="2">Sem rodadas ainda.</td></tr>'}</tbody>
          </table>
        </div>
        <div class="card">
          <h2>Grupos monitorados</h2>
          {groups_html or '<p class="small">Nenhum grupo encontrado.</p>'}
        </div>
        <div class="card">
          <h2>Módulos instalados</h2>
          {mod_html}
        </div>"""

    def _rankings_html(self, qs) -> str:
        chat_id = int(qs.get("chat_id", ["-1002267119439"])[0])
        from bot.modules.ranking.storage import week_start_for
        # semana selecionada (ou atual)
        ws_param = qs.get("week_start", [None])[0]
        if ws_param:
            ws = ws_param
        else:
            ws = week_start_for(int(time.time()), self.app.config.get("TZ", "America/Sao_Paulo"))
        # lista de semanas disponíveis para filtro
        weeks = self.app.storage.fetchall(
            "SELECT DISTINCT week_start as ws FROM ranking_points WHERE chat_id = ? ORDER BY week_start DESC LIMIT 20",
            (chat_id,)
        )
        week_options = "".join(
            f'<option value="{w["ws"]}" {"selected" if w["ws"] == ws else ""}>{w["ws"]}</option>'
            for w in weeks
        )
        current_ws = week_start_for(int(time.time()), self.app.config.get("TZ", "America/Sao_Paulo"))
        # ----- Filtros avançados -----
        filtro_pos = qs.get("f_pos", [""])[0].strip()      # posicao exata
        filtro_pos_ge = qs.get("f_pos_ge", [""])[0].strip() # posicao >=
        filtro_pos_le = qs.get("f_pos_le", [""])[0].strip() # posicao <=
        filtro_user = qs.get("f_user", [""])[0].strip()     # usuario contem
        filtro_id = qs.get("f_id", [""])[0].strip()         # id exato
        filtro_pts_ge = qs.get("f_pts_ge", [""])[0].strip() # pontos >=
        filtro_pts_le = qs.get("f_pts_le", [""])[0].strip() # pontos <=

        rows = self.app.storage.fetchall("""
            SELECT rp.user_id,
                   SUM(rp.points) as total,
                   MAX(rm.username) as username,
                   MAX(rm.first_name) as first_name
            FROM ranking_points rp
            LEFT JOIN ranking_messages rm ON rm.chat_id = rp.chat_id AND rm.user_id = rp.user_id
            WHERE rp.chat_id = ? AND rp.week_start = ?
            GROUP BY rp.user_id
        """, (chat_id, ws))

        # Monta lista com posição
        ranked = []
        for i, r in enumerate(sorted(rows, key=lambda x: x["total"], reverse=True), start=1):
            ranked.append({
                "pos": i,
                "user_id": r["user_id"],
                "total": round(r["total"], 2),
                "username": r["username"] or "",
                "first_name": r["first_name"] or "",
            })

        # Aplica filtros
        filtrados = []
        for item in ranked:
            ok = True
            if filtro_pos and str(item["pos"]) != filtro_pos:
                ok = False
            if ok and filtro_pos_ge:
                try:
                    if item["pos"] < int(filtro_pos_ge):
                        ok = False
                except ValueError:
                    pass
            if ok and filtro_pos_le:
                try:
                    if item["pos"] > int(filtro_pos_le):
                        ok = False
                except ValueError:
                    pass
            if ok and filtro_user:
                if filtro_user.lower() not in (item["username"] + " " + item["first_name"]).lower():
                    ok = False
            if ok and filtro_id:
                if str(item["user_id"]) != filtro_id:
                    ok = False
            if ok and filtro_pts_ge:
                try:
                    if item["total"] < float(filtro_pts_ge):
                        ok = False
                except ValueError:
                    pass
            if ok and filtro_pts_le:
                try:
                    if item["total"] > float(filtro_pts_le):
                        ok = False
                except ValueError:
                    pass
            if ok:
                filtrados.append(item)

        data = [[r["pos"], f"@{r['username']}" if r["username"] else (r["first_name"] or f'Usuário {r["user_id"]}'), r["user_id"], r["total"]] for r in filtrados]

        # Podio visual (top 3)
        podium_html = ""
        medals = {1: "🥇", 2: "🥈", 3: "🥉"}
        if data:
            podium_items = []
            for i in range(min(3, len(data))):
                pos = i + 1
                medal = medals.get(pos, str(pos))
                uid, pts, uname, fname = data[i][2], data[i][3], data[i][1], data[i][1]
                nome = uname if uname.startswith("@") else (fname or f"ID {uid}")
                podium_items.append(
                    f"<div style='display:flex;align-items:center;gap:0.75rem;padding:0.75rem;border-radius:8px;'"
                    f"background:#334155;margin-bottom:0.5rem;border:1px solid #475569;'>"
                    f"<span style='font-size:1.5rem'>{medal}</span>"
                    f"<div><strong>#{pos}</strong> — <code>{nome}</code> (ID {uid})</div>"
                    f"<div style='margin-left:auto;color:#38bdf8;font-weight:bold'>{pts} pts</div>"
                    f"</div>"
                )
            podium_html = f"""
            <div class="card">
              <h2>Prévia do pódio semanal — {ws}</h2>
              <div style="display:flex;gap:0.5rem;flex-wrap:wrap">{''.join(podium_items)}</div>
            </div>"""

        # Filtro de semana
        semana_filtro = f"""
        <div class="card" style="margin-bottom:1rem">
          <form method="GET" action="/painel/rankings" style="display:flex;gap:0.5rem;align-items:flex-start;flex-wrap:wrap">
            <input type="hidden" name="chat_id" value="{chat_id}">
            <label style="font-size:0.8rem;color:var(--muted);margin:0;white-space:nowrap">Semana:</label>
            <select name="week_start" onchange="this.form.submit()" style="padding:0.35rem;border:1px solid #334155;border-radius:6px;background:#0f172a;color:var(--text);font-size:0.82rem;min-width:130px">
              <option value="">Semana atual ({current_ws})</option>
              {week_options}
            </select>
            <noscript><button class="btn primary" type="submit">Ir</button></noscript>
          </form>
          <p class="small">Selecione uma semana passada para ver o ranking histórico dela.</p>
        </div>"""

        # Filtros avançados
        filtros_avancados = f"""
        <div class="card" style="margin-bottom:1rem">
          <h3 style="margin-top:0;font-size:0.9rem;color:var(--accent)">Filtro avançado — Ranking</h3>
          <form method="GET" action="/painel/rankings" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:0.5rem;align-items:end">
            <input type="hidden" name="chat_id" value="{chat_id}">
            <input type="hidden" name="week_start" value="{ws}">
            <div style="display:flex;flex-direction:column">
              <label style="font-size:0.75rem;color:var(--muted)">Posição exata</label>
              <input name="f_pos" type="number" value="{filtro_pos}" placeholder="ex: 5" style="padding:0.35rem;border:1px solid #334155;border-radius:6px;background:#0f172a;color:var(--text);font-size:0.82rem">
            </div>
            <div style="display:flex;flex-direction:column;gap:0.25rem">
              <label style="font-size:0.75rem;color:var(--muted)">Posição ≥</label>
              <input name="f_pos_ge" type="number" value="{filtro_pos_ge}" placeholder="mín" style="padding:0.35rem;border:1px solid #334155;border-radius:6px;background:#0f172a;color:var(--text);font-size:0.82rem">
              <label style="font-size:0.75rem;color:var(--muted)">Posição ≤</label>
              <input name="f_pos_le" type="number" value="{filtro_pos_le}" placeholder="máx" style="padding:0.35rem;border:1px solid #334155;border-radius:6px;background:#0f172a;color:var(--text);font-size:0.82rem">
            </div>
            <div style="display:flex;flex-direction:column">
              <label style="font-size:0.75rem;color:var(--muted)">Usuário contém</label>
              <input name="f_user" type="text" value="{escape(filtro_user)}" placeholder="@nome" style="padding:0.35rem;border:1px solid #334155;border-radius:6px;background:#0f172a;color:var(--text);font-size:0.82rem">
            </div>
            <div style="display:flex;flex-direction:column">
              <label style="font-size:0.75rem;color:var(--muted)">ID exato</label>
              <input name="f_id" type="number" value="{filtro_id}" placeholder="user_id" style="padding:0.35rem;border:1px solid #334155;border-radius:6px;background:#0f172a;color:var(--text);font-size:0.82rem">
            </div>
            <div style="display:flex;flex-direction:column;gap:0.25rem">
              <label style="font-size:0.75rem;color:var(--muted)">Pontos ≥</label>
              <input name="f_pts_ge" type="number" step="0.1" value="{filtro_pts_ge}" placeholder="0" style="padding:0.35rem;border:1px solid #334155;border-radius:6px;background:#0f172a;color:var(--text);font-size:0.82rem">
              <label style="font-size:0.75rem;color:var(--muted)">Pontos ≤</label>
              <input name="f_pts_le" type="number" step="0.1" value="{filtro_pts_le}" placeholder="0" style="padding:0.35rem;border:1px solid #334155;border-radius:6px;background:#0f172a;color:var(--text);font-size:0.82rem">
            </div>
            <button class="btn primary" type="submit" style="padding:0.4rem 0.8rem;font-size:0.82rem">Aplicar filtro</button>
            <a href="/painel/rankings?chat_id={chat_id}&week_start={ws}" class="btn" style="padding:0.4rem 0.8rem;font-size:0.82rem;text-decoration:none">Limpar</a>
          </form>
          <p class="small">Filtre por posição, usuário, ID ou pontos. Combine vários critérios.</p>
        </div>"""

        return f"""
        {semana_filtro}
        {filtros_avancados}
        {podium_html}
        <div class="card">
          <h2>Top 10 — Semana {ws}</h2>
          {_table(["Posição", "Usuário", "ID", "Pontos"], data[:10], total=len(data))}
          <p class="small">{len(data)} participante(s) corresponde(m) ao(s) filtro(s).</p>
        </div>"""

    def _ciclos_html(self, qs) -> str:
        # ----- Filtros avançados para ciclos -----
        filtro_estado = qs.get("f_estado", [""])[0].strip()
        filtro_inicio_de = qs.get("f_inicio_de", [""])[0].strip()
        filtro_inicio_ate = qs.get("f_inicio_ate", [""])[0].strip()
        filtro_part_ge = qs.get("f_part_ge", [""])[0].strip()
        filtro_part_le = qs.get("f_part_le", [""])[0].strip()
        filtro_podio_ge = qs.get("f_podio_ge", [""])[0].strip()

        rows = self.app.storage.fetchall("SELECT * FROM ranking_cycles ORDER BY started_at DESC LIMIT 50")
        data = []
        from datetime import datetime, timedelta, timezone as _tz
        import json as _json
        for r in rows:
            participantes = _json.loads(r["participants"] or "[]")
            n = len(participantes) if participantes else 0
            try:
                inicio = datetime.fromisoformat(r["started_at"])
            except Exception:
                inicio = datetime.now(_tz(timedelta(hours=-3)))
            if not inicio.tzinfo:
                inicio = inicio.replace(tzinfo=_tz(timedelta(hours=-3)))
            semanas = -(-n // 3) if n > 0 else 1
            termino = inicio + timedelta(weeks=semanas)
            podiums = self.app.storage.fetchall(
                "SELECT COUNT(*) as qtd FROM ranking_podiums WHERE cycle_id = ?", (r["cycle_id"],)
            )
            qtd_podiums = podiums[0]["qtd"] if podiums else 0

            # Aplica filtros
            ok = True
            if filtro_estado and r["state"] != filtro_estado:
                ok = False
            if ok and filtro_inicio_de:
                try:
                    if inicio.isoformat() < filtro_inicio_de:
                        ok = False
                except Exception:
                    pass
            if ok and filtro_inicio_ate:
                try:
                    if inicio.isoformat() > filtro_inicio_ate:
                        ok = False
                except Exception:
                    pass
            if ok and filtro_part_ge:
                try:
                    if n < int(filtro_part_ge):
                        ok = False
                except ValueError:
                    pass
            if ok and filtro_part_le:
                try:
                    if n > int(filtro_part_le):
                        ok = False
                except ValueError:
                    pass
            if ok and filtro_podio_ge:
                try:
                    if qtd_podiums < int(filtro_podio_ge):
                        ok = False
                except ValueError:
                    pass
            if not ok:
                continue

            data.append([
                r["cycle_id"],
                inicio.strftime("%d/%m/%Y %H:%M"),
                termino.strftime("%d/%m/%Y %H:%M"),
                r["state"],
                n,
                qtd_podiums,
            ])

        estados = ["active", "completed", "paused", "cancelled"]
        estado_opts = "".join(
            f'<option value="{e}" {"selected" if e == filtro_estado else ""}>{e}</option>'
            for e in estados
        )

        filtros_avancados = f"""
        <div class="card" style="margin-bottom:1rem">
          <h3 style="margin-top:0;font-size:0.9rem;color:var(--accent)">Filtro avançado — Ciclos</h3>
          <form method="GET" action="/painel/ciclos" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:0.5rem;align-items:end">
            <div style="display:flex;flex-direction:column">
              <label style="font-size:0.75rem;color:var(--muted)">Estado</label>
              <select name="f_estado" style="padding:0.35rem;border:1px solid #334155;border-radius:6px;background:#0f172a;color:var(--text);font-size:0.82rem">
                <option value="">todos</option>
                {estado_opts}
              </select>
            </div>
            <div style="display:flex;flex-direction:column">
              <label style="font-size:0.75rem;color:var(--muted)">Início de</label>
              <input name="f_inicio_de" type="datetime-local" value="{filtro_inicio_de}" style="padding:0.35rem;border:1px solid #334155;border-radius:6px;background:#0f172a;color:var(--text);font-size:0.82rem">
            </div>
            <div style="display:flex;flex-direction:column">
              <label style="font-size:0.75rem;color:var(--muted)">Início até</label>
              <input name="f_inicio_ate" type="datetime-local" value="{filtro_inicio_ate}" style="padding:0.35rem;border:1px solid #334155;border-radius:6px;background:#0f172a;color:var(--text);font-size:0.82rem">
            </div>
            <div style="display:flex;flex-direction:column;gap:0.25rem">
              <label style="font-size:0.75rem;color:var(--muted)">Participantes ≥</label>
              <input name="f_part_ge" type="number" value="{filtro_part_ge}" placeholder="mín" style="padding:0.35rem;border:1px solid #334155;border-radius:6px;background:#0f172a;color:var(--text);font-size:0.82rem">
              <label style="font-size:0.75rem;color:var(--muted)">Participantes ≤</label>
              <input name="f_part_le" type="number" value="{filtro_part_le}" placeholder="máx" style="padding:0.35rem;border:1px solid #334155;border-radius:6px;background:#0f172a;color:var(--text);font-size:0.82rem">
            </div>
            <div style="display:flex;flex-direction:column">
              <label style="font-size:0.75rem;color:var(--muted)">Pódios ≥</label>
              <input name="f_podio_ge" type="number" value="{filtro_podio_ge}" placeholder="mín" style="padding:0.35rem;border:1px solid #334155;border-radius:6px;background:#0f172a;color:var(--text);font-size:0.82rem">
            </div>
            <button class="btn primary" type="submit" style="padding:0.4rem 0.8rem;font-size:0.82rem">Aplicar filtro</button>
            <a href="/painel/ciclos" class="btn" style="padding:0.4rem 0.8rem;font-size:0.82rem;text-decoration:none">Limpar</a>
          </form>
          <p class="small">Filtre por estado, período de início, quantidade de participantes e pódios.</p>
        </div>"""

        return f"""
        {filtros_avancados}
        <div class="card">
          <h2>Ciclos de pódio</h2>
          {_table(["ID do ciclo", "Início", "Término estimado", "Estado", "Participantes", "Pódios"], data, total=len(data))}
          <p class="small">Término estimado = início + (ceil(participantes / 3)) semanas, com 3 vagas de pódio por semana.</p>
        </div>"""

    def _participantes_html(self, qs) -> str:
        chat_id = int(qs.get("chat_id", ["-1002267119439"])[0])
        # ----- Filtros avançados para participantes -----
        filtro_user = qs.get("f_user", [""])[0].strip()
        filtro_id = qs.get("f_id", [""])[0].strip()
        filtro_msgs_ge = qs.get("f_msgs_ge", [""])[0].strip()
        filtro_msgs_le = qs.get("f_msgs_le", [""])[0].strip()
        filtro_pts_ge = qs.get("f_pts_ge", [""])[0].strip()
        filtro_pts_le = qs.get("f_pts_le", [""])[0].strip()

        rows = self.app.storage.fetchall("""
            SELECT rp.user_id,
                   MAX(rm.username) as username,
                   MAX(rm.first_name) as first_name,
                   COUNT(*) as msgs,
                   SUM(rp.points) as total
            FROM ranking_points rp
            LEFT JOIN ranking_messages rm ON rm.chat_id = rp.chat_id AND rm.user_id = rp.user_id
            WHERE rp.chat_id = ?
            GROUP BY rp.user_id
        """, (chat_id,))

        data = []
        for r in rows:
            uid = r["user_id"]
            username = r["username"] or ""
            first = r["first_name"] or ""
            if username:
                nome = f"@{username}"
            elif first:
                nome = first
            else:
                nome = f"ID {uid}"
            msgs = r["msgs"]
            total = round(r["total"], 2)

            # Aplica filtros
            ok = True
            if filtro_user:
                if filtro_user.lower() not in (username + " " + first).lower():
                    ok = False
            if ok and filtro_id:
                if str(uid) != filtro_id:
                    ok = False
            if ok and filtro_msgs_ge:
                try:
                    if msgs < int(filtro_msgs_ge):
                        ok = False
                except ValueError:
                    pass
            if ok and filtro_msgs_le:
                try:
                    if msgs > int(filtro_msgs_le):
                        ok = False
                except ValueError:
                    pass
            if ok and filtro_pts_ge:
                try:
                    if total < float(filtro_pts_ge):
                        ok = False
                except ValueError:
                    pass
            if ok and filtro_pts_le:
                try:
                    if total > float(filtro_pts_le):
                        ok = False
                except ValueError:
                    pass
            if not ok:
                continue

            data.append([nome, uid, msgs, total])

        filtros_avancados = f"""
        <div class="card" style="margin-bottom:1rem">
          <h3 style="margin-top:0;font-size:0.9rem;color:var(--accent)">Filtro avançado — Participantes</h3>
          <form method="GET" action="/painel/participantes" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:0.5rem;align-items:end">
            <input type="hidden" name="chat_id" value="{chat_id}">
            <div style="display:flex;flex-direction:column">
              <label style="font-size:0.75rem;color:var(--muted)">Usuário contém</label>
              <input name="f_user" type="text" value="{escape(filtro_user)}" placeholder="@nome" style="padding:0.35rem;border:1px solid #334155;border-radius:6px;background:#0f172a;color:var(--text);font-size:0.82rem">
            </div>
            <div style="display:flex;flex-direction:column">
              <label style="font-size:0.75rem;color:var(--muted)">ID exato</label>
              <input name="f_id" type="number" value="{filtro_id}" placeholder="user_id" style="padding:0.35rem;border:1px solid #334155;border-radius:6px;background:#0f172a;color:var(--text);font-size:0.82rem">
            </div>
            <div style="display:flex;flex-direction:column;gap:0.25rem">
              <label style="font-size:0.75rem;color:var(--muted)">Mensagens pontuadas ≥</label>
              <input name="f_msgs_ge" type="number" value="{filtro_msgs_ge}" placeholder="mín" style="padding:0.35rem;border:1px solid #334155;border-radius:6px;background:#0f172a;color:var(--text);font-size:0.82rem">
              <label style="font-size:0.75rem;color:var(--muted)">Mensagens pontuadas ≤</label>
              <input name="f_msgs_le" type="number" value="{filtro_msgs_le}" placeholder="máx" style="padding:0.35rem;border:1px solid #334155;border-radius:6px;background:#0f172a;color:var(--text);font-size:0.82rem">
            </div>
            <div style="display:flex;flex-direction:column;gap:0.25rem">
              <label style="font-size:0.75rem;color:var(--muted)">Pontos totais ≥</label>
              <input name="f_pts_ge" type="number" step="0.1" value="{filtro_pts_ge}" placeholder="0" style="padding:0.35rem;border:1px solid #334155;border-radius:6px;background:#0f172a;color:var(--text);font-size:0.82rem">
              <label style="font-size:0.75rem;color:var(--muted)">Pontos totais ≤</label>
              <input name="f_pts_le" type="number" step="0.1" value="{filtro_pts_le}" placeholder="0" style="padding:0.35rem;border:1px solid #334155;border-radius:6px;background:#0f172a;color:var(--text);font-size:0.82rem">
            </div>
            <button class="btn primary" type="submit" style="padding:0.4rem 0.8rem;font-size:0.82rem">Aplicar filtro</button>
            <a href="/painel/participantes?chat_id={chat_id}" class="btn" style="padding:0.4rem 0.8rem;font-size:0.82rem;text-decoration:none">Limpar</a>
          </form>
          <p class="small">Filtre por usuário, ID, mensagens pontuadas e pontos totais.</p>
        </div>"""

        return f"""
        <div class="card">
          <h2>Participantes — grupo {chat_id}</h2>
          {filtros_avancados}
          {_table(["Usuário", "ID", "Mensagens pontuadas", "Pontos totais"], data, total=len(data))}
        </div>"""

    def _regras_html(self) -> str:
        return """
        <div class="card">
          <h2>Regras de pontuação (semanal)</h2>
          <ul>
            <li>Texto próprio: +0,7</li>
            <li>Resposta a outra pessoa: +1,1</li>
            <li>3 mensagens consecutivas de texto: +0,9 total</li>
            <li>4ª mensagem consecutiva: −0,1</li>
            <li>Vídeo com explicação própria: +0,7</li>
            <li>Link sem comentário: −0,3</li>
            <li>3 encaminhamentos consecutivos: −0,6</li>
            <li>Mensagem idêntica repetida em ≤10 min: sem pontos positivos</li>
          </ul>
          <p class="small">A pontuação reinicia toda semana (segunda-feira, 00:00, America/Sao_Paulo).</p>
        </div>"""

    def _comandos_html(self) -> str:
        return """
        <div class="card">
          <h2>Comandos públicos</h2>
          <table>
            <thead><tr><th>Comando</th><th>Descrição</th><th>Cooldown</th></tr></thead>
            <tbody>
              <tr><td>!rank</td><td>Top 10 da semana</td><td>5 min</td></tr>
              <tr><td>!rciclo</td><td>Ciclo atual e elegibilidade ao pódio</td><td>5 min</td></tr>
              <tr><td>!pontos</td><td>Sua pontuação</td><td>5 min</td></tr>
              <tr><td>!posicao</td><td>Sua posição no rodízio</td><td>5 min</td></tr>
              <tr><td>!historico</td><td>Rodadas anteriores</td><td>5 min</td></tr>
              <tr><td>!regras</td><td>Regras de pontuação</td><td>5 min</td></tr>
              <tr><td>!ajuda</td><td>Lista de comandos</td><td>5 min</td></tr>
            </tbody>
          </table>
        </div>
        <div class="card">
          <h2>Comandos administrativos (owner/admin)</h2>
          <table>
            <thead><tr><th>Comando</th><th>Permissão</th><th>Descrição</th></tr></thead>
            <tbody>
              <tr><td>!status</td><td>Admin / Owner</td><td>Saúde, sincronização, fila</td></tr>
              <tr><td>!check</td><td>Admin / Owner</td><td>Auditoria e recontagem</td></tr>
              <tr><td>!stop</td><td>Owner</td><td>Parar o bot</td></tr>
              <tr><td>!reboot</td><td>Owner</td><td>Reiniciar o bot</td></tr>
              <tr><td>!web</td><td>Owner</td><td>Info de acesso ao painel (privado)</td></tr>
            </tbody>
          </table>
        </div>"""

    def _modulos_html(self) -> str:
        mods = self.app.modules.list_enabled()
        rows = [[m.module_id, m.version, "Ativo" if m.enabled else "Inativo", ", ".join(c.name for c in m.commands)] for m in mods]
        return f"""
        <div class="card">
          <h2>Módulos instalados</h2>
          {_table(["ID", "Versão", "Estado", "Comandos"], rows, total=len(rows))}
        </div>"""

    def _operacao_html(self) -> str:
        storage = self.app.storage
        hb = storage.fetchone("SELECT MAX(ts) as ts FROM heartbeat")
        return f"""
        <div class="card">
          <h2>Saúde do bot</h2>
          <p>Processo: <span class="badge ok">Rodando</span></p>
          <p>Último heartbeat: {hb['ts'] if hb else '—'}</p>
          <p>Painel: <code>http://127.0.0.1:{self.app.config.get('WEB_PORT',2020)}/painel/</code></p>
        </div>
        <div class="card">
          <h2>Diagnósticos</h2>
          <p class="small">Use <code>!status</code> no grupo (privado ao admin) ou acesse <code>/painel/operacao</code> para detalhes.</p>
        </div>"""

    def _exportar_html(self, qs) -> str:
        json_dir = Path(self.app.config.get("JSON_DIR", "data/json"))
        files = []
        if json_dir.exists():
            for f in sorted(json_dir.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True)[:10]:
                files.append([f.name, f"{f.stat().st_size} bytes", time.ctime(f.stat().st_mtime)])
        imported = qs.get("imported", [None])[0]
        imported_alert = ""
        if imported:
            imported_alert = _alert("ok", f"{imported} registro(s) importado(s) com sucesso.")
        return f"""
        <div class="card">
          <h2>Exportações JSON</h2>
          {imported_alert}
          {_table(["Arquivo", "Tamanho", "Gerado em"], files, total=len(files)) if files else '<p class="small">Nenhuma exportação ainda.</p>'}
          <form method="POST" action="/painel/exportar/gerar" style="margin-top:1rem">
            <input type="hidden" name="csrf" value="{escape(self._csrf_token() or '')}">
            <div class="form-group">
              <label>Chat ID</label>
              <input name="chat_id" type="text" value="{qs.get('chat_id', ['-1002267119439'])[0]}" required>
            </div>
            <button class="btn primary" type="submit">Gerar snapshot desta semana</button>
          </form>
        </div>
        <div class="card">
          <h2>Importar backup</h2>
          <p class="small">Envie um arquivo JSON de snapshot gerado anteriormente para restaurar os dados do ranking.</p>
          <form method="POST" action="/painel/exportar/importar" enctype="multipart/form-data" style="margin-top:1rem">
            <input type="hidden" name="csrf" value="{escape(self._csrf_token() or '')}">
            <div class="form-group">
              <label>Arquivo de backup</label>
              <input name="backup_file" type="file" accept=".json" required>
            </div>
            <button class="btn primary" type="submit">Importar backup</button>
          </form>
        </div>"""

    def _auditoria_html(self, qs) -> str:
        storage = self.app.storage
        rows = storage.fetchall("SELECT id, actor_id, action, params, result, created_at FROM audit_log ORDER BY created_at DESC LIMIT 100")
        data = []
        for r in rows:
            import json as _json
            params = r["params"] or ""
            params_legivel = ""
            if params:
                try:
                    p = _json.loads(params)
                    if isinstance(p, dict):
                        partes = []
                        for k, v in p.items():
                            partes.append(f"{k}={v}")
                        params_legivel = "; ".join(partes)
                    else:
                        params_legivel = str(p)
                except Exception:
                    params_legivel = params
            data.append([
                r["id"],
                r["actor_id"] or "—",
                r["action"],
                params_legivel,
                r["result"] or "—",
                r["created_at"],
            ])
        # estatisticas de auditoria
        stats = storage.fetchall("SELECT action, COUNT(*) as qtd FROM audit_log GROUP BY action ORDER BY qtd DESC")
        stat_rows = [[s["action"], s["qtd"]] for s in stats]
        # usuarios que mais auditoria fizeram
        top_atores = storage.fetchall("SELECT actor_id, COUNT(*) as qtd FROM audit_log WHERE actor_id IS NOT NULL GROUP BY actor_id ORDER BY qtd DESC LIMIT 5")
        ator_rows = [[r["actor_id"], r["qtd"]] for r in top_atores]
        csrf = self._csrf_token() or ""
        return f"""
        <div class="grid2">
          <div class="stat"><div class="v">{len(data)}</div><div class="l">Entradas de auditoria</div></div>
          <div class="stat"><div class="v">{len(stats)}</div><div class="l">Tipos de ação</div></div>
        </div>
        <div class="card">
          <h2>Ações por tipo</h2>
          {_table(["Ação", "Quantidade"], stat_rows, total=len(stat_rows)) if stat_rows else '<p class="small">Sem auditoria ainda.</p>'}
        </div>
        <div class="card">
          <h2>Usuários que mais auditam</h2>
          {_table(["Usuário (ID)", "Ações"], ator_rows, total=len(ator_rows)) if ator_rows else '<p class="small">Nenhum ainda.</p>'}
        </div>
        <div class="card">
          <h2>Log de auditoria (últimas 100)</h2>
          {_table(["ID", "Ator (ID)", "Ação", "Parâmetros", "Resultado", "Em"], data, total=len(data)) if data else '<p class="small">Sem auditoria ainda.</p>'}
        </div>
        <div class="card">
          <h2>Limpar auditoria</h2>
          <form method="POST" action="/painel/auditoria/limpar" style="margin-top:1rem">
            <input type="hidden" name="csrf" value="{escape(csrf)}">
            <button class="btn danger" type="submit" onclick="return confirm('Tem certeza que deseja limpar todo o log de auditoria?')">Limpar log de auditoria</button>
          </form>
        </div>"""

    def _snapshots_html(self, qs) -> str:
        storage = self.app.storage
        SNAPSHOT_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "snapshots"
        arquivos = []
        if SNAPSHOT_DIR.exists():
            for f in sorted(SNAPSHOT_DIR.glob("snapshot_*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
                try:
                    data = json.loads(f.read_text(encoding="utf-8"))
                    arquivos.append([
                        f.name,
                        str(data.get("chat_id", "—")),
                        str(data.get("week_start", "—")),
                        data.get("total_participantes", 0),
                        round(data.get("total_pontos", 0), 2),
                        f"<a href='/painel/snapshot/download?file={f.name}' class='btn primary' style='padding:0.2rem 0.5rem;font-size:0.8rem'>Baixar</a>",
                    ])
                except Exception:
                    arquivos.append([f.name, "—", "—", 0, 0, "<span class='small'>erro ao ler</span>"])

        rows = storage.fetchall("SELECT * FROM snapshot_log ORDER BY created_at DESC LIMIT 20")
        log_rows = []
        for r in rows:
            up = "Sim" if r["uploaded"] else "Não"
            if r["upload_error"]:
                up += f" <span class='badge danger' title='{escape(r['upload_error'])}'>erro</span>"
            elif r["uploaded_at"]:
                up += f" <span class='badge ok'>ok</span>"
            import time as _time
            up_at = _time.strftime("%d/%m %H:%M", _time.localtime(r["uploaded_at"])) if r["uploaded_at"] else "—"
            log_rows.append([
                r["id"], r["chat_id"], r["week_start"], r["file_name"],
                r["records"], up,
                _time.strftime("%d/%m %H:%M", _time.localtime(r["created_at"])),
                up_at,
            ])

        repo_url = self.app.config.get("SNAPSHOT_REPO_URL") if hasattr(self.app, 'config') else None
        repo_status = "Configurado" if repo_url else "Não configurado"
        repo_badge = f"<span class='badge ok'>{repo_status}</span>" if repo_url else f"<span class='badge danger'>{repo_status}</span>"

        return f"""
        <div class="card">
          <h2>Snapshots semanais</h2>
          <p class="small">Snapshots gerados automaticamente toda segunda-feira para todos os grupos.</p>
          <p class="small">Repositório de backup remoto: {repo_badge}</p>
          <div style="margin-bottom:0.75rem">
            <form method="POST" action="/painel/snapshots/gerar" style="display:inline">
              <input type="hidden" name="csrf" value="{escape(self._csrf_token() or '')}">
              <button class="btn primary" type="submit">Gerar snapshot agora</button>
            </form>
          </div>
          <h3>Arquivos disponíveis ({len(arquivos)})</h3>
          {_table(["Arquivo", "Chat ID", "Semana", "Participantes", "Pontos", "Ação"], arquivos, total=len(arquivos)) if arquivos else '<p class="small">Nenhum snapshot ainda.</p>'}
        </div>
        <div class="card">
          <h2>Log de snapshots (últimos 20)</h2>
          {_table(["ID", "Chat ID", "Semana", "Arquivo", "Registros", "Upload remoto", "Criado em", "Enviado em"], log_rows, total=len(log_rows)) if log_rows else '<p class="small">Nenhum log ainda.</p>'}
        </div>"""

    def _snapshot_download(self, qs) -> None:
        file_name = qs.get("file", [None])[0]
        if not file_name:
            self._send_html(400, _page("Erro", "<p>Arquivo não informado.</p>"))
            return
        if "/" in file_name or "\\" in file_name or ".." in file_name:
            self._send_html(400, _page("Erro", "<p>Nome de arquivo inválido.</p>"))
            return
        SNAPSHOT_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "snapshots"
        file_path = SNAPSHOT_DIR / file_name
        if not file_path.exists():
            self._send_html(404, _page("Não encontrado", "<p>Snapshot não encontrado.</p>"))
            return
        try:
            data = file_path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Content-Disposition", f'attachment; filename="{file_name}"')
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _snapshots_gerar(self, body_params) -> None:
        from bot.modules.ranking.storage import week_start_for
        from run import _gerar_snapshot
        import time
        n = _gerar_snapshot(self.app)
        storage = self.app.storage
        try:
            with storage.transaction() as c:
                c.execute(
                    "INSERT INTO audit_log (actor_id, action, params, result, created_at) VALUES (?, ?, ?, ?, ?)",
                    (None, "snapshot_manual", json.dumps({"gerados": n}), f"{n} snapshots gerados manualmente", time.time()),
                )
        except Exception:
            pass
        self._send_html(200, _page("Snapshot", f"<p>{n} snapshot(s) gerado(s) com sucesso.</p><p><a href='/painel/snapshots'>Voltar para snapshots</a></p>", "snapshots"))

    def _config_html(self, qs, is_owner: bool) -> str:
        storage = self.app.storage
        rows = storage.fetchall("SELECT key, value, scope, version FROM web_config ORDER BY key")
        data = [[r["key"], r["value"], r["scope"], r["version"]] for r in rows]
        csrf = self._csrf_token() or ""
        owner_disabled = "" if is_owner else "disabled"
        return f"""
        <div class="card">
          <h2>Configurações operacionais</h2>
          <p class="small">Alterações são validadas e auditadas. Algumas exigem reinicialização.</p>
          {_table(["Chave", "Valor", "Escopo", "Versão"], data, total=len(data))}
        </div>
        <div class="card">
          <h2>Editar configuração</h2>
          <form method="POST" action="/painel/config/salvar">
            <input type="hidden" name="csrf" value="{escape(csrf)}">
            <div class="form-group">
              <label>Chave</label>
              <input name="key" type="text" required>
            </div>
            <div class="form-group">
              <label>Valor</label>
              <input name="value" type="text" required>
            </div>
            <div class="form-group">
              <label>Escopo</label>
              <select name="scope"><option>global</option><option>chat</option></select>
            </div>
            <button class="btn primary" type="submit" {owner_disabled}>Salvar</button>
          </form>
          {_alert("info", "Somente o owner pode alterar configurações.") if not is_owner else ""}
        </div>"""

    # ---------------- ações ---------------- #
    def _exportar_gerar(self, qs) -> None:
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length).decode("utf-8")
        params = parse_qs(body)
        chat_id = int(params.get("chat_id", [0])[0])
        from bot.modules.ranking.storage import week_start_for
        ws = week_start_for(int(time.time()), self.app.config.get("TZ", "America/Sao_Paulo"))
        from bot.modules.ranking.commands import _top10
        top = _top10(self.app.storage, chat_id, ws)
        import json as _json
        json_dir = Path(self.app.config.get("JSON_DIR", "data/json"))
        json_dir.mkdir(parents=True, exist_ok=True)
        snapshot = {
            "schema_version": 1,
            "rules_version": "1.0.0",
            "generated_at": time.time(),
            "week_start": ws,
            "chat_id": chat_id,
            "top10": top,
        }
        tmp = json_dir / f"snapshot_{chat_id}_{ws}.json.tmp"
        final = json_dir / f"snapshot_{chat_id}_{ws}.json"
        tmp.write_text(_json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(final)
        self._redirect("/painel/exportar")

    def _exportar_importar(self) -> None:
        import json as _json
        content_type = self.headers.get("Content-Type", "")
        if not content_type.startswith("multipart/form-data"):
            self._send_html(400, _page("Erro", _alert("error", "Formato de requisicao invalido.")))
            return
        boundary = content_type.split("boundary=")[-1].strip()
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length)
        sep = b"--" + boundary.encode()
        parts = raw.split(sep)
        file_data = None
        file_name = None
        CRLF = b"\r\n"
        for part in parts:
            if b"Content-Disposition" not in part:
                continue
            if b'name="backup_file"' not in part:
                continue
            header, _, body = part.partition(CRLF + CRLF)
            body = body.rstrip(CRLF + b"--")
            for line in header.split(CRLF):
                if b'filename="' in line:
                    s = line.index(b'filename="') + 10
                    e = line.index(b'"', s)
                    file_name = line[s:e].decode("utf-8", errors="replace")
            file_data = body
        if not file_data or not file_name:
            self._send_html(400, _page("Erro", _alert("error", "Nenhum arquivo enviado.")))
            return
        try:
            snapshot = _json.loads(file_data.decode("utf-8"))
        except Exception as e:
            self._send_html(400, _page("Erro", _alert("error", f"Arquivo JSON invalido: {e}")))
            return
        if "top10" not in snapshot or "week_start" not in snapshot:
            self._send_html(400, _page("Erro", _alert("error", "Estrutura de backup invalida.")))
            return
        chat_id = snapshot.get("chat_id", 0)
        ws = snapshot.get("week_start", "")
        storage = self.app.storage
        imported = 0
        with storage.transaction() as c:
            for entry in snapshot["top10"]:
                uid = entry.get("user_id")
                pts = entry.get("points", 0)
                if not uid:
                    continue
                c.execute(
                    "INSERT OR IGNORE INTO ranking_messages (chat_id, message_id, user_id, username, first_name, text, is_reply, reply_to_user_id, is_forward, has_video, has_link, date_unix, received_at, processed) VALUES (?, 0, ?, ?, '', '', 0, NULL, 0, 0, 0, 0, ?, 1)",
                    (chat_id, uid, entry.get("username", ""), entry.get("first_name", ""), time.time()),
                )
                c.execute(
                    "INSERT INTO ranking_points (chat_id, user_id, message_id, week_start, points, reason, created_at) VALUES (?, ?, 0, ?, ?, 'importado_backup', ?)",
                    (chat_id, uid, ws, pts, time.time()),
                )
                imported += 1
        self._redirect(f"/painel/exportar?chat_id={chat_id}&imported={imported}")
        try:
            with storage.transaction() as c:
                c.execute(
                    "INSERT INTO audit_log (actor_id, action, params, result, created_at) VALUES (?, ?, ?, ?, ?)",
                    (int(self._current_user()) if self._current_user() and self._current_user().isdigit() else None, "import_backup", _json.dumps({"chat_id": chat_id, "week_start": ws, "imported": imported}), f"{imported} registros importados", time.time()),
                )
        except Exception:
            pass

    def _auditoria_limpar(self) -> None:
        storage = self.app.storage
        with storage.transaction() as c:
            c.execute("DELETE FROM audit_log")
        self._redirect("/painel/auditoria")

    def _sessao_encerrar(self, qs) -> None:
        self.send_response(302)
        self.send_header("Location", "/painel/login")
        self.send_header("Set-Cookie", "session=; Path=/painel; Max-Age=0")
        self.end_headers()

    def _config_salvar(self, qs, is_owner: bool) -> None:
        if not is_owner:
            self._send_html(403, _page("Sem permissão", _alert("error", "Apenas o owner pode alterar configurações.")))
            return
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length).decode("utf-8")
        params = parse_qs(body)
        key = params.get("key", [""])[0]
        value = params.get("value", [""])[0]
        scope = params.get("scope", ["global"])[0]
        with self.app.storage.transaction() as c:
            c.execute(
                "INSERT OR REPLACE INTO web_config (key, value, scope, updated_by, updated_at, version) VALUES (?, ?, ?, ?, ?, 1)",
                (key, value, scope, int(self._current_user()) if self._current_user() and self._current_user().isdigit() else None, time.time()),
            )
        self._redirect("/painel/config")

    def _config_resetar(self, qs, is_owner: bool) -> None:
        self._redirect("/painel/config")


def start_panel(app: RankingApp, host: str, port: int, secret: str) -> ThreadingHTTPServer:
    PanelHandler.app = app
    last_err = None
    for p in range(port, port + 20):
        try:
            server = ThreadingHTTPServer((host, p), PanelHandler)
            print(f"[web] painel administrativo em http://{host}:{p}/painel/ (somente localhost)")
            return server
        except OSError as e:
            last_err = e
            continue
    raise last_err
