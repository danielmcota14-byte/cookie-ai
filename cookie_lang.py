# -*- coding: utf-8 -*-
"""
CookieScript - núcleo único.

Um arquivo, um parser, uma estrutura:

    app "Demo" porta 3000
    kernel brilho(x) = seno(x * 6.28) ** 2 + raiz(x) * 0.5     # compute (vira 1 kernel fundido)
    dados = lin(0, 1, 10_000_000)                              # fica na GPU
    rota GET /api/media { retorna {"media": media(brilho(dados))} }   # backend
    tela "/" { titulo "Demo"  botao "Calcular" -> /api/media }        # frontend

Compila tudo para Python direto (sem IA, sem tradução), então o resultado é determinístico.
A conta pesada vai pelo motor de tensores (cookie_tensor.py).
"""
import html as _html, importlib, json, keyword, math, os, re, sys, threading, time, webbrowser
from collections import namedtuple
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import cookie_tensor as tz


class CookieErro(Exception):
    def __init__(s, linha, msg): super().__init__(msg); s.linha, s.msg = linha, msg
    def __str__(s): return f"linha {s.linha}: {s.msg}" if s.linha else s.msg


# ----------------------------------------------------------------------- lexer ----
Tk = namedtuple("Tk", "t v l raw")           # tipo, valor canônico, linha, texto original
HARD = {"se", "senao", "para", "em", "enquanto", "fn", "retorna", "parar", "continuar", "tente", "pega",
        "usar", "como", "e", "ou", "nao", "verdadeiro", "falso", "nulo"}
ALIAS = {"if": "se", "else": "senao", "for": "para", "in": "em", "while": "enquanto", "function": "fn",
         "return": "retorna", "break": "parar", "continue": "continuar", "try": "tente", "catch": "pega",
         "and": "e", "or": "ou", "not": "nao", "true": "verdadeiro", "false": "falso", "null": "nulo"}
TOKEN = re.compile(r'''
    (?P<ws>[ \t\r]+) | (?P<com>//[^\n]*|\#[^\n]*) | (?P<nl>\n)
  | (?P<num>\d[\d_]*(?:\.\d[\d_]*)?(?:[eE][+-]?\d+)?)
  | (?P<str>"(?:\\.|[^"\\\n])*")
  | (?P<id>[^\W\d]\w*)
  | (?P<op>\*\*|==|!=|<=|>=|->|\+=|-=|\*=|/=|[-+*/%<>=(){}\[\],.:;&|?!@~^$])
''', re.X)


def lex(src, l0=1):
    toks, i, linha, prof = [], 0, l0, 0
    while i < len(src):
        m = TOKEN.match(src, i)
        if not m: raise CookieErro(linha, f"caractere inesperado {src[i]!r}")
        k, txt, i = m.lastgroup, m.group(), m.end()
        if k in ("ws", "com"): continue
        if k == "nl":
            linha += 1
            if prof == 0: toks.append(Tk("nl", "\n", linha - 1, "\n"))
            continue
        if k == "id":
            v = ALIAS.get(txt, txt)
            if v in HARD: toks.append(Tk("kw", v, linha, txt))
            else:  # nomes que colidem com Python ganham '_' no fim
                reservado = keyword.iskeyword(txt) or txt in ("None", "True", "False")
                toks.append(Tk("id", txt + "_" if reservado else txt, linha, txt))
            continue
        if k == "op":
            if txt in ("(", "["): prof += 1
            elif txt in (")", "]"): prof = max(0, prof - 1)
        toks.append(Tk(k, txt, linha, txt))
    toks.append(Tk("eof", "", linha, ""))
    return toks


_ESC = {"n": "\n", "t": "\t", '"': '"', "\\": "\\", "$": "$"}
def _unesc(s): return re.sub(r"\\(.)", lambda m: _ESC.get(m.group(1), "\\" + m.group(1)), s)


