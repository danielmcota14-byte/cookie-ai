# -*- coding: utf-8 -*-
"""
Extensão híbrida do CookieScript.

Blocos opcionais num .cookiescript, no topo do arquivo:

    app "Nome"
    porta 3000

    nativo "soma" { imprima a soma de 1 a 100 }       -> vira C++ (ou "usando asm"/"usando rust")
    back "api"    { rota GET /api/soma ... }          -> vira Python (ou "usando js"/"usando go")
    front "tela"  { botão que chama /api/soma }       -> vira React (ou "usando html")

A tradução usa a IA que já existe no projeto: CookieAIGenerator (cookie_ai.py,
DeepSeek local). O resto do arquivo (sem blocos front/back/nativo) continua
rodando normal, linha a linha, na CookieScriptVM de sempre.
"""
import atexit, http.server, json, os, platform, re, shutil, socketserver
import subprocess, sys, threading, time, urllib.request, urllib.error, webbrowser
from pathlib import Path

from cookie_ai import CookieAIGenerator

try:
    import resource
except ImportError:
    resource = None  # Windows: sem resource. Sandbox por rlimit só funciona em Linux/Mac.

# Sandbox mínimo, só pros binários NATIVOS (C++/Assembly compilados, que rodam uma vez e
# terminam): limita CPU e nº de processos filhos, pra um bug (ou código ruim da IA) não
# travar/forkbomb a máquina. NÃO é isolamento completo (não impede abrir arquivo/rede) -
# é limite de recurso, defesa a mais além do timeout de 60s que já existia.
#
# Não aplicamos limite de MEMÓRIA (RLIMIT_AS) nem nos nativos nem nos backs: testei e o
# runtime do Node/V8 reserva um bloco grande de memória VIRTUAL só pra iniciar (não é RAM
# usada de fato) e trava com RLIMIT_AS baixo; Python tem o mesmo tipo de problema com libs
# maiores. Um limite de memória de verdade, sem quebrar os runtimes, pede cgroups/Docker -
# fica como próximo passo, não dá pra fazer direito só com rlimit neste ambiente.
#
# Por isso o limite de CPU/processos só entra nos NATIVOS: eles rodam uma vez e terminam,
# então um teto de CPU não atrapalha. Um back/front é um SERVIDOR (roda pra sempre), e
# RLIMIT_CPU conta o tempo de CPU acumulado na vida toda do processo - aplicar isso nele
# derrubaria o servidor sozinho depois de um tempo, então eles não entram no sandbox.
LIMITE_CPU_SEGUNDOS = int(os.environ.get("COOKIE_LIMITE_CPU", "30"))
LIMITE_PROCESSOS = int(os.environ.get("COOKIE_LIMITE_PROCESSOS", "32"))


def _sandbox_nativo():
    """preexec_fn pros binários nativos (C++/Assembly). Só roda dentro do processo filho."""
    if resource is None:
        return
    try:
        resource.setrlimit(resource.RLIMIT_CPU, (LIMITE_CPU_SEGUNDOS, LIMITE_CPU_SEGUNDOS))
        resource.setrlimit(resource.RLIMIT_NPROC, (LIMITE_PROCESSOS, LIMITE_PROCESSOS))
    except Exception:
        pass  # alguns limites falham em certos SOs/containers; segue sem travar o programa

IS_WIN = platform.system() == "Windows"
EXE = ".exe" if IS_WIN else ""
EXT = {"python": ".py", "js": ".js", "cpp": ".cpp", "asm": ".S", "react": ".jsx", "html": ".html",
       "go": ".go", "rust": ".rs"}
