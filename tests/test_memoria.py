"""Memória automática: sem vazamento, sem uso-após-liberação, sem NULL.
Roda sob AddressSanitizer + LeakSanitizer (--sanitizar)."""
import os, resource, subprocess, sys, tempfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CC = os.path.join(RAIZ, "cookiec.py")


def compila(src, d, extra=()):
    p = os.path.join(d, "t.cookie")
    open(p, "w", encoding="utf-8").write(src)
    exe = os.path.join(d, "t")
    r = subprocess.run([sys.executable, CC, "build", p, "-o", exe, *extra], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return exe


def san(src):
    with tempfile.TemporaryDirectory() as d:
        exe = compila(src, d, ["--sanitizar"])
        r = subprocess.run([exe], capture_output=True, text=True,
                           env={**os.environ, "ASAN_OPTIONS": "detect_leaks=1"})
        assert r.returncode == 0, r.stderr[-2000:]
        return r.stdout


def test_textos_e_funcoes_sem_vazamento():
    out = san('''
fn rep(s, n) {
  r = ""
  para i em intervalo(n) { r = r + s }
  retorna r
}
fn pegar(v, i) { retorna v[i] }
a = rep("ab", 3)
b = a + "!" + texto(42)
v = ["x", b, rep("z", 2)]
adicionar(v, "fim")
v[0] = rep("q", 4)
mostra(a, b, v, pegar(v, 1), tamanho(v))
para t em v { se tamanho(t) == 4 { mostra("achei", t) } }
''')
    assert out == "ababab ababab!42 [qqqq, ababab!42, zz, fim] ababab!42 4\nachei qqqq\n"


def test_retorno_dentro_de_laco_sobre_vetor():
    out = san('''
fn primeiro_longo(v) {
  para s em v { se tamanho(s) > 2 { retorna s + "?" } }
  retorna "nenhum"
}
mostra(primeiro_longo(["a", "bbb", "cc"]), primeiro_longo(["a"]))
''')
    assert out == "bbb? nenhum\n"


def test_vetor_retornado_e_reatribuido():
    out = san('''
fn crescer(n) {
  v = [0]
  para i em intervalo(1, n) { adicionar(v, i * i) }
  retorna v
}
x = crescer(5)
x = crescer(3)
y = x + crescer(2)
mostra(x, y)
''')
    assert out == "[0, 1, 4] [0, 1, 4, 0, 1]\n"


def test_variavel_sem_valor_e_segura():
    # 's' e 'v' só recebem valor dentro do 'se' que não roda: valores padrão vazios, nunca NULL
    out = san('''
se 1 > 2 { s = "x"
 v = [1] }
mostra("[" + s + "]", tamanho(v))
''')
    assert out == "[] 0\n"


def test_adicionar_em_vetor_sem_valor_aborta():
    with tempfile.TemporaryDirectory() as d:
        exe = compila('se 1 > 2 { v = [1] }\nadicionar(v, 3)', d)
        r = subprocess.run([exe], capture_output=True, text=True)
        assert r.returncode == 101 and "sem valor" in r.stderr


def test_memoria_constante_em_laco_longo():
    """Milhões de textos/vetores temporários: o pico não pode crescer com o número de iterações."""
    src = '''
fn f(i) { retorna "n=" + texto(i) + "!" }
total = 0
para i em intervalo(argumento(10)) {
  s = f(i)
  v = [i, i + 1]
  total += tamanho(s) + tamanho(v)
}
mostra(total)
'''
    with tempfile.TemporaryDirectory() as d:
        exe = compila(src, d)

        def pico(n):
            p = subprocess.Popen([exe, str(n)], stdout=subprocess.PIPE)
            _, _, ru = os.wait4(p.pid, 0)
            return ru.ru_maxrss  # KB no Linux

        curto, longo = pico(10_000), pico(5_000_000)
        assert longo < curto + 2_000, f"pico cresceu de {curto} para {longo} KB: vazando"
