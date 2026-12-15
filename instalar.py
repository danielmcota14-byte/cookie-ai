#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
instalar.py - instalador único do CookieScript.

O que faz:
  1. `pip install -r requirements.txt` (as libs Python que a VM e a IDE usam).
  2. Confere o que falta pro modo híbrido (Node.js, g++, gcc, Go, rustc) usando
     a MESMA lista do `cookie doctor` (cookie.CHECAGENS), e instala o que faltar
     com o gerenciador de pacotes do seu sistema (winget / apt / dnf / pacman / brew).
  3. No final, roda o `cookie doctor` de verdade e mostra o resultado.

O que NÃO faz (de propósito):
  - Não instala Claude Code nem Ollama (são opcionais e pedem login/escolha de
    modelo) - use `instalar_claude_code.bat/.sh` ou `instalar_ollama.bat/.sh` pra isso.
  - Não pede nem usa privilégio de administrador escondido: no Linux/Mac, se você
    não for root, os comandos de pacote do sistema rodam com `sudo` e o sistema
    operacional é quem vai pedir sua senha, na hora, visivelmente.

Uso:
    python3 instalar.py            (ou python instalar.py no Windows)
    python3 instalar.py --so-deps-python     # só o pip install, pula o resto
"""
import argparse
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

SISTEMA = platform.system()  # "Windows", "Linux", "Darwin"


def log(msg):
    print(msg, flush=True)


def rodar(cmd, **kw):
    """Roda um comando mostrando ele na tela antes, pra nunca fazer nada escondido."""
    log(f"  $ {' '.join(cmd)}")
    try:
        r = subprocess.run(cmd, **kw)
        return r.returncode == 0
    except FileNotFoundError:
        return False


def passo_pip():
    log("\n== 1/3: dependências Python (pip install -r requirements.txt) ==")
    req = HERE / "requirements.txt"
    if not req.exists():
        log("  FALTA requirements.txt, pulando esse passo.")
        return False
    cmd = [sys.executable, "-m", "pip", "install", "-r", str(req)]
    if rodar(cmd):
        return True
    # Ambientes com Python "externally managed" (Debian/Ubuntu novos, por ex.) recusam
    # pip install fora de venv. Avisamos e tentamos --break-system-packages, mas só
    # depois de avisar, porque isso é uma mudança de comportamento real, não cosmética.
    log("  pip install falhou. Se o erro foi 'externally-managed-environment', tentando "
        "de novo com --break-system-packages (instala no Python do sistema mesmo assim)...")
    return rodar(cmd + ["--break-system-packages"])


# ---------------------------------------------------------------------------
# Mapeamento: cada dependência do CHECAGENS -> como instalar em cada gerenciador.
# Pacotes de g++/gcc vêm juntos (build-essential / MinGW), por isso são tratados
# como um único alvo "compilador_c" que cobre os dois executáveis.
# ---------------------------------------------------------------------------
ALVOS = {
    "node":  {"exe": "node", "nome": "Node.js"},
    "cc":    {"exe": "g++", "nome": "g++/gcc (compilador C/C++)"},
    "go":    {"exe": "go", "nome": "Go"},
    "rustc": {"exe": "rustc", "nome": "Rust"},
}

PKG_APT = {"node": ["nodejs", "npm"], "cc": ["build-essential"], "go": ["golang-go"], "rustc": ["rustc"]}
PKG_DNF = {"node": ["nodejs"], "cc": ["gcc-c++", "gcc"], "go": ["golang"], "rustc": ["rust"]}
PKG_PACMAN = {"node": ["nodejs", "npm"], "cc": ["base-devel"], "go": ["go"], "rustc": ["rust"]}
PKG_BREW = {"node": ["node"], "cc": None, "go": ["go"], "rustc": ["rust"]}  # cc = Xcode CLT, não brew
PKG_WINGET = {  # IDs do winget; não testei num Windows de verdade, ver aviso abaixo
    "node": ["OpenJS.NodeJS.LTS"],
    "cc": ["BrechtSanders.WinLibs.POSIX.UCRT"],
    "go": ["GoLang.Go"],
    "rustc": ["Rustlang.Rustup"],
}


def faltando():
    return {chave for chave, info in ALVOS.items() if not shutil.which(info["exe"])}


def passo_sistema(pular_confirmacao=False):
    log("\n== 2/3: Node.js / g++ & gcc / Go / rustc ==")
    alvos_faltando = faltando()
    if not alvos_faltando:
        log("  Já tem tudo instalado, nada a fazer aqui.")
        return True

    nomes = ", ".join(ALVOS[a]["nome"] for a in alvos_faltando)
    log(f"  Faltando: {nomes}")

    if SISTEMA == "Windows":
        return _instalar_windows(alvos_faltando)
    if SISTEMA == "Darwin":
        return _instalar_mac(alvos_faltando)
    if SISTEMA == "Linux":
        return _instalar_linux(alvos_faltando)

    log(f"  Sistema '{SISTEMA}' não reconhecido - instale manualmente: {nomes}")
    return False


def _instalar_windows(alvos):
    if not shutil.which("winget"):
        log("  'winget' não encontrado (vem com o Windows 10/11 atualizado). "
            "Sem ele, instale manualmente:")
        for a in alvos:
            log(f"    - {ALVOS[a]['nome']}")
        return False
    log("  AVISO: os IDs de pacote do winget abaixo não foram testados num Windows real "
        "neste ambiente (aqui só tenho Linux). Se algum 'winget install' abaixo der "
        "'No package found', me avisa o nome exato que aparecer na sua tela do winget "
        "que eu troco o ID.")
    ok = True
    for a in alvos:
        for pkg_id in PKG_WINGET[a]:
            ok &= rodar(["winget", "install", "-e", "--id", pkg_id,
                         "--accept-package-agreements", "--accept-source-agreements"])
    log("  Feche e abra o terminal de novo depois disso (o PATH só atualiza num terminal novo).")
    return ok


def _apt_sudo_prefix():
    return [] if os.geteuid() == 0 else ["sudo"]


def _instalar_linux(alvos):
    gerenciador = None
    for nome, exe in (("apt", "apt-get"), ("dnf", "dnf"), ("pacman", "pacman")):
        if shutil.which(exe):
            gerenciador = nome
            break
    if gerenciador is None:
        log("  Não achei apt/dnf/pacman. Instale manualmente: "
            + ", ".join(ALVOS[a]["nome"] for a in alvos))
        return False

    tabela = {"apt": PKG_APT, "dnf": PKG_DNF, "pacman": PKG_PACMAN}[gerenciador]
    pacotes = []
    for a in alvos:
        pacotes += tabela.get(a) or []
    pacotes = sorted(set(pacotes))
    if not pacotes:
        return True

    prefixo = _apt_sudo_prefix()
    if prefixo and not shutil.which("sudo"):
        log("  Preciso de privilégio de root pra instalar pacotes do sistema, e não achei "
            "'sudo'. Rode este instalador como root, ou instale manualmente: "
            + ", ".join(pacotes))
        return False

    log(f"  Gerenciador detectado: {gerenciador}")
    ok = True
    if gerenciador == "apt":
        ok &= rodar(prefixo + ["apt-get", "update", "-qq"])
        ok &= rodar(prefixo + ["apt-get", "install", "-y"] + pacotes)
    elif gerenciador == "dnf":
        ok &= rodar(prefixo + ["dnf", "install", "-y"] + pacotes)
    elif gerenciador == "pacman":
        ok &= rodar(prefixo + ["pacman", "-S", "--noconfirm"] + pacotes)
    return ok


def _instalar_mac(alvos):
    if not shutil.which("brew"):
        log("  'brew' (Homebrew) não encontrado. Instale em https://brew.sh e rode de novo, "
            "ou instale manualmente: " + ", ".join(ALVOS[a]["nome"] for a in alvos))
        return False
    ok = True
    if "cc" in alvos:
        log("  g++/gcc no Mac vêm das 'Command Line Tools' da Apple, não do Homebrew:")
        ok &= rodar(["xcode-select", "--install"])
        alvos = alvos - {"cc"}
    pacotes = []
    for a in alvos:
        pacotes += PKG_BREW.get(a) or []
    pacotes = sorted(set(pacotes))
    if pacotes:
        ok &= rodar(["brew", "install"] + pacotes)
    return ok


def passo_resumo():
    log("\n== 3/3: resumo (cookie doctor) ==")
    import cookie
    args = argparse.Namespace()
    return cookie.cmd_doctor(args) == 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--so-deps-python", action="store_true",
                    help="só instala as libs Python, pula Node/g++/gcc/Go/rustc")
    args = p.parse_args()

    log(f"CookieScript - instalador  |  {SISTEMA}\n")
    ok_pip = passo_pip()
    ok_sistema = True if args.so_deps_python else passo_sistema()
    ok_final = passo_resumo()

    log("\n" + "=" * 50)
    if ok_final:
        log("Tudo pronto. Rode:  cookie doctor   (ou cookie.bat/cookie.sh doctor)")
    else:
        log("Ainda falta algo (veja o 'cookie doctor' acima). Instale manualmente o que "
            "estiver marcado FALTA e rode este instalador de novo - ele pula o que já "
            "está instalado.")
        if not ok_pip or not ok_sistema:
            log("Também ocorreu pelo menos um erro durante a instalação automática, "
                "veja os comandos acima que falharam.")
    return 0 if ok_final else 1


if __name__ == "__main__":
    sys.exit(main())