AI_DEFAULT = {"front": "react", "back": "python", "nativo": "cpp"}
VALID = {"front": {"react", "html"}, "back": {"python", "js", "go"}, "nativo": {"cpp", "asm", "rust"}}
LANG_ALIAS = {"reactjs": "react", "react": "react", "html": "html", "python": "python", "py": "python",
              "js": "js", "javascript": "js", "node": "js", "nodejs": "js",
              "cpp": "cpp", "c++": "cpp", "asm": "asm", "assembly": "asm",
              "go": "go", "golang": "go", "rust": "rust", "rs": "rust"}
RAW_KINDS = {"python": "python", "py": "python", "js": "js", "node": "js",
             "cpp": "cpp", "c++": "cpp", "asm": "asm", "html": "html", "react": "react",
             "go": "go", "golang": "go", "rust": "rust", "rs": "rust"}

HYBRID_HEAD = re.compile(
    r"^\s*(front|back|nativo|python|py|js|node|cpp|c\+\+|asm|html|react|go|golang|rust|rs)\b",
    re.I | re.M)


def tem_blocos_hibridos(src: str) -> bool:
    """Verifica, sem gastar IA, se o arquivo usa a sintaxe de blocos (front/back/nativo/...)."""
    return bool(HYBRID_HEAD.search(src))


def log(tag, msg):
    print(f"[{tag}] {msg}", flush=True)


class HybridError(Exception):
    pass


# ---------------------------------------------------------------- parser ----
def _skip_string(src, i):
    j = i + 1
    while j < len(src) and src[j] != "\n":
        if src[j] == "\\":
            j += 2
            continue
        if src[j] == '"':
            return j + 1
        j += 1
    return i + 1


def _match_brace(src, i):
    depth, n = 1, len(src)
    while i < n:
        c = src[i]
        if c == '"':
            i = _skip_string(src, i)
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def _dedent(text):
    lines = text.strip("\n").split("\n")
    ind = min((len(l) - len(l.lstrip()) for l in lines if l.strip()), default=0)
    return "\n".join(l[ind:] for l in lines).rstrip() + "\n"


def _ident(s):
    s = re.sub(r"\W+", "_", (s or "").strip().lower()).strip("_")
    return s or "bloco"


class Block:
    def __init__(self, kind, lang, name, body, ai, line):
        self.kind, self.lang, self.name, self.body, self.ai, self.line = kind, lang, name, body, ai, line

    @property
    def role(self):
        if self.lang in ("react", "html"):
            return "front"
        if self.lang in ("cpp", "asm", "rust"):
            return "nativo"
        return "back"


def parse_hibrido(src):
    """Devolve (config: dict, blocks: [Block]). Ignora tudo que não é bloco reconhecido
    (deixa para a CookieScriptVM de sempre interpretar, se for o caso)."""
    config, blocks, counters = {}, [], {}
    i, n = 0, len(src)
    while i < n:
        c = src[i]
        if c in " \t\r\n":
            i += 1
            continue
        if src.startswith("//", i) or c == "#":
            while i < n and src[i] != "\n":
                i += 1
            continue
        start, j = i, i
        while j < n and src[j] not in "{\n":
            j = _skip_string(src, j) if src[j] == '"' else j + 1
        head = src[start:j].strip()
        line = src.count("\n", 0, start) + 1
        if j < n and src[j] == "{":
            end = _match_brace(src, j + 1)
            if end < 0:
                raise HybridError(f"linha {line}: bloco '{head}' sem '}}' correspondente")
            toks = re.findall(r'"[^"]*"|\S+', head)
            kind = toks[0].lower() if toks else ""
            if kind in AI_DEFAULT or kind in RAW_KINDS:
                blocks.append(_make_block(kind, toks[1:], _dedent(src[j + 1:end]), line, counters))
                i = end + 1
                continue
            i = end + 1  # bloco desconhecido: ignora (pode ser sintaxe antiga da VM)
            continue
        parts = head.split(None, 1)
        if parts and parts[0].lower() in ("app", "porta", "abrir", "ia"):
            config[parts[0].lower()] = parts[1].strip().strip('"') if len(parts) > 1 else "sim"
        i = j
    return config, blocks