# ---------------------------------------------------------------------- parser ----
BIN = {"ou": (1, "or"), "e": (2, "and"), "|": (4, "|"), "&": (5, "&"), "==": (6, "=="), "!=": (6, "!="),
       "<": (6, "<"), ">": (6, ">"), "<=": (6, "<="), ">=": (6, ">="), "em": (6, "in"),
       "+": (7, "+"), "-": (7, "-"), "*": (8, "*"), "/": (8, "/"), "%": (8, "%"), "**": (10, "**")}
UI_JS = """const q=()=>Object.fromEntries([...document.querySelectorAll('input[id]')].map(i=>[i.id,i.value]));
async function chamar(m,p){const o=document.getElementById('saida');o.textContent='...';const d=q();
const u=m==='GET'?p+(p.includes('?')?'&':'?')+new URLSearchParams(d):p;
const r=await fetch(u,m==='GET'?{}:{method:m,headers:{'Content-Type':'application/json'},body:JSON.stringify(d)});
const t=await r.json();o.textContent=JSON.stringify(t,null,2)+'\\n\\n'+(r.headers.get('X-Cookie-Ms')||'?')+' ms no servidor'}"""
UI_CSS = ("body{font:16px system-ui;max-width:720px;margin:2rem auto;padding:0 1rem;background:#fffaf2;color:#2b1d12}"
          "h1{color:#b5651d}input,button{font:inherit;padding:.5rem .8rem;margin:.25rem .25rem .25rem 0;border:1px solid #d9b98f;border-radius:8px}"
          "button{background:#b5651d;color:#fff;cursor:pointer}pre{background:#2b1d12;color:#ffe9c9;padding:1rem;border-radius:8px;overflow:auto}"
          "@media(prefers-color-scheme:dark){body{background:#1d140d;color:#f3e3cf}input{background:#2b1d12;color:inherit}}")


