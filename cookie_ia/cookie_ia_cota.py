"""Cota por usuário da Cookie IA.

Cada visitante entra com login ANÔNIMO do Firebase (feito no navegador) e manda o ID token
em cada pedido. Aqui o servidor:
  1) confere a assinatura do token (chaves públicas do Google) e descobre o uid;
  2) conta quantas mensagens esse uid já usou (SQLite, no COOKIE_DATA_DIR);
  3) bloqueia quando passa do limite.

Variáveis de ambiente (todas opcionais):
  FIREBASE_PROJECT_ID   padrão: cookiescript-bf257
  COTA_MENSAGENS        mensagens por janela, por usuário (padrão 20; 0 = sem limite)
  COTA_JANELA_HORAS     de quanto em quanto tempo a cota renova (padrão 24; 0 = nunca renova, cota única)
  COTA_EXIGIR_LOGIN     1 = sem token válido não conversa (padrão); 0 = deixa passar sem contar
"""
import json
import os
import re
import sqlite3
import threading
import time
import urllib.request
from pathlib import Path

CERTS_URL = "https://www.googleapis.com/robot/v1/metadata/x509/securetoken@system.gserviceaccount.com"

_lock = threading.RLock()
_certs_cache = {"dados": None, "ate": 0.0}
_db_pronto = None  # caminho do banco já inicializado


class ErroToken(Exception):
    pass


def _agora():
    return time.time()


# ------------------------------------------------------------------ config ----
def _projeto():
    return os.environ.get("FIREBASE_PROJECT_ID", "cookiescript-bf257").strip()


def _limite():
    try:
        return max(0, int(os.environ.get("COTA_MENSAGENS", "20")))
    except ValueError:
        return 20


def _janela_s():
    try:
        return max(0.0, float(os.environ.get("COTA_JANELA_HORAS", "24"))) * 3600
    except ValueError:
        return 24 * 3600


def _leeway_s():
    """Tolerância de relógio (s) ao conferir iat/exp. Relógio do servidor fora de hora faz o Firebase
    parecer 'inválido'. Padrão 300 s; configure com COTA_LEEWAY_S."""
    try:
        return max(0, int(os.environ.get("COTA_LEEWAY_S", "300")))
    except ValueError:
        return 300


def _exigir_login():
    return os.environ.get("COTA_EXIGIR_LOGIN", "1").strip() != "0"


def _db_path():
    try:
        from memory_store import DATA_DIR  # mesma pasta de dados do resto do app
        base = Path(DATA_DIR)
    except Exception:
        base = Path(os.environ.get("COOKIE_DATA_DIR", "data"))
        base.mkdir(parents=True, exist_ok=True)
    return base / "cookie_cota.db"


def _conn():
    global _db_pronto
    caminho = _db_path()
    c = sqlite3.connect(str(caminho), timeout=30, isolation_level=None)  # transações manuais
    if _db_pronto != caminho:
        c.execute("CREATE TABLE IF NOT EXISTS cota (uid TEXT PRIMARY KEY, usadas INTEGER NOT NULL, inicio REAL NOT NULL)")
        _db_pronto = caminho
    return c


# ------------------------------------------------------------ verificação ----
def _certificados(forcar=False):
    with _lock:
        if not forcar and _certs_cache["dados"] and time.time() < _certs_cache["ate"]:
            return _certs_cache["dados"]
    req = urllib.request.Request(CERTS_URL, headers={"User-Agent": "cookie-ia"})
    with urllib.request.urlopen(req, timeout=10) as r:
        dados = json.loads(r.read().decode("utf-8"))
        cc = r.headers.get("Cache-Control", "")
    m = re.search(r"max-age=(\d+)", cc)
    ttl = int(m.group(1)) if m else 3600
    with _lock:
        _certs_cache["dados"], _certs_cache["ate"] = dados, time.time() + ttl
    return dados


def verificar_token(token):
    """Devolve o uid do Firebase se o ID token for válido; senão levanta ErroToken."""
    if not token or not isinstance(token, str) or token.count(".") != 2:
        raise ErroToken("Faltou entrar. Recarregue a página para continuar.")
    try:
        import jwt
        from cryptography import x509
    except ImportError:
        raise ErroToken("Servidor sem PyJWT/cryptography. Rode: pip install \"PyJWT[crypto]\"")
    try:
        cab = jwt.get_unverified_header(token)
        if cab.get("alg") != "RS256" or not cab.get("kid"):
            print(f"[cota] cabeçalho do token inesperado: alg={cab.get('alg')} kid={'sim' if cab.get('kid') else 'não'}")
            raise ErroToken("Sessão inválida. Recarregue a página.")
        certs = _certificados()
        if cab["kid"] not in certs:
            certs = _certificados(forcar=True)  # o Google troca as chaves de tempos em tempos
        if cab["kid"] not in certs:
            print("[cota] chave (kid) do token não existe nos certificados do Google")
            raise ErroToken("Sessão inválida. Recarregue a página.")
        chave = x509.load_pem_x509_certificate(certs[cab["kid"]].encode("utf-8")).public_key()
        dados = jwt.decode(
            token, chave, algorithms=["RS256"],
            audience=_projeto(), issuer="https://securetoken.google.com/" + _projeto(),
            leeway=_leeway_s(), options={"require": ["exp", "iat", "sub"]},
        )
    except ErroToken:
        raise
    except jwt.ExpiredSignatureError:
        print("[cota] token expirado")
        raise ErroToken("Sua sessão expirou. Recarregue a página.")
    except jwt.PyJWTError as e:
        # Motivo real no console do servidor (ex.: relógio fora de hora, projeto Firebase diferente)
        print(f"[cota] token recusado: {type(e).__name__}: {e} (projeto esperado: {_projeto()})")
        raise ErroToken("Sessão inválida. Recarregue a página.")
    except (OSError, ValueError) as e:
        print(f"[cota] falha ao validar token: {type(e).__name__}: {e}")
        raise ErroToken("Não consegui validar sua sessão agora. Tente de novo em instantes.")
    uid = dados.get("sub")
    if not uid or not isinstance(uid, str) or len(uid) > 128:
        raise ErroToken("Sessão inválida. Recarregue a página.")
    return uid


