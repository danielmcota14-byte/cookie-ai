# -*- coding: utf-8 -*-
"""
Motor de tensores do CookieScript: preguiçoso + fusão de operações.

Ideia central: `sin(x * 2) + sqrt(x)` NÃO calcula nada na hora, só monta um grafo.
Quando o valor é realmente preciso (soma, mostra, resposta JSON...), o grafo vira UM
programa fundido que passa pelos dados uma única vez:

  - cupy  : gera e compila UM kernel CUDA para a expressão toda (fusão de verdade)
  - torch : sequência de ops com reaproveitamento de buffers (sem alocar um temporário por op)
  - numpy : o mesmo, processando em blocos que cabem no cache da CPU

Por que isso reduz o trabalho da GPU: operações elementwise são limitadas por memória,
não por conta. Cada op separada lê e escreve o vetor inteiro na VRAM; fundidas, o vetor
é lido e escrito uma vez só. Além disso:
  - os dados nascem e ficam no dispositivo; só voltam ao host quando alguém pede (`lista`)
  - mostrar/serializar um tensor calcula só a amostra, nunca o vetor inteiro
  - float32 por padrão (float64 é 1/32 a 1/64 da velocidade em GPU de consumo)
  - programas fundidos são cacheados pela estrutura: rotas repetidas não recompilam nada

Tensores aqui são vetores 1-D de float. Variáveis: COOKIE_BACKEND=auto|cupy|torch|numpy,
COOKIE_PRECISAO=32|64, COOKIE_BLOCO=<elementos> (só CPU).
"""
import math, os, platform, shutil, sys
import numpy as np

KIND_B = {"lt", "gt", "le", "ge", "eq", "ne", "and", "or", "not"}   # resultado booleano
NOMES = {  # op: (nome em numpy/cupy, nome em torch)
    "neg": ("negative", "neg"), "abs": ("absolute", "abs"), "sqrt": ("sqrt",) * 2, "exp": ("exp",) * 2,
    "log": ("log",) * 2, "sin": ("sin",) * 2, "cos": ("cos",) * 2, "tan": ("tan",) * 2,
    "tanh": ("tanh",) * 2, "floor": ("floor",) * 2, "ceil": ("ceil",) * 2, "square": ("square",) * 2,
    "not": ("logical_not",) * 2,
    "add": ("add",) * 2, "sub": ("subtract", "sub"), "mul": ("multiply", "mul"),
    "div": ("true_divide", "div"), "pow": ("power", "pow"), "max": ("maximum",) * 2,
    "min": ("minimum",) * 2, "mod": ("remainder",) * 2,
    "lt": ("less", "lt"), "gt": ("greater", "gt"), "le": ("less_equal", "le"),
    "ge": ("greater_equal", "ge"), "eq": ("equal", "eq"), "ne": ("not_equal", "ne"),
    "and": ("logical_and",) * 2, "or": ("logical_or",) * 2,
}
SC = {  # mesmas ops em Python puro (escalares)
    "neg": lambda a: -a, "abs": abs, "sqrt": math.sqrt, "exp": math.exp, "log": math.log, "sin": math.sin,
    "cos": math.cos, "tan": math.tan, "tanh": math.tanh, "floor": math.floor, "ceil": math.ceil,
    "square": lambda a: a * a, "not": lambda a: not a,
    "add": lambda a, b: a + b, "sub": lambda a, b: a - b, "mul": lambda a, b: a * b,
    "div": lambda a, b: a / b, "pow": lambda a, b: a ** b, "max": max, "min": min, "mod": lambda a, b: a % b,
    "lt": lambda a, b: a < b, "gt": lambda a, b: a > b, "le": lambda a, b: a <= b,
    "ge": lambda a, b: a >= b, "eq": lambda a, b: a == b, "ne": lambda a, b: a != b,
    "and": lambda a, b: bool(a) and bool(b), "or": lambda a, b: bool(a) or bool(b),
    "where": lambda c, a, b: a if c else b,
}
_C = {  # mesmas ops como expressão CUDA (T = tipo float do kernel)
    "neg": "(-{0})", "abs": "fabs({0})", "sqrt": "sqrt({0})", "exp": "exp({0})", "log": "log({0})",
    "sin": "sin({0})", "cos": "cos({0})", "tan": "tan({0})", "tanh": "tanh({0})", "floor": "floor({0})",
    "ceil": "ceil({0})", "square": "({0} * {0})", "not": "(({0}) == 0 ? (T)1 : (T)0)",
    "add": "({0} + {1})", "sub": "({0} - {1})", "mul": "({0} * {1})", "div": "({0} / {1})",
    "pow": "pow({0}, {1})", "max": "({0} > {1} ? {0} : {1})", "min": "({0} < {1} ? {0} : {1})",
    "mod": "({0} - {1} * floor({0} / {1}))",
    "lt": "(({0} < {1}) ? (T)1 : (T)0)", "gt": "(({0} > {1}) ? (T)1 : (T)0)",
    "le": "(({0} <= {1}) ? (T)1 : (T)0)", "ge": "(({0} >= {1}) ? (T)1 : (T)0)",
    "eq": "(({0} == {1}) ? (T)1 : (T)0)", "ne": "(({0} != {1}) ? (T)1 : (T)0)",
    "and": "((({0}) != 0 && ({1}) != 0) ? (T)1 : (T)0)", "or": "((({0}) != 0 || ({1}) != 0) ? (T)1 : (T)0)",
    "where": "((({0}) != 0) ? ({1}) : ({2}))",
}