class Parser:
    def __init__(s, toks):
        s.t, s.i = toks, 0
        s.globais, s.atrib, s.pend, s.cfg_n, s.nph = set(), None, [], 0, 0

    # -- utilidades
    def pk(s, k=0): return s.t[min(s.i + k, len(s.t) - 1)]
    def nx(s):
        tk = s.t[s.i]
        if tk.t != "eof": s.i += 1
        return tk
    def eh(s, v, k=0):
        tk = s.pk(k)
        return tk.t in ("op", "kw") and tk.v == v
    def come(s, v):
        if s.eh(v): s.i += 1; return True
        return False
    def soft(s, v, k=0): return s.pk(k).t == "id" and s.pk(k).v == v
    def erro(s, msg, tk=None): raise CookieErro((tk or s.pk()).l, msg)
    def exige(s, v):
        if not s.come(v): s.erro(f"esperava '{v}' mas achei '{s.pk().raw or 'fim do arquivo'}'")
    def nls(s):
        while s.pk().t == "nl" or s.eh(";"): s.i += 1
    def nome(s):
        tk = s.nx()
        if tk.t != "id": s.erro(f"esperava um nome mas achei '{tk.raw}'", tk)
        return tk.v

    # -- expressões
    def expr(s, minp=0):
        esq = s.unario()
        while True:
            tk = s.pk()
            if tk.t not in ("op", "kw") or tk.v not in BIN: break
            p, py = BIN[tk.v]
            if p < minp: break
            s.nx()
            dir = s.expr(p if tk.v == "**" else p + 1)
            esq = f"({esq} {py} {dir})"
        return esq

    def unario(s):
        if s.come("-"): return f"(-{s.expr(9)})"
        if s.come("+"): return s.expr(9)
        if s.come("nao"): return f"(not {s.expr(3)})"
        return s.posfixo(s.primario())

    def posfixo(s, e):
        while True:
            if s.come("("):
                args = []
                while not s.eh(")"):
                    if s.pk().t == "id" and s.eh("=", 1): k = s.nome(); s.nx(); args.append(f"{k}={s.expr()}")
                    else: args.append(s.expr())
                    if not s.come(","): break
                s.exige(")"); e = f"{e}({', '.join(args)})"
            elif s.come("["):
                a = "" if s.eh(":") else s.expr()
                if s.come(":"):
                    b = "" if s.eh("]") else s.expr(); e = f"{e}[{a}:{b}]"
                else: e = f"{e}[{a}]"
                s.exige("]")
            elif s.come("."):
                tk = s.nx(); e = f"{e}.{tk.v if tk.t == 'id' else tk.raw}"
            else: return e

    def primario(s):
        tk = s.nx()
        if tk.t == "num": return repr(float(tk.v.replace("_", ""))) if re.search(r"[.eE]", tk.v) else tk.v.replace("_", "")
        if tk.t == "str": return s.texto(tk.v[1:-1], tk.l)
        if tk.t == "id": return tk.v
        if tk.v == "verdadeiro": return "True"
        if tk.v == "falso": return "False"
        if tk.v == "nulo": return "None"
        if tk.v == "(":
            e = s.expr(); s.exige(")"); return f"({e})"
        if tk.v == "[":
            it = []
            while not s.eh("]"):
                it.append(s.expr())
                if not s.come(","): break
            s.exige("]"); return f"[{', '.join(it)}]"
        if tk.v == "{":
            it = []; s.nls()
            while not s.eh("}"):
                k = s.expr(); s.exige(":"); s.nls(); it.append(f"{k}: {s.expr()}"); s.nls()
                if not s.come(","): break
                s.nls()
            s.nls(); s.exige("}"); return "{" + ", ".join(it) + "}"
        s.erro(f"não entendi '{tk.raw or 'fim do arquivo'}' aqui", tk)

    def texto(s, raw, linha):
        """String com interpolação: "olá ${nome}"."""
        partes, lit, i = [], "", 0
        while i < len(raw):
            if raw[i] == "\\": lit += raw[i:i + 2]; i += 2
            elif raw.startswith("${", i):
                j, d = i + 2, 1
                while j < len(raw) and d:
                    d += (raw[j] == "{") - (raw[j] == "}"); j += 1
                if d: raise CookieErro(linha, "'${' sem '}' na string")
                if lit: partes.append(repr(_unesc(lit))); lit = ""
                partes.append(f"_s({Parser(lex(raw[i + 2:j - 1], linha)).expr()})"); i = j
            else: lit += raw[i]; i += 1
        if lit or not partes: partes.append(repr(_unesc(lit)))
        return partes[0] if len(partes) == 1 else "(" + " + ".join(partes) + ")"

    # -- comandos
    def fim_cmd(s):
        if s.pk().t in ("nl", "eof") or s.eh(";") or s.eh("}"): return
        s.erro(f"sobrou '{s.pk().raw}' depois do comando")

    def bloco(s):
        s.exige("{"); out = []
        while True:
            s.nls()
            if s.come("}"): return out
            if s.pk().t == "eof": s.erro("faltou fechar '}'")
            out += s.cmd()

    def ind(s, linhas): return [("    " + c, l) for c, l in linhas] or [("    pass", 0)]

    def define(s, nome):
        (s.atrib if s.atrib is not None else s.globais).add(nome)

    def corpo_fn(s, params):
        """Corpo de função/rota. Devolve um marcador (trocado depois por 'global ...') + o corpo."""
        s.nph += 1; ph = f"@@{s.nph}"
        ext, s.atrib = s.atrib, set()
        corpo = s.bloco()
        s.pend.append((ph, s.atrib, set(params), not corpo)); s.atrib = ext
        return [(ph, 0)] + corpo

    def params(s):
        s.exige("("); nomes, txt = [], []
        while not s.eh(")"):
            n = s.nome(); nomes.append(n)
            txt.append(f"{n}={s.expr()}" if s.come("=") else n)
            if not s.come(","): break
        s.exige(")")
        return nomes, ", ".join(txt)

    def cmd(s):
        tk = s.pk(); l = tk.l; v = tk.v
        if tk.t == "kw":
            if v == "se": return s.cmd_se()
            if v == "para":
                s.nx(); var = s.nome(); s.define(var); s.exige("em"); it = s.expr()
                return [(f"for {var} in {it}:", l)] + s.ind(s.bloco())
            if v == "enquanto":
                s.nx(); c = s.expr(); return [(f"while {c}:", l)] + s.ind(s.bloco())
            if v == "fn":
                s.nx(); n = s.nome(); s.define(n); ps, txt = s.params()
                return [(f"def {n}({txt}):", l)] + s.ind(s.corpo_fn(ps))
            if v == "retorna":
                s.nx(); e = "" if s.pk().t in ("nl", "eof") or s.eh("}") or s.eh(";") else " " + s.expr()
                s.fim_cmd(); return [(f"return{e}", l)]
            if v in ("parar", "continuar"):
                s.nx(); s.fim_cmd(); return [("break" if v == "parar" else "continue", l)]
            if v == "tente":
                s.nx(); a = s.bloco(); s.nls(); s.exige("pega"); n = s.nome() if s.pk().t == "id" else "_erro"; s.define(n)
                return [("try:", l)] + s.ind(a) + [(f"except Exception as {n}:", l)] + s.ind(s.bloco())
            if v == "usar":
                s.nx(); m = s.nx()
                if m.t != "str": s.erro("usar espera o nome do módulo entre aspas", m)
                alias = m.v[1:-1].split(".")[-1]
                if s.come("como"): alias = s.nome()
                s.define(alias); s.fim_cmd(); return [(f"{alias} = _usar({m.v})", l)]
        elif tk.t == "id":   # palavras "macias": só valem no começo do comando e com o formato certo
            n1 = s.pk(1)
            if v == "app" and n1.t == "str":
                s.nx(); s.nx(); out = [(f"_cfg(nome={s.texto(n1.v[1:-1], l)})", l)]
                if s.soft("porta") and s.pk(1).t == "num": return out + s.cmd()
                s.fim_cmd(); return out
            if v == "porta" and n1.t == "num": s.nx(); s.nx(); s.fim_cmd(); return [(f"_cfg(porta={n1.v})", l)]
            if v == "kernel" and n1.t == "id": return s.cmd_kernel()
            if v == "rota" and n1.t == "id": return s.cmd_rota()
            if v == "tela" and n1.t == "str": return s.cmd_tela()
        e = s.expr()
        if s.eh("=") or any(s.eh(o) for o in ("+=", "-=", "*=", "/=")):
            op = s.nx().v
            if not re.fullmatch(r"[^\W\d]\w*|.+(\]|\.\w+)", e) or e.startswith("("): s.erro("do lado esquerdo do '=' precisa ter um nome, índice ou campo", tk)
            if re.fullmatch(r"[^\W\d]\w*", e): s.define(e)
            r = f"{e} {op} {s.expr()}"; s.fim_cmd(); return [(r, l)]
        s.fim_cmd(); return [(e, l)]

    def cmd_se(s):
        l = s.nx().l; c = s.expr(); out = [(f"if {c}:", l)] + s.ind(s.bloco())
        while True:
            j = s.i; s.nls()
            if s.eh("senao"):
                s.nx()
                if s.eh("se"): l = s.nx().l; out += [(f"elif {s.expr()}:", l)] + s.ind(s.bloco())
                else: out += [("else:", l)] + s.ind(s.bloco()); return out
            else: s.i = j; return out

    def cmd_kernel(s):
        l = s.nx().l; n = s.nome(); s.define(n); ps, txt = s.params(); s.exige("=")
        e = s.expr(); s.fim_cmd()
        return [(f"def {n}({txt}):", l), (f"    return {e}", l)]

    def cmd_rota(s):
        l = s.nx().l; m = s.nome().upper()
        if s.pk().t == "str": p = s.nx().v[1:-1]
        else:
            p = ""
            while not s.eh("{"):
                if s.pk().t in ("nl", "eof"): s.erro("faltou o '{' da rota")
                p += s.nx().raw
        s.cfg_n += 1; fn = f"_rota_{s.cfg_n}"
        return [(f"@_rota({m!r}, {p!r})", l), (f"def {fn}(q):", l)] + s.ind(s.corpo_fn(["q"]))

    def cmd_tela(s):
        l = s.nx().l; path = s.nx().v[1:-1]; s.exige("{"); itens = []
        while True:
            s.nls()
            if s.come("}"): break
            tk = s.nx()
            if tk.t != "id": s.erro(f"na tela espero titulo/texto/entrada/botao/saida, achei '{tk.raw}'", tk)
            args = []
            while s.pk().t not in ("nl", "eof") and not s.eh("}"): args.append(s.nx())
            itens.append((tk.v, args, tk.l))
        return [(f"_tela({path!r}, {_pagina(path, itens)!r})", l)]