# ------------------------------------------------------------------- cota ----
def _estado(usadas, inicio, limite, janela):
    reseta = (inicio + janela) if janela > 0 else None
    return {
        "limite": limite, "usadas": usadas, "restantes": max(0, limite - usadas),
        "reseta_em": reseta, "renova": janela > 0,
    }


def _mensagem_fim(info):
    if info["reseta_em"]:
        seg = max(0, int(info["reseta_em"] - _agora()))
        h, m = seg // 3600, (seg % 3600) // 60
        quando = (f"{h}h{m:02d}min" if h else f"{max(1, m)} min")
        return f"Você usou as {info['limite']} mensagens da sua cota. Ela renova em {quando}."
    return f"Você usou as {info['limite']} mensagens da sua cota."


def _ler(c, uid, limite, janela, agora):
    """Lê (e renova, se a janela venceu) a linha do uid. Chamar dentro de uma transação."""
    row = c.execute("SELECT usadas, inicio FROM cota WHERE uid=?", (uid,)).fetchone()
    if row is None:
        return 0, agora
    usadas, inicio = row
    if janela > 0 and agora >= inicio + janela:
        return 0, agora
    return usadas, inicio


def consumir(token):
    """Confere o token e gasta 1 mensagem. Nunca levanta erro: devolve um dict.
    ok=True  -> pode responder (chaves: uid, limite, usadas, restantes, reseta_em, renova)
    ok=False -> motivo 'auth' (token ruim) ou 'cota' (acabou), com 'erro' pronto para mostrar."""
    limite, janela = _limite(), _janela_s()
    try:
        uid = verificar_token(token)
    except ErroToken as e:
        if not _exigir_login():
            return {"ok": True, "uid": None, "limite": limite, "usadas": 0, "restantes": limite,
                    "reseta_em": None, "renova": janela > 0}
        return {"ok": False, "motivo": "auth", "erro": str(e)}
    if limite == 0:
        return {"ok": True, "uid": uid, "limite": 0, "usadas": 0, "restantes": None, "reseta_em": None, "renova": False}
    with _lock:
        c = _conn()
        try:
            c.execute("BEGIN IMMEDIATE")
            agora = _agora()
            usadas, inicio = _ler(c, uid, limite, janela, agora)
            if usadas >= limite:
                c.execute("ROLLBACK")
                info = _estado(usadas, inicio, limite, janela)
                return {"ok": False, "motivo": "cota", "erro": _mensagem_fim(info), **info}
            c.execute("INSERT INTO cota(uid, usadas, inicio) VALUES(?,?,?) "
                      "ON CONFLICT(uid) DO UPDATE SET usadas=excluded.usadas, inicio=excluded.inicio",
                      (uid, usadas + 1, inicio))
            c.execute("COMMIT")
            return {"ok": True, "uid": uid, **_estado(usadas + 1, inicio, limite, janela)}
        except Exception:
            try:
                c.execute("ROLLBACK")
            except Exception:
                pass
            raise
        finally:
            c.close()


def devolver(uid):
    """Estorna 1 mensagem (use quando a IA falhou: o usuário não paga por erro do servidor)."""
    if not uid or _limite() == 0:
        return
    with _lock:
        c = _conn()
        try:
            c.execute("UPDATE cota SET usadas = MAX(0, usadas - 1) WHERE uid=?", (uid,))
        finally:
            c.close()


def status(token):
    """Consulta a cota sem gastar. Mesmo formato de consumir()."""
    limite, janela = _limite(), _janela_s()
    try:
        uid = verificar_token(token)
    except ErroToken as e:
        return {"ok": False, "motivo": "auth", "erro": str(e)}
    if limite == 0:
        return {"ok": True, "limite": 0, "usadas": 0, "restantes": None, "reseta_em": None, "renova": False}
    with _lock:
        c = _conn()
        try:
            usadas, inicio = _ler(c, uid, limite, janela, _agora())
        finally:
            c.close()
    return {"ok": True, **_estado(usadas, inicio, limite, janela)}


def publico(info):
    """Versão da resposta que pode ir para o navegador (sem uid)."""
    return {k: v for k, v in (info or {}).items() if k != "uid"}