def _make_block(kind, rest, body, line, counters):
    lang, name, k = None, None, 0
    while k < len(rest):
        t = rest[k]
        if t.lower() in ("usando", "em", "com") and k + 1 < len(rest):
            lang = LANG_ALIAS.get(rest[k + 1].strip('"').lower())
            if lang is None:
                raise HybridError(f"linha {line}: linguagem desconhecida '{rest[k+1]}'")
            k += 2
            continue
        if name is None:
            name = t.strip('"')
        k += 1
    if kind in AI_DEFAULT:
        lang, ai = (lang or AI_DEFAULT[kind]), True
        if lang not in VALID[kind]:
            raise HybridError(f"linha {line}: '{kind}' aceita {sorted(VALID[kind])}, não '{lang}'")
    else:
        lang, ai = RAW_KINDS[kind], False
    counters[kind] = counters.get(kind, 0) + 1
    return Block(kind, lang, _ident(name) or f"{kind}{counters[kind]}", body, ai, line)


# ---------------------------------------------------------------- tradução --
LANG_LABEL = {"python": "Python 3 (stdlib apenas)", "js": "Node.js (sem dependências externas)",
              "cpp": "C++17 com biblioteca padrão e função main", "asm": "Assembly x86-64 (sintaxe AT&T, GNU as)",
              "react": "React 18, um único arquivo com function App(), sem import/export",
              "html": "HTML5 completo e autocontido",
              "go": "Go (só biblioteca padrão; se for servidor, use net/http e leia a porta "
                    "de os.Getenv(\"PORT\"); package main, func main())",
              "rust": "Rust (edition 2021, só biblioteca padrão, sem crates externas, fn main())"}


def traduzir(ai: CookieAIGenerator, b: Block, contexto: str, erro: str = None) -> str:
    pedido = (
        f"{contexto}\nTraduza a descrição abaixo para {LANG_LABEL[b.lang]}. "
        f"Devolva só o código, completo e executável, sem explicação.\n\n"
        f"Descrição do bloco '{b.name}':\n{b.body}"
    )
    if erro:
        pedido += f"\n\nA versão anterior deu este erro, corrija:\n{erro}"
    code = ai.gerar_codigo(pedido, b.lang)
    m = re.search(r"```[\w+]*\n(.*?)```", code, re.S)
    return (m.group(1) if m else code).strip("\n") + "\n"