def _pagina(path, itens):
    h, esc, tem_saida = [], _html.escape, False
    for k, a, l in itens:
        forma = {"titulo": "uma string", "texto": "uma string", "entrada": "um nome e, opcionalmente, uma dica", "saida": "nada"}
        ok = {"titulo": len(a) == 1 and a[0].t == "str", "texto": len(a) == 1 and a[0].t == "str",
              "entrada": 1 <= len(a) <= 2 and a[0].t == "id" and (len(a) == 1 or a[1].t == "str"), "saida": not a}.get(k, True)
        if not ok: raise CookieErro(l, f"'{k}' espera {forma[k]} (um item por linha dentro da tela)")
        txt = next((x.v[1:-1] for x in a if x.t == "str"), "")
        if k in ("titulo", "texto"): h.append(f"<{'h1' if k == 'titulo' else 'p'}>{esc(_unesc(txt))}</{'h1' if k == 'titulo' else 'p'}>")
        elif k == "entrada":
            nome = next((x.v for x in a if x.t == "id"), None)
            if not nome: raise CookieErro(l, "entrada precisa de um nome: entrada nome \"dica\"")
            h.append(f'<input id="{esc(nome)}" placeholder="{esc(_unesc(txt))}">')
        elif k == "botao":
            ix = next((i for i, x in enumerate(a) if x.v == "->"), None)
            if ix is None: raise CookieErro(l, 'botao precisa de destino: botao "Rótulo" -> /api/algo')
            dest = a[ix + 1:]; m = "GET"
            if dest and dest[0].t == "id" and dest[0].v.upper() in ("GET", "POST", "PUT", "DELETE") and len(dest) > 1: m = dest[0].v.upper(); dest = dest[1:]
            h.append(f'<button onclick="chamar({m!r},{"".join(x.raw for x in dest)!r})">{esc(_unesc(txt))}</button>')
        elif k == "saida": h.append('<pre id="saida"></pre>'); tem_saida = True
        else: raise CookieErro(l, f"na tela não existe '{k}' (use titulo, texto, entrada, botao, saida)")
    if not tem_saida: h.append('<pre id="saida"></pre>')
    return (f'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<style>{UI_CSS}</style>{"".join(h)}<script>{UI_JS}</script>')


