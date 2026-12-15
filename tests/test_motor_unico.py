"""Comando único `cookie`: escolhe o motor nativo ou o núcleo Python sozinho."""
import os, subprocess, sys, tempfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COOKIE = os.path.join(RAIZ, "cookie.py")


def cookie(src, *extra):
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "t.cookie")
        open(p, "w", encoding="utf-8").write(src)
        r = subprocess.run([sys.executable, COOKIE, "run", p, *extra], capture_output=True, text=True, cwd=d)
        return r.returncode, r.stdout, r.stderr


def test_programa_simples_roda_no_nativo():
    rc, out, err = cookie('fn d(x) { retorna x * 2 }\nmostra(d(21))')
    assert rc == 0 and out == "42\n" and "motor" not in err


def test_tente_pega_cai_no_nucleo_python():
    rc, out, err = cookie('tente { x = 1 / 0 } pega err { mostra("tratado") }')
    assert rc == 0 and "tratado" in out and "núcleo Python" in err


def test_modulo_antigo_cai_no_nucleo_python():
    rc, out, err = cookie('r = math.somar(2, 3)\nmostra(r)')
    assert "núcleo Python" in err


def test_erro_do_usuario_no_nativo_nao_vira_fallback():
    rc, out, err = cookie('x = 1\nx = "a"')
    assert rc == 1 and "erro" in err and "núcleo Python" not in err


def test_forcar_motor_nativo_recusa_recurso_antigo():
    rc, out, err = cookie('tente { x = 1 } pega err { x = 2 }', "--motor", "nativo")
    assert rc == 1 and "ainda não existe" in err


def test_compile_gera_binario_sem_python():
    with tempfile.TemporaryDirectory() as d:
        p, exe = os.path.join(d, "a.cookie"), os.path.join(d, "a")
        open(p, "w").write('mostra("nativo")')
        subprocess.run([sys.executable, COOKIE, "compile", p, "-o", exe], check=True, capture_output=True)
        assert subprocess.run([exe], capture_output=True, text=True).stdout == "nativo\n"