# ------------------------------------------------------------------ backends ----
class _Arr:
    """numpy e cupy: mesma API (xp)."""

    def __init__(s, xp, nome, dt, bloco, dev):
        s.xp, s.nome, s.dt_nome, s.bloco, s.dev = xp, nome, dt, bloco, dev
        s.dt = getattr(xp, dt)
        s.fn = {op: getattr(xp, n[0]) for op, n in NOMES.items()}
        s.acc = np.float64 if nome == "numpy" else None      # acumulador da soma
        s.fundir, s.fundir_falhou = (s._fundir if nome == "cupy" else None), False
        s._kernels = {}

    def vazio(s, n, tipo): return s.xp.empty(n, dtype=s.dt if tipo == "f" else s.xp.bool_)
    def lin(s, a, b, n): return s.xp.linspace(a, b, n, dtype=s.dt)
    def zeros(s, n): return s.xp.zeros(n, dtype=s.dt)
    def ones(s, n): return s.xp.ones(n, dtype=s.dt)
    def arange(s, n): return s.xp.arange(n, dtype=s.dt)
    def rand(s, n, semente): return s.xp.random.default_rng(semente).random(n, dtype=s.dt)
    def de_lista(s, v): return s.xp.asarray(v, dtype=s.dt)
    def contig(s, a): return s.xp.ascontiguousarray(a)
    def fatia(s, a, i, j): return a[i:j]
    def k(s, v): return v
    def onde(s, dst, c, a, b): s.xp.copyto(dst, b); s.xp.copyto(dst, a, where=c)
    def para_host(s, a): return a if s.nome == "numpy" else s.xp.asnumpy(a)
    def sync(s):
        if s.nome == "cupy": s.xp.cuda.Stream.null.synchronize()

    def reduzir(s, op, x):
        if op == "soma": return float(s.xp.sum(x, dtype=s.acc))
        return float(x.max() if op == "maximo" else x.min())

    def _fundir(s, chave, prog, tags, ins, tipo):
        """cupy: UM kernel CUDA para o programa inteiro."""
        kern = s._kernels.get(chave)
        if kern is None:
            params, corpo = fonte_cuda(prog, len(tags))
            kern = s._kernels[chave] = s.xp.ElementwiseKernel(params, "T y", corpo, "cookie_fundido")
        y = kern(*[v if t == "a" else s.xp.dtype(s.dt_nome).type(v) for v, t in zip(ins, tags)])
        return y.astype(bool) if tipo == "b" else y


def fonte_cuda(prog, n_entradas):
    """Programa fundido -> (parâmetros, corpo) de um ElementwiseKernel do cupy."""
    nome = lambda r: f"i{r[1]}" if r[0] == "i" else f"t{r[1]}"
    corpo = [f"T t{j} = {_C[op].format(*map(nome, refs))};" for j, (op, refs) in enumerate(prog)]
    corpo.append(f"y = t{len(prog) - 1};")
    return ", ".join(f"T i{i}" for i in range(n_entradas)), " ".join(corpo)