def compilar(src):
    """Cookie -> (código Python, mapa linha-python -> linha-cookie)."""
    p = Parser(lex(src)); linhas = []
    while True:
        p.nls()
        if p.pk().t == "eof": break
        linhas += p.cmd()
    glob = {}
    for ph, atrib, params, vazio in p.pend:
        nomes = sorted((atrib - params) & p.globais)
        glob[ph] = ("global " + ", ".join(nomes)) if nomes else ("pass" if vazio else None)
    cod, mapa = [], []
    for c, l in linhas:
        ind = len(c) - len(c.lstrip(" "))
        if c.strip() in glob:
            if glob[c.strip()] is None: continue
            c = " " * ind + glob[c.strip()]
        cod.append(c); mapa.append(l)
    return "\n".join(cod) + "\n", mapa


# --------------------------------------------------------------------- runtime ----
def _s(x):
    if x is True or x is False: return "verdadeiro" if x else "falso"
    if x is None: return "nulo"
    if isinstance(x, BaseException): return _traduzir(x)
    if isinstance(x, float) and x.is_integer() and abs(x) < 1e15: return str(int(x))
    if isinstance(x, tz.T): return repr(x) if x.n is not None else _s(float(x))
    return str(x)


def _usar(nome):
    try: return importlib.import_module(nome)
    except ImportError: raise CookieErro(0, f"módulo '{nome}' não encontrado (pip install {nome.split('.')[0]})")


