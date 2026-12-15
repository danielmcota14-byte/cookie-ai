import os, subprocess, sys, tempfile
import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CC = os.path.join(RAIZ, "cookiec.py")


def roda(src, *args):
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "t.cookie")
        open(p, "w", encoding="utf-8").write(src)
        r = subprocess.run([sys.executable, CC, "run", p, "--", *args], capture_output=True, text=True)
        return r.returncode, r.stdout, r.stderr


def ok(src, esperado):
    rc, out, err = roda(src)
    assert rc == 0, err
    assert out == esperado


def test_aritmetica_e_tipos():
    ok('mostra(7 / 2, 7 % 3, 2 ** 10, 2 ** 0.5 > 1.41, div(7, 2), -3 + 1)', "3.5 1 1024 verdadeiro 3 -2\n")

def test_interpolacao_e_texto():
    ok('x = 3\nmostra("x=${x} e ${x * 1.5} ${x > 2}")\nmostra("a" + "b", tamanho("olá"))', "x=3 e 4.5 verdadeiro\nab 4\n")

def test_recursao_especializada_por_tipo():
    ok('fn f(n) { se n < 2 { retorna n }\n retorna f(n - 1) + f(n - 2) }\nmostra(f(20), f(10.0))', "6765 55.0\n")

def test_vetores_e_para():
    ok('v = [1, 2, 3]\nadicionar(v, 4)\nv[0] = 10\ns = 0\npara x em v { s += x }\nmostra(v, s, tamanho(v), v + [9])',
       "[10, 2, 3, 4] 19 4 [10, 2, 3, 4, 9]\n")

def test_intervalo_parar_continuar():
    ok('s = 0\npara i em intervalo(10) {\n se i % 2 == 0 { continuar }\n se i > 7 { parar }\n s += i }\nmostra(s)\n'
       'para i em intervalo(3, 0, -1) { mostra(i) }', "16\n3\n2\n1\n")

def test_enquanto_e_curto_circuito():
    ok('v = [1]\ni = 5\nse i < 1 e v[i] > 0 { mostra("não") } senao { mostra("curto-circuito ok") }', "curto-circuito ok\n")

def test_sem_retorno_e_funcao_void():
    ok('fn diz(x) { mostra("oi", x) }\ndiz(1)\ndiz("a")', "oi 1\noi a\n")

# ── segurança: aborta com mensagem, nunca corrompe memória ──
@pytest.mark.parametrize("src,msg", [
    ('v = [1, 2]\nmostra(v[2])', "fora do vetor"),
    ('v = [1, 2]\nv[-1] = 0', "fora do vetor"),
    ('mostra(div(1, 0))', "divisão por zero"),
    ('mostra(9223372036854775807 + 1)', "estouro"),
    ('x = 3037000500\nmostra(x * x)', "estouro"),
    ('mostra(2 ** 64)', "estouro"),
])
def test_erros_de_execucao(src, msg):
    rc, out, err = roda(src)
    assert rc == 101 and msg in err

@pytest.mark.parametrize("src,msg", [
    ('mostra(y)', "não definida"),
    ('x = 1\nx = "a"', "esperava inteiro"),
    ('mostra(1 + "a")', "não vale"),
    ('se 1 { mostra(1) }', "lógica"),
    ('x = []', "vetor vazio"),
    ('parar', "fora de laço"),
    ('fn f(a) { retorna a }\nmostra(f(1, 2))', "espera 1"),
    ('tente { x = 1 } pega e { x = 2 }', "ainda não existe"),
])
def test_erros_de_compilacao_tem_linha(src, msg):
    rc, out, err = roda(src)
    assert rc == 1 and msg in err and ":" in err

def test_exemplos_rodam():
    for nome, trecho in [("controle", "área: 50 10.0"), ("primos", "664579")]:
        r = subprocess.run([sys.executable, CC, "run", os.path.join(RAIZ, "exemplos", "nativo", nome + ".cookie")],
                           capture_output=True, text=True)
        assert r.returncode == 0 and trecho in r.stdout

def test_binario_nao_depende_de_python():
    with tempfile.TemporaryDirectory() as d:
        src, exe = os.path.join(d, "a.cookie"), os.path.join(d, "a")
        open(src, "w").write('mostra("nativo")')
        subprocess.run([sys.executable, CC, "build", src, "-o", exe], check=True, capture_output=True)
        libs = subprocess.run(["ldd", exe], capture_output=True, text=True).stdout
        assert "python" not in libs.lower()
        assert subprocess.run([exe], capture_output=True, text=True).stdout == "nativo\n"