class _Torch:
    def __init__(s, torch, dev, dt):
        s.t, s.dev, s.nome, s.dt_nome, s.bloco = torch, dev, "torch", dt, None
        s.dt = getattr(torch, dt)
        s.fn = {op: getattr(torch, n[1]) for op, n in NOMES.items()}
        s.fundir, s.fundir_falhou, s._ks = None, False, {}
        torch.set_grad_enabled(False)

    def vazio(s, n, tipo): return s.t.empty(n, dtype=s.dt if tipo == "f" else s.t.bool, device=s.dev)
    def lin(s, a, b, n): return s.t.linspace(a, b, n, dtype=s.dt, device=s.dev)
    def zeros(s, n): return s.t.zeros(n, dtype=s.dt, device=s.dev)
    def ones(s, n): return s.t.ones(n, dtype=s.dt, device=s.dev)
    def arange(s, n): return s.t.arange(n, dtype=s.dt, device=s.dev)
    def de_lista(s, v): return s.t.tensor(v, dtype=s.dt, device=s.dev)
    def contig(s, a): return a.contiguous()
    def fatia(s, a, i, j): return a[i:j]
    def onde(s, dst, c, a, b): s.t.where(c, a, b, out=dst)
    def para_host(s, a): return a.cpu().numpy()
    def sync(s):
        if s.dev == "cuda": s.t.cuda.synchronize()

    def rand(s, n, semente):
        g = s.t.Generator(device=s.dev)
        g.manual_seed(int(semente))
        return s.t.rand(n, generator=g, dtype=s.dt, device=s.dev)

    def k(s, v):  # constantes viram tensores 0-d no dispositivo (torch não aceita escalar como 1º argumento)
        c = s._ks.get(v)
        if c is None:
            if len(s._ks) > 1024: s._ks.clear()
            c = s._ks[v] = s.t.tensor(v, dtype=s.dt, device=s.dev)
        return c

    def reduzir(s, op, x):
        if op == "soma": return float(s.t.sum(x, dtype=s.t.float32))
        return float(x.max() if op == "maximo" else x.min())


_B = None


def backend():
    global _B
    if _B is None:
        _B = _escolher()
    return _B


def _escolher():
    pref = os.environ.get("COOKIE_BACKEND", "auto").lower()
    dt = "float64" if os.environ.get("COOKIE_PRECISAO", "32") == "64" else "float32"
    # só tenta importar cupy/torch se há sinal de GPU (importar torch à toa custa segundos)
    sinal = pref in ("cupy", "torch") or shutil.which("nvidia-smi") or (
        platform.system() == "Darwin" and platform.machine() == "arm64")
    if sinal and pref in ("auto", "cupy"):
        try:
            import cupy as cp
            if cp.cuda.runtime.getDeviceCount() > 0:
                nome = cp.cuda.runtime.getDeviceProperties(0)["name"].decode()
                return _Arr(cp, "cupy", dt, None, nome)
        except Exception:
            if pref == "cupy": raise
    if sinal and pref in ("auto", "torch"):
        try:
            import torch
            mps = getattr(torch.backends, "mps", None)
            dev = "cuda" if torch.cuda.is_available() else ("mps" if mps and mps.is_available() else None)
            if dev or pref == "torch":
                return _Torch(torch, dev or "cpu", dt)
        except Exception:
            if pref == "torch": raise
    return _Arr(np, "numpy", dt, int(os.environ.get("COOKIE_BLOCO", 1 << 16)), "cpu")


# --------------------------------------------------------------------- grafo ----
MAX_PROF = 200   # grafo mais fundo que isso é materializado (evita recursão/programa gigante em loops)


class T:
    """Nó do grafo. n=None -> escalar; n=int -> vetor. tipo: 'f' float, 'b' booleano."""
    __slots__ = ("op", "args", "val", "n", "tipo", "prof", "uso")
    __hash__ = object.__hash__

    def __init__(s, op, args=(), val=None, n=None, tipo="f"):
        s.op, s.args, s.val, s.n, s.tipo = op, args, val, n, tipo
        s.prof = 1 + max((a.prof for a in args), default=0)
        s.uso = 0

    def __neg__(s): return _un("neg", s)
    def __abs__(s): return _un("abs", s)
    def __pos__(s): return s
    def __len__(s):
        if s.n is None: raise TypeError("escalar não tem tamanho")
        return s.n

    def __float__(s):
        if s.n is not None: raise TypeError("vetor não vira número: use soma/media/maximo ou lista()")
        return float(_valor(s))

    __bool__ = lambda s: bool(float(s))
    __int__ = lambda s: int(float(s))

    def __getitem__(s, i):
        v = _valor(s)
        if s.n is None: raise TypeError("escalar não tem índice")
        if isinstance(i, slice): return _folha(backend().contig(v[i]))
        return float(v[i])

    def __iter__(s): return iter(lista(s))
    def __repr__(s):
        return repr(float(s)) if s.n is None else f"vetor[{s.n}]({[round(x, 6) for x in amostra(s, 6)]}{' ...' if s.n > 6 else ''})"