def _http(url, metodo="GET", dados=None, headers=None):
    import urllib.request
    corpo = None if dados is None else (dados if isinstance(dados, bytes) else json.dumps(dados).encode())
    rq = urllib.request.Request(url, corpo, headers or ({"Content-Type": "application/json"} if dados is not None else {}), method=metodo)
    with urllib.request.urlopen(rq, timeout=30) as r:
        t = r.read().decode("utf-8", "replace")
    try: return json.loads(t)
    except ValueError: return t


def _erro(msg): raise RuntimeError(msg)


def _escrever(p, t):
    with open(p, "w", encoding="utf-8") as f: f.write(_s(t))
    return p


def _ler(p):
    with open(p, encoding="utf-8") as f: return f.read()


class Q(dict):
    """Parâmetros da requisição: q.f e q["f"] valem; campo ausente é nulo (None)."""
    __getattr__ = dict.get


class Estado:
    def __init__(s): s.rotas, s.telas, s.cfg = [], {}, {"nome": "CookieApp", "porta": 3000}


def _ambiente(est):
    def rota(m, p):
        pad = re.compile("^" + re.sub(r":(\w+)", r"(?P<\1>[^/]+)", p) + "$")
        def dec(f): est.rotas.append((m, pad, f)); return f
        return dec
    env = {n: getattr(tz, n) for n in ("lin", "zeros", "ones", "sequencia", "aleatorio", "vetor", "seno", "cosseno", "tangente",
                                        "tanh", "raiz", "exp", "log", "piso", "teto", "quadrado", "absoluto", "maior", "menor",
                                        "onde", "soma", "media", "maximo", "minimo", "fixa", "tamanho", "amostra", "lista")}
    env.update(pi=math.pi, mostra=lambda *a: print(" ".join(_s(x) for x in a), flush=True), intervalo=range,
               texto=_s, inteiro=int, decimal=float, json=json.dumps, de_json=json.loads, agora=time.time,
               dorme=time.sleep, ler=_ler, escrever=_escrever, http=_http, erro=_erro, info=tz.info, tipo=lambda x: type(x).__name__,
               _s=_s, _usar=_usar, _rota=rota, _tela=lambda p, h: est.telas.__setitem__(p, h), _cfg=lambda **k: est.cfg.update(k),
               __builtins__=__builtins__)
    return env


def _auto(v):
    for f in (int, float):
        try: return f(v)
        except ValueError: pass
    return v


def _jd(o):
    if isinstance(o, tz.T): return tz.resumo(o)
    if hasattr(o, "item"): return o.item()
    return str(o)