# ----------------------------------------------------------------- execução -
class HybridRunner:
    def __init__(self, config, blocks, base_dir, no_ai=False):
        self.config, self.blocks, self.base = config, blocks, Path(base_dir)
        self.no_ai = no_ai
        self.root = self.base / ".cookie_hybrid"
        self.build, self.cache, self.binp = (self.root / d for d in ("build", "cache", "bin"))
        for d in (self.build, self.cache, self.binp):
            d.mkdir(parents=True, exist_ok=True)
        self.app = config.get("app", "App CookieScript")
        self.port = int(config.get("porta", 3000))
        self.abrir = config.get("abrir", "sim").lower() not in ("nao", "não", "no", "0")
        self.ai = CookieAIGenerator()
        self.procs, self.artifacts = [], {}
        atexit.register(self.stop)

    def _contexto(self, me):
        outros = [f"- {b.role} '{b.name}' ({b.lang})" for b in self.blocks if b is not me]
        return f"Programa: {self.app}. Porta do front: {self.port}. Outros blocos: {', '.join(outros) or 'nenhum'}."

    def _cache_file(self, b):
        import hashlib
        key = f"{b.lang}|{b.body}|{self._contexto(b)}"
        return self.cache / (hashlib.sha256(key.encode()).hexdigest()[:20] + EXT[b.lang])

    def preparar(self, b: Block):
        path = self.build / (b.name + EXT[b.lang])
        if not b.ai:
            erro = self._validar(b, path, b.body)
            if erro:
                raise HybridError(f"bloco '{b.name}' (linha {b.line}):\n{erro}")
            return path
        cf = self._cache_file(b)
        if cf.exists():
            code = cf.read_text(encoding="utf-8")
            if not self._validar(b, path, code):
                log(b.name, f"{b.lang}: código em cache")
                return path
        if self.no_ai:
            raise HybridError(f"bloco '{b.name}' precisa de IA mas --sem-ia está ligado")
        log(b.name, f"DeepSeek traduzindo para {b.lang}...")
        code = traduzir(self.ai, b, self._contexto(b))
        for tentativa in range(3):
            erro = self._validar(b, path, code)
            if not erro:
                cf.write_text(code, encoding="utf-8")
                return path
            if tentativa == 2:
                raise HybridError(f"bloco '{b.name}': a IA não gerou código válido:\n{erro}\n\n"
                                   "Dica: o modelo padrão (deepseek-coder-1.3b-base) é pequeno. "
                                   "Tente DEEPSEEK_MODEL=deepseek-ai/deepseek-coder-6.7b-instruct no .env.")
            log(b.name, f"erro de compilação, pedindo correção ({tentativa+1}/2)...")
            code = traduzir(self.ai, b, self._contexto(b), erro)
        return path

    def _validar(self, b, path, code):
        path.write_text(code, encoding="utf-8")
        l = b.lang
        if l == "python":
            r = subprocess.run([sys.executable, "-m", "py_compile", str(path)], capture_output=True, text=True)
        elif l == "js":
            if not shutil.which("node"):
                return "Node.js não encontrado"
            r = subprocess.run(["node", "--check", str(path)], capture_output=True, text=True)
        elif l in ("cpp", "asm"):
            cc = "g++" if l == "cpp" else "gcc"
            if not shutil.which(cc):
                return f"'{cc}' não encontrado"
            out = self.binp / (b.name + EXE)
            args = [cc, str(path), "-o", str(out)] + (["-std=c++17", "-O2"] if l == "cpp" else [])
            r = subprocess.run(args, capture_output=True, text=True)
            if r.returncode == 0:
                self.artifacts[b.name] = out
        elif l == "go":
            if not shutil.which("go"):
                return "'go' não encontrado"
            out = self.binp / (b.name + EXE)
            # GOCACHE/GOPATH dentro do projeto: evita depender de HOME gravável no PC do usuário.
            # 'go' exige caminho ABSOLUTO em GOPATH, por isso o .resolve() (self.base pode ser
            # um caminho relativo, vindo do argumento que o usuário passou no cookie run).
            env = dict(os.environ, GOCACHE=str((self.root / "gocache").resolve()),
                       GOPATH=str((self.root / "gopath").resolve()), GO111MODULE="off")
            r = subprocess.run(["go", "build", "-o", str(out), str(path)],
                               capture_output=True, text=True, env=env)
            if r.returncode == 0:
                self.artifacts[b.name] = out
        elif l == "rust":
            if not shutil.which("rustc"):
                return "'rustc' não encontrado"
            out = self.binp / (b.name + EXE)
            r = subprocess.run(["rustc", str(path), "-O", "-o", str(out)], capture_output=True, text=True)
            if r.returncode == 0:
                self.artifacts[b.name] = out
        else:
            return None
        return (r.stderr or r.stdout).strip() if r.returncode else None

    def _env(self, port=None):
        env = dict(os.environ, PYTHONUNBUFFERED="1")
        for nome, p in self.artifacts.items():
            env[f"COOKIE_BIN_{nome.upper()}"] = str(p)
        if port:
            env["PORT"] = str(port)
        return env

    def _spawn(self, nome, args, port=None, sandbox=False):
        p = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                             env=self._env(port), cwd=self.base,
                             preexec_fn=(_sandbox_nativo if (sandbox and resource) else None))
        self.procs.append(p)
        threading.Thread(target=lambda: [log(nome, l.rstrip()) for l in p.stdout], daemon=True).start()
        return p

    def executar(self):
        if not self.blocks:
            raise HybridError("nenhum bloco front/back/nativo encontrado")
        fronts = [b for b in self.blocks if b.role == "front"]
        if len(fronts) > 1:
            raise HybridError("use só um bloco de front")
        caminhos = {b.name: self.preparar(b) for b in self.blocks}
        for b in (x for x in self.blocks if x.role == "nativo"):
            log(b.name, f"executando {b.lang} nativo (sandbox: CPU {LIMITE_CPU_SEGUNDOS}s, "
                        f"{LIMITE_PROCESSOS} processos)")
            p = self._spawn(b.name, [str(self.artifacts[b.name])], sandbox=True)
            try:
                p.wait(timeout=60)
            except subprocess.TimeoutExpired:
                p.kill()
        backs_declarados = [b for b in self.blocks if b.role == "back"]
        servidores, porta_back = [], self.port + 1
        for b in backs_declarados:
            porta = porta_back + len(servidores)
            if b.lang == "python":
                args = [sys.executable, str(caminhos[b.name])]
            elif b.lang == "js":
                args = ["node", str(caminhos[b.name])]
            else:  # go -> já compilado em binário por _validar
                args = [str(self.artifacts[b.name])]
            p = self._spawn(b.name, args, porta)
            time.sleep(1.2)
            if p.poll() is None:
                servidores.append((b.name, porta))
                log(b.name, f"servidor em http://127.0.0.1:{porta}")
            else:
                log(b.name, "⚠️  não subiu (terminou sozinho) - chamadas pra ele vão dar 502")
        if fronts:
            self._servir_front(fronts[0], caminhos[fronts[0].name], len(backs_declarados), servidores)
        elif servidores:
            log("cookie", "back rodando, Ctrl+C para parar")
            while any(p.poll() is None for p in self.procs):
                time.sleep(0.5)

    def _front_dir(self, b, path):
        d = self.build / "front"
        d.mkdir(exist_ok=True)
        code = path.read_text(encoding="utf-8")
        if b.lang == "html":
            (d / "index.html").write_text(code, encoding="utf-8")
        else:
            code = re.sub(r"^\s*import\s.+?;?\s*$", "", code, flags=re.M)
            code = re.sub(r"export\s+default\s+function", "function", code)
            code = re.sub(r"^\s*export\s+(default\s+\w+;?)?\s*$", "", code, flags=re.M)
            code = code.replace("</script", "<\\/script")
            (d / "index.html").write_text(
                "<!doctype html><html lang=\"pt-br\"><head><meta charset=\"utf-8\">"
                "<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">"
                f"<title>{self.app}</title>"
                "<script crossorigin src=\"https://unpkg.com/react@18.3.1/umd/react.development.js\"></script>"
                "<script crossorigin src=\"https://unpkg.com/react-dom@18.3.1/umd/react-dom.development.js\"></script>"
                "<script src=\"https://unpkg.com/@babel/standalone@7.26.4/babel.min.js\"></script>"
                "</head><body><div id=\"root\"></div>"
                "<script type=\"text/babel\" data-presets=\"react\">"
                "const {useState,useEffect,useRef,useMemo,useCallback,useReducer}=React;\n" + code +
                "\nReactDOM.createRoot(document.getElementById('root')).render(<App/>);"
                "</script></body></html>", encoding="utf-8")
        return d

    def _servir_front(self, b, path, n_backs_declarados, servidores):
        diretorio = str(self._front_dir(b, path))
        # 1 back DECLARADO no arquivo: /api/* vai direto pra ele (formato que a IA já gera),
        # mesmo que ele tenha crashado (aí dá 502 claro, em vez de confundir com outro back).
        # vários backs: /api/<nome>/* vai pro back daquele nome, com o prefixo retirado.
        modo_unico = n_backs_declarados <= 1
        nomes = {nome: porta for nome, porta in servidores}

        class H(http.server.SimpleHTTPRequestHandler):
            def __init__(s, *a, **k):
                super().__init__(*a, directory=diretorio, **k)

            def log_message(s, *a):
                pass

            def _resolver_destino(s):
                resto = s.path[len("/api"):] or "/"
                if modo_unico:
                    porta = next(iter(nomes.values()), None)
                    return porta, resto
                partes = resto.lstrip("/").split("/", 1)
                nome = partes[0]
                if nome in nomes:
                    return nomes[nome], "/" + (partes[1] if len(partes) > 1 else "")
                return None, resto

            def _proxy(s):
                porta_back, caminho = s._resolver_destino()
                if porta_back is None:
                    if modo_unico:
                        s.send_error(502, "o backend não está rodando (veja o log do terminal)")
                    else:
                        s.send_error(502, f"nenhum backend chamado '{s.path}'. Backs rodando: "
                                          f"{', '.join(nomes) or 'nenhum'}")
                    return
                ln = int(s.headers.get("Content-Length") or 0)
                body = s.rfile.read(ln) if ln else None
                hdr = {k: v for k, v in s.headers.items() if k.lower() not in ("host", "content-length")}
                req = urllib.request.Request(f"http://127.0.0.1:{porta_back}{caminho}", body, hdr, method=s.command)
                try:
                    r = urllib.request.urlopen(req, timeout=60)
                except urllib.error.HTTPError as e:
                    r = e
                except Exception as e:
                    s.send_error(502, str(e))
                    return
                data = r.read()
                s.send_response(r.status if hasattr(r, "status") else r.code)
                for k, v in r.headers.items():
                    if k.lower() not in ("transfer-encoding", "connection", "content-length"):
                        s.send_header(k, v)
                s.send_header("Content-Length", str(len(data)))
                s.end_headers()
                s.wfile.write(data)

            def do_GET(s):
                s._proxy() if s.path.startswith("/api") else super().do_GET()

            do_POST = do_PUT = do_DELETE = do_PATCH = lambda s: s._proxy()

        class S(socketserver.ThreadingMixIn, http.server.HTTPServer):
            daemon_threads, allow_reuse_address = True, True

        srv = S(("127.0.0.1", self.port), H)
        url = f"http://localhost:{self.port}"
        log("cookie", f"🍪 {self.app} no ar: {url}")
        if self.abrir:
            webbrowser.open(url)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            srv.server_close()

    def stop(self):
        for p in self.procs:
            if p.poll() is None:
                p.terminate()
        self.procs = []


def _carregar(caminho):
    path = Path(caminho)
    src = path.read_text(encoding="utf-8")
    config, blocks = parse_hibrido(src)
    if not blocks:
        raise HybridError("nenhum bloco front/back/nativo/python/js/cpp/asm/html/react encontrado")
    return path, config, blocks


def run_arquivo(caminho, no_ai=False):
    path, config, blocks = _carregar(caminho)
    HybridRunner(config, blocks, path.parent, no_ai=no_ai).executar()


def build_arquivo(caminho, no_ai=False):
    """Só traduz e compila cada bloco, sem rodar nada - pra revisar o código antes de executar.
    Devolve a lista de (nome, linguagem, caminho_do_arquivo_gerado)."""
    path, config, blocks = _carregar(caminho)
    runner = HybridRunner(config, blocks, path.parent, no_ai=no_ai)
    return [(b.name, b.lang, runner.preparar(b)) for b in blocks]


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("uso: python cookie_hybrid.py arquivo.cookiescript [--sem-ia]")
        sys.exit(1)
    try:
        run_arquivo(sys.argv[1], no_ai="--sem-ia" in sys.argv[2:])
    except HybridError as e:
        print(f"❌ {e}")
        sys.exit(1)