def _instalar():
    for d, op in {"add": "add", "sub": "sub", "mul": "mul", "truediv": "div", "pow": "pow", "mod": "mod",
                  "and": "and", "or": "or", "lt": "lt", "le": "le", "gt": "gt", "ge": "ge", "eq": "eq", "ne": "ne"}.items():
        setattr(T, f"__{d}__", lambda s, o, op=op: _bin(op, s, o))
        if d not in ("lt", "le", "gt", "ge", "eq", "ne"):
            setattr(T, f"__r{d}__", lambda s, o, op=op: _bin(op, o, s))


_instalar()


def _T(x):
    if isinstance(x, T): return x
    if isinstance(x, (int, float, bool)): return T("const", val=float(x))
    raise TypeError(f"não dá para usar {type(x).__name__} numa conta de tensor (use vetor([...]) para listas)")


def _unif(*ns):
    r = None
    for x in ns:
        if x is None: continue
        if r is None: r = x
        elif r != x: raise TypeError(f"vetores de tamanhos diferentes: {r} e {x}")
    return r


def _novo(op, args, tipo):
    no = T(op, args, n=_unif(*[a.n for a in args]), tipo=tipo)
    return _fixar(no) if no.prof > MAX_PROF and no.n is not None else no


def _un(op, x):
    x = _T(x)
    return _novo(op, (x,), "b" if op in KIND_B else "f")


def _bin(op, a, b):
    a, b = _T(a), _T(b)
    return _novo(op, (a, b), "b" if op in KIND_B else "f")


def _folha(arr): return T("leaf", val=arr, n=int(arr.shape[0]))


def _fixar(no):
    """Materializa o nó (vira folha) e devolve ele mesmo."""
    _valor(no)
    return no


# ------------------------------------------------------------------ execução ----
_PLANOS = {}


def _planejar(raiz, limite):
    """Percorre a região elementwise a partir da raiz e produz o programa fundido.
    Subexpressões iguais (mesma op, mesmos argumentos) são calculadas uma vez só."""
    ins, tags, prog, kinds, idx, cse, ent = [], [], [], [], {}, {}, {}

    def ref(n):
        r = idx.get(id(n))
        if r is not None: return r
        if n.op in ("leaf", "const") or n.n is None:        # fronteira: dado, constante ou escalar
            v = _valor(n, limite if n.n is not None else None)
            k = ("a", id(n.val)) if n.n is not None else ("s", v)
            r = ent.get(k)
            if r is None:
                ins.append(v); tags.append("a" if n.n is not None else "s")
                r = ent[k] = ("i", len(ins) - 1)
        else:
            rs = tuple(ref(a) for a in n.args)
            r = cse.get((n.op, rs))
            if r is None:
                prog.append((n.op, rs)); kinds.append(n.tipo)
                r = cse[(n.op, rs)] = ("t", len(prog) - 1)
        idx[id(n)] = r
        return r

    r = ref(raiz)
    return tuple(prog), tuple(kinds), ins, tuple(tags), r


def _alocar(prog, kinds):
    """Atribui buffers aos temporários reaproveitando os que já morreram (inclusive in-place)."""
    ultimo = {}
    for j, (_, refs) in enumerate(prog):
        for r in refs:
            if r[0] == "t": ultimo[r[1]] = j
    livres, cont, ids = {"f": [], "b": []}, {"f": 0, "b": 0}, []
    for j, (op, refs) in enumerate(prog):
        k = kinds[j]
        mortos = {r[1] for r in refs if r[0] == "t" and ultimo[r[1]] == j}
        if op != "where":                                   # where não pode escrever sobre os próprios argumentos
            for t in mortos: livres[kinds[t]].append(ids[t])
        if livres[k]: b = livres[k].pop()
        else: b = cont[k]; cont[k] += 1
        ids.append(b)
        if op == "where":
            for t in mortos: livres[kinds[t]].append(ids[t])
    return ids, cont


def _final(B, red, parciais, n):
    if red == "soma": return sum(parciais)
    if red == "media": return sum(parciais) / n
    return max(parciais) if red == "maximo" else min(parciais)