def criar_servidor(est, host="127.0.0.1", porta=None):
    trava = threading.Lock()        # um pedido por vez no dispositivo: GPU não é thread-safe por padrão

    class H(BaseHTTPRequestHandler):
        def log_message(s, *a): pass

        def resp(s, cod, corpo, tipo="application/json", ms=None):
            b = corpo.encode() if isinstance(corpo, str) else corpo
            s.send_response(cod); s.send_header("Content-Type", tipo + "; charset=utf-8"); s.send_header("Content-Length", str(len(b)))
            s.send_header("Cache-Control", "no-store")
            if ms is not None: s.send_header("X-Cookie-Ms", f"{ms:.1f}")
            s.end_headers(); s.wfile.write(b)

        def tratar(s, metodo):
            u = urlparse(s.path)
            if metodo == "GET" and u.path in est.telas: return s.resp(200, est.telas[u.path], "text/html")
            for m, pad, f in est.rotas:
                mt = pad.match(u.path)
                if m != metodo or not mt: continue
                q = Q({k: _auto(v[-1]) for k, v in parse_qs(u.query).items()})
                q.update({k: _auto(v) for k, v in mt.groupdict().items()})
                n = int(s.headers.get("Content-Length") or 0)
                if n:
                    try:
                        corpo = json.loads(s.rfile.read(n) or b"{}")
                        if isinstance(corpo, dict): q.update(corpo)
                    except ValueError: return s.resp(400, '{"erro": "corpo não é JSON"}')
                t0 = time.perf_counter()
                try:
                    with trava:
                        r = f(q)
                        out = json.dumps(r, default=_jd, ensure_ascii=False)     # materializa dentro da trava
                    return s.resp(200, out, ms=(time.perf_counter() - t0) * 1000)
                except Exception as e:
                    return s.resp(500, json.dumps({"erro": _traduzir(e), "linha": _linha(e, est)}, ensure_ascii=False))
            s.resp(404, '{"erro": "rota não encontrada"}')

        def do_GET(s): s.tratar("GET")
        def do_POST(s): s.tratar("POST")
        def do_PUT(s): s.tratar("PUT")
        def do_DELETE(s): s.tratar("DELETE")

    return ThreadingHTTPServer((host, porta if porta is not None else est.cfg["porta"]), H)


# ----------------------------------------------------------------- execução ----
def _traduzir(e):
    m = str(e)
    if isinstance(e, NameError): return re.sub(r"name '(\w+)' is not defined", r"'\1' não existe (variável ou função)", m)
    if isinstance(e, ZeroDivisionError): return "divisão por zero"
    if isinstance(e, CookieErro): return e.msg
    return f"{type(e).__name__}: {m}"


def _linha(e, est):
    mapa, ln = getattr(est, "mapa", []), 0
    tb = e.__traceback__
    while tb:
        if tb.tb_frame.f_code.co_filename == "<cookie>" and 0 < tb.tb_lineno <= len(mapa): ln = mapa[tb.tb_lineno - 1] or ln
        tb = tb.tb_next
    return ln


def executar(src, servir=True, bloquear=True):
    """Roda um programa Cookie. Devolve o Estado (rotas/telas); se houver rotas/telas, sobe o servidor."""
    est = Estado()
    py, est.mapa = compilar(src)
    env = _ambiente(est)
    try: exec(compile(py, "<cookie>", "exec"), env)
    except CookieErro as e: raise CookieErro(e.linha or _linha(e, est), e.msg) from None
    except Exception as e: raise CookieErro(_linha(e, est), _traduzir(e)) from None
    est.env = env
    if servir and (est.rotas or est.telas):
        try: srv = criar_servidor(est, os.environ.get("COOKIE_HOST", "127.0.0.1"), porta=int(os.environ.get("PORT", est.cfg["porta"])))
        except OSError as e: raise CookieErro(0, f"não consegui abrir a porta {est.cfg['porta']}: {e.strerror} (troque com 'porta N')")
        est.srv = srv
        url = f"http://{srv.server_address[0]}:{srv.server_address[1]}/"
        print(f"🍪 {est.cfg['nome']} em {url}   [{tz.info()['backend']}]   (Ctrl+C para parar)", flush=True)
        if bloquear:
            if est.telas and not os.environ.get("COOKIE_NAO_ABRIR"): threading.Timer(0.6, webbrowser.open, (url,)).start()
            try: srv.serve_forever()
            except KeyboardInterrupt: pass
            finally: srv.server_close()
    return est


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    if not argv: print("uso: python cookie_lang.py arquivo.cookie"); return 1
    if hasattr(sys.stdout, "reconfigure"): sys.stdout.reconfigure(encoding="utf-8")
    try: executar(open(argv[0], encoding="utf-8").read())
    except CookieErro as e: print(f"❌ {os.path.basename(argv[0])}, {e}"); return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
