#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
cookie - ponto de entrada único da linguagem CookieScript.

    cookie run arquivo.cookiescript     roda o arquivo (detecta sozinho o estilo)
    cookie ide                          abre a IDE web com chat (localhost:8080)
    cookie doctor                       confere o que está instalado
    cookie init [arquivo]               cria um exemplo pra começar
"""
import argparse, io, os, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

# Lista única de dependências externas do runtime híbrido. instalar.py usa a mesma lista
# pra saber o que instalar, então nunca ficam dessincronizadas.
CHECAGENS = [("Node.js", "node", "back/front em JS"),
             ("g++", "g++", "bloco nativo em C++"),
             ("gcc", "gcc", "bloco nativo em Assembly"),
             ("Go", "go", "bloco back em Go"),
             ("rustc", "rustc", "bloco nativo em Rust")]

EXEMPLO_CLASSICO = '''// Exemplo clássico de CookieScript: comandos linha a linha.
filesystem.escrever_arquivo(caminho="ola.txt", conteudo="CookieScript rodou!")
hash = crypto.hash_sha256(dados="cookiescript")
filesystem.escrever_arquivo(caminho="hash.txt", conteudo=hash)
'''

EXEMPLO_HIBRIDO = '''// Exemplo híbrido: a IA (DeepSeek local) traduz cada bloco.
app "Ola Cookie"
porta 3000

nativo "soma" { imprima a soma dos números de 1 a 100 }

back "api" {
  servidor com a rota GET /api/ola que devolve {"msg": "Olá do backend!"}
  e a rota GET /api/soma que roda o binário nativo "soma" e devolve a saída
}

front "tela" {
  página bonita com um botão "Falar com o backend"
  que chama /api/ola e /api/soma e mostra as respostas
}
'''


EXEMPLO_NUCLEO = '''// Núcleo único: compute (GPU) + backend + frontend no mesmo arquivo.
app "Meu App" porta 3000
kernel brilho(x) = seno(x * 6.28) ** 2 + raiz(x) * 0.5   // vira UM kernel fundido
dados = fixa(lin(0, 1, 1_000_000))                          // fica no dispositivo

rota GET /api/media { retorna {"media": media(brilho(dados))} }

tela "/" {
  titulo "Meu App"
  botao "Calcular" -> /api/media
}
'''


def _eh_nucleo(path, src: str) -> bool:
    """Linguagem nova: extensão .cookie, ou palavras que só ela tem (kernel/rota/tela)."""
    return path.suffix == ".cookie" or bool(re.search(r"^\s*(kernel|rota|tela)\b", src, re.M))


def _eh_hibrido(src: str) -> bool:
    from cookie_hybrid import tem_blocos_hibridos
    return tem_blocos_hibridos(src)


# Recursos que só o núcleo Python tem (por enquanto): servidor/tela, GPU/tensor, módulos, tente/pega.
RECURSOS_ANTIGOS = re.compile(
    r"^\s*(kernel|rota|tela|app|back|front|nativo)\b|\btente\b"
    r"|\b(fixa|lin|amostra|onde|info)\s*\("
    r"|\b(filesystem|network|crypto|python|database|math|time|string|json|encoding|xml|logging|system|html|webservice)\s*\.\s*\w+",
    re.M)


def _rodar_nativo(path, src, args):
    """Tenta o motor nativo. Retorna (código_de_saída, None) se rodou,
    ou (None, motivo) se o programa precisa do núcleo antigo / não compila."""
    import cookiec, shutil, subprocess, tempfile
    try:
        codigo = cookiec.compilar(src)
    except cookiec.CkError as e:
        msg = f"{path.name}:{e.line}: erro: {e.msg}"
        usa_antigo = RECURSOS_ANTIGOS.search(src) or ("função '" in e.msg and "não definida" in e.msg)
        return None, (msg, bool(usa_antigo))
    if not (shutil.which("gcc") or shutil.which("clang") or shutil.which("cc")):
        return None, ("falta gcc/clang para gerar o binário nativo (rode: cookie doctor)", True)
    d = tempfile.mkdtemp(prefix="cookie_nativo_")
    try:
        exe = os.path.join(d, "prog")
        cookiec.gerar_binario(codigo, exe, rapido=True)
        return subprocess.run([exe, *getattr(args, "args", [])]).returncode, None
    finally:
        shutil.rmtree(d, ignore_errors=True)


def cmd_compile(args):
    import cookiec
    out = args.saida or str(Path(args.arquivo).with_suffix(""))
    cookiec.build(args.arquivo, out, rapido=True)
    print(f"binário nativo: {out}")
    return 0


def cmd_run(args):
    path = Path(args.arquivo)
    if not path.exists():
        print(f"❌ arquivo não encontrado: {path}")
        return 1
    src = path.read_text(encoding="utf-8")
    motor = getattr(args, "motor", "auto")
    if path.suffix == ".cookie" and motor in ("auto", "nativo"):
        rc, motivo = _rodar_nativo(path, src, args)
        if rc is not None:
            return rc
        msg, usa_antigo = motivo
        if motor == "nativo" or not usa_antigo:
            print(f"❌ {msg}", file=sys.stderr)
            return 1
        print(f"[motor: núcleo Python — este programa usa recursos que o nativo ainda não tem]", file=sys.stderr)
    if _eh_nucleo(path, src):
        import cookie_lang
        try:
            cookie_lang.executar(src)
            return 0
        except cookie_lang.CookieErro as e:
            print(f"❌ {path.name}, {e}")
            return 1
    if _eh_hibrido(src):
        from cookie_hybrid import run_arquivo, HybridError
        try:
            run_arquivo(path, no_ai=args.sem_ia)
            return 0
        except HybridError as e:
            print(f"❌ {e}")
            return 1
        except KeyboardInterrupt:
            return 0
    else:
        from cookiescript_vm import CookieScriptVM, CookieScriptError
        vm = CookieScriptVM()
        try:
            vm.executar(src)
            return 0
        except CookieScriptError as e:
            print(f"❌ {path.name}, {e}")
            return 1
        except Exception as e:
            print(f"❌ erro ao executar '{path.name}': {e}")
            return 1


def cmd_build(args):
    from cookie_hybrid import build_arquivo, HybridError
    try:
        for nome, lang, caminho in build_arquivo(args.arquivo, no_ai=args.sem_ia):
            print(f"  {nome:12} {lang:7} -> {caminho}")
        return 0
    except HybridError as e:
        print(f"❌ {e}")
        return 1


def cmd_ide(args):
    os.chdir(HERE)
    os.environ.setdefault("PORT", str(args.porta))
    import cookie_ide_app
    cookie_ide_app.main() if hasattr(cookie_ide_app, "main") else None


def cmd_bench(args):
    import cookie_tensor
    cookie_tensor.bench(args.n)
    return 0


def cmd_doctor(args):
    import platform, shutil, subprocess
    print(f"CookieScript  |  {platform.system()}\n")
    ok = True
    checagens = [("Python", sys.executable, "VM e backend")] + CHECAGENS
    for label, exe, why in checagens:
        found = shutil.which(exe) or (exe if os.path.exists(exe) else None)
        print(f"  {'OK   ' if found else 'FALTA'}  {label:8} ({why})  {found or ''}")
        ok &= bool(found)
    try:
        import torch, transformers  # noqa
        from cookie_ai import _local_ai_enabled, CookieAIGenerator
        estado = "ligada" if _local_ai_enabled() else "desligada (DISABLE_LOCAL_AI=1)"
        print(f"  OK     IA local (DeepSeek): {estado}, modelo {CookieAIGenerator.DEEPSEEK_MODEL}")
    except ImportError:
        print("  FALTA  IA local: rode `pip install -r requirements.txt` (baixa torch/transformers)")
        ok = False
    try:
        import cookie_tensor
        i = cookie_tensor.info()
        print(f"  OK     Núcleo CookieScript: {i['backend']} em {i['dispositivo']} ({i['precisao']}), "
              f"fusão em kernel: {'sim' if i['fusao_em_kernel'] else 'não (só cupy)'}")
    except Exception as e:
        print(f"  FALTA  Núcleo CookieScript: {e}")
    print("\nReact e HTML no modo híbrido rodam no navegador (CDN: precisa de internet).")
    return 0 if ok else 1


def cmd_init(args):
    destino = Path(args.arquivo)
    if destino.exists() and not args.forcar:
        print(f"já existe: {destino} (use --forcar para sobrescrever)")
        return 1
    conteudo = EXEMPLO_NUCLEO if destino.suffix == ".cookie" else EXEMPLO_HIBRIDO if args.hibrido else EXEMPLO_CLASSICO
    destino.write_text(conteudo, encoding="utf-8")
    print(f"criado {destino}  ->  cookie run {destino}")
    return 0


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="cookie", description="CookieScript - linguagem híbrida")
    sub = ap.add_subparsers(dest="cmd")

    r = sub.add_parser("run", help="roda um arquivo .cookiescript (clássico ou híbrido)")
    r.add_argument("arquivo")
    r.add_argument("--sem-ia", action="store_true", help="recusa traduzir blocos híbridos sem IA")
    r.add_argument("--motor", choices=["auto", "nativo", "python"], default="auto",
                   help="auto: nativo quando o programa cabe nele, senão núcleo Python")
    r.add_argument("args", nargs="*", help="argumentos passados ao programa nativo")
    r.set_defaults(func=cmd_run)

    c = sub.add_parser("compile", help="gera um binário nativo de um .cookie (sem Python)")
    c.add_argument("arquivo")
    c.add_argument("-o", "--saida")
    c.set_defaults(func=cmd_compile)

    b = sub.add_parser("build", help="só traduz/compila os blocos híbridos (não executa) pra revisar antes")
    b.add_argument("arquivo")
    b.add_argument("--sem-ia", action="store_true")
    b.set_defaults(func=cmd_build)

    i = sub.add_parser("ide", help="abre a IDE web (chat + editor) em localhost")
    i.add_argument("--porta", type=int, default=8080)
    i.set_defaults(func=cmd_ide)

    be = sub.add_parser("bench", help="mede fusão de kernels: op-a-op x fundido (use na sua GPU)")
    be.add_argument("--n", type=int, default=None, help="tamanho do vetor (padrão 10 milhões)")
    be.set_defaults(func=cmd_bench)

    d = sub.add_parser("doctor", help="confere o que está instalado")
    d.set_defaults(func=cmd_doctor)

    n = sub.add_parser("init", help="cria um arquivo de exemplo")
    n.add_argument("arquivo", nargs="?", default="ola.cookiescript")
    n.add_argument("--hibrido", action="store_true", help="exemplo com front/back/nativo")
    n.add_argument("--forcar", action="store_true")
    n.set_defaults(func=cmd_init)

    a = ap.parse_args(argv)
    if not getattr(a, "cmd", None):
        ap.print_help()
        return 0
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