def _rodar(B, prog, kinds, ins, tags, plano, n, red):
    ids, cont = plano
    bloco = max(1, n if not B.bloco else min(B.bloco, n))
    bufs, ult = {}, len(prog) - 1
    saida = B.vazio(n, kinds[ult]) if red is None else None
    parciais = []
    for ini in range(0, n, bloco):
        fim = min(ini + bloco, n); m = fim - ini
        ent = [B.fatia(v, ini, fim) if t == "a" else B.k(v) for v, t in zip(ins, tags)]
        val = []
        for j, (op, refs) in enumerate(prog):
            a = [ent[r[1]] if r[0] == "i" else val[r[1]] for r in refs]
            if j == ult and saida is not None:
                dst = saida[ini:fim]
            else:
                b = bufs.get((kinds[j], ids[j]))
                if b is None: b = bufs[(kinds[j], ids[j])] = B.vazio(bloco, kinds[j])
                dst = b[:m]
            if op == "where": B.onde(dst, *a)
            else: B.fn[op](*a, out=dst)
            val.append(dst)
        if red: parciais.append(B.reduzir("soma" if red == "media" else red, val[-1]))
    return saida if red is None else _final(B, red, parciais, n)


def _executar(raiz, limite, red=None):
    B = backend()
    if red is not None and limite is None and raiz.op not in ("leaf", "const"):
        raiz.uso += 1
        if raiz.uso >= 2: _valor(raiz)      # 2º consumo do mesmo vetor: calcula uma vez e guarda (vira folha)
    prog, kinds, ins, tags, ref = _planejar(raiz, limite)
    n = raiz.n if limite is None else min(limite, raiz.n)
    if n == 0:
        if red is None: return B.vazio(0, raiz.tipo)
        return 0.0 if red == "soma" else float("nan")
    if not prog:                                            # raiz já é um dado
        v = ins[ref[1]]
        return v if red is None else _final(B, red, [B.reduzir("soma" if red == "media" else red, v)], n)
    chave = (B.nome, B.dt_nome, prog, kinds, tags)
    if B.fundir is not None and not B.fundir_falhou:
        try:
            y = B.fundir(chave, prog, tags, ins, kinds[-1])
            return y if red is None else _final(B, red, [B.reduzir("soma" if red == "media" else red, y)], n)
        except Exception as e:                              # kernel não compilou: segue sem fusão, avisando uma vez
            B.fundir_falhou = True
            print(f"[cookie] kernel fundido indisponível ({type(e).__name__}: {e}); usando caminho sem fusão",
                  file=sys.stderr)
    plano = _PLANOS.get(chave)
    if plano is None: plano = _PLANOS[chave] = _alocar(prog, kinds)
    return _rodar(B, prog, kinds, ins, tags, plano, n, red)


def _valor(n, limite=None):
    """float (escalar) ou array do dispositivo. Nós calculados viram folhas (memoização)."""
    if n.op in ("leaf", "const"):
        if limite is None or n.n is None: return n.val
        return backend().fatia(n.val, 0, min(limite, n.n))
    if n.n is None: return _escalar(n)
    r = _executar(n, limite)
    if limite is None: n.op, n.args, n.val, n.prof = "leaf", (), r, 1
    return r


def _escalar(n):
    if n.op in ("leaf", "const"): return n.val
    if n.op.startswith("red:"):
        a = n.args[0]
        v = _executar(a, None, n.op[4:]) if a.n else _valor(a)
    else:
        v = SC[n.op](*[_escalar(a) for a in n.args])
    n.op, n.args, n.val, n.prof = "leaf", (), v, 1
    return v


# ------------------------------------------------------------------------ API ----
def _t(x): return isinstance(x, T)


def lin(a, b, n): return _folha(backend().lin(a, b, int(n)))
def zeros(n): return _folha(backend().zeros(int(n)))
def ones(n): return _folha(backend().ones(int(n)))
def sequencia(n): return _folha(backend().arange(int(n)))
def aleatorio(n, semente=0): return _folha(backend().rand(int(n), semente))
def vetor(v): return _folha(backend().de_lista(list(v)))


def _funcao(op):
    def f(x): return _un(op, x) if _t(x) else SC[op](x)
    f.__name__ = op
    return f


seno, cosseno, tangente, tanh, raiz, exp, log = (_funcao(o) for o in ("sin", "cos", "tan", "tanh", "sqrt", "exp", "log"))
piso, teto, quadrado, absoluto = (_funcao(o) for o in ("floor", "ceil", "square", "abs"))


def maior(a, b): return _bin("max", a, b) if _t(a) or _t(b) else max(a, b)
def menor(a, b): return _bin("min", a, b) if _t(a) or _t(b) else min(a, b)


def onde(c, a, b):
    if not (_t(c) or _t(a) or _t(b)): return a if c else b
    c = _T(c)
    if c.tipo != "b": c = _bin("ne", c, 0)
    return _novo("where", (c, _T(a), _T(b)), "f")


def _red(nome, py):
    def f(x):
        if not _t(x): return py(list(x))
        if x.n is None: return float(x)
        return T("red:" + nome, (x,), n=None)
    f.__name__ = nome
    return f


soma = _red("soma", sum)
media = _red("media", lambda v: sum(v) / len(v))
maximo = _red("maximo", max)
minimo = _red("minimo", min)


def fixa(x):
    """Calcula já e mantém o resultado no dispositivo (use quando um valor é reutilizado várias vezes)."""
    return _fixar(x) if _t(x) else x


def tamanho(x): return x.n if _t(x) and x.n is not None else len(x)


def amostra(x, k=8):
    """Só os k primeiros valores: calcula só isso, não o vetor inteiro."""
    if not _t(x): return [x]
    if x.n is None: return [float(x)]
    return [float(v) for v in backend().para_host(_valor(x, int(k)))]


def lista(x):
    """Traz o vetor INTEIRO para o host (transferência cara em vetores grandes)."""
    if not _t(x): return list(x)
    if x.n is None: return float(x)
    return backend().para_host(_valor(x)).tolist()


def resumo(x):
    """Forma segura de serializar: escalar vira número; vetor vira {n, amostra} (sem copiar tudo)."""
    if x.n is None: return float(x)
    return {"tipo": "vetor", "n": x.n, "amostra": amostra(x, 8)}


def info():
    B = backend()
    return {"backend": B.nome, "dispositivo": B.dev, "precisao": B.dt_nome,
            "fusao_em_kernel": bool(B.fundir) and not B.fundir_falhou}


# ----------------------------------------------------------------- benchmark ----
def bench(n=None):
    """Compara: op-a-op (como numpy/torch puro) x programa fundido do CookieScript."""
    import time, tracemalloc
    B = backend()
    n = int(n or os.environ.get("COOKIE_BENCH_N", 10_000_000))
    print(f"backend={B.nome} dispositivo={B.dev} precisao={B.dt_nome} n={n:,}")
    x = lin(0.0, 1.0, n)
    fixa(x)

    def cookie():
        y = seno(x * 6.2831853) ** 2 + raiz(x) * 0.5 - x * x * 0.1 + exp(-x)
        y = onde(y > 1.0, y * 0.5, y)
        return soma(y)

    xp, xd = B.xp if isinstance(B, _Arr) else B.t, x.val

    def ingenuo():                                   # uma op por vez, um temporário por op
        f = B.fn
        y = f["add"](f["sub"](f["add"](f["pow"](f["sin"](f["mul"](xd, 6.2831853)), 2.0), f["mul"](f["sqrt"](xd), 0.5)),
                              f["mul"](f["mul"](xd, xd), 0.1)), f["exp"](f["neg"](xd)))
        y = xp.where(y > 1.0, y * 0.5, y)
        return float(xp.sum(y))

    def medir(f, reps=3):
        f(); B.sync()                                # aquece (compila kernel, aloca buffers)
        t = []
        for _ in range(reps):
            t0 = time.perf_counter(); r = f(); B.sync(); t.append(time.perf_counter() - t0)
        return min(t), r

    def pico(f):
        if B.nome != "numpy": return None
        tracemalloc.start(); f(); _, p = tracemalloc.get_traced_memory(); tracemalloc.stop()
        return p

    ti, ri = medir(ingenuo)
    tc, rc = medir(lambda: float(cookie()))
    pi, pc = pico(ingenuo), pico(lambda: float(cookie()))
    print(f"  op-a-op : {ti * 1000:9.1f} ms   resultado={ri:.6g}" + (f"   pico mem={pi / 1e6:.0f} MB" if pi else ""))
    print(f"  fundido : {tc * 1000:9.1f} ms   resultado={rc:.6g}" + (f"   pico mem={pc / 1e6:.0f} MB" if pc else ""))
    print(f"  ganho   : {ti / tc:.2f}x   erro relativo entre os dois: {abs(ri - rc) / max(abs(ri), 1e-12):.2e}")
    return ti / tc


if __name__ == "__main__":
    bench()
