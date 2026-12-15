"""Módulos portados para o nativo: texto, arquivo, tempo, matemática, entrada. Tudo sob ASan+LSan."""
import os, subprocess, sys, tempfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CC = os.path.join(RAIZ, "cookiec.py")


def roda(src, entrada="", san=True):
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "t.cookie")
        open(p, "w", encoding="utf-8").write(src.replace("@DIR@", d))
        exe = os.path.join(d, "t")
        extra = ["--sanitizar"] if san else []
        r = subprocess.run([sys.executable, CC, "build", p, "-o", exe, *extra], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        r = subprocess.run([exe], input=entrada, capture_output=True, text=True)
        return r.returncode, r.stdout, r.stderr


def ok(src, esperado, entrada=""):
    rc, out, err = roda(src, entrada)
    assert rc == 0, err[-1500:]
    assert out == esperado


def test_textos():
    ok('''s = "  Olá Mundo  "
t = aparar(s)
mostra(maiusculas(t), minusculas(t), contem(t, "Mun"), comeca_com(t, "Ol"), termina_com(t, "x"))
mostra(posicao(t, "Mun"), posicao(t, "zzz"), fatia("abcdef", 1, 4), repetir("ab", 3))
mostra(substituir("a-b-c", "-", "+"), substituir("aaa", "a", "bb"), substituir("x", "", "y"))
''', "OLá MUNDO olá mundo verdadeiro verdadeiro falso\n5 -1 bcd ababab\na+b+c bbbbbb x\n")  # maiúsculas só ASCII


def test_dividir_e_juntar():
    ok('''p = dividir("um,dois,,tres", ",")
mostra(tamanho(p), p)
mostra(juntar(p, " | "))
mostra(juntar(dividir("", ","), "-") == "")
''', "4 [um, dois, , tres]\num | dois |  | tres\nverdadeiro\n")


def test_arquivos():
    ok('''c = "@DIR@/a.txt"
mostra(existe_arquivo(c))
escrever_arquivo(c, "linha1\\nlinha2")
mostra(existe_arquivo(c), tamanho(ler_arquivo(c)), dividir(ler_arquivo(c), "\\n"))
''', "falso\nverdadeiro 13 [linha1, linha2]\n")


def test_conversoes_matematica_entrada():
    ok('''mostra(inteiro("42") + 1, real("2.5") * 2, piso(2.7), teto(2.1), arredondar(2.5), potencia(2, 0.5) > 1.41, pi() > 3.14)
nome = entrada("nome? ")
mostra("oi, " + nome + "!")
''', "43 5.0 2 3 3 verdadeiro verdadeiro\nnome? oi, Ana!\n", entrada="Ana\n")


def test_erros_seguros():
    for src, msg in [('mostra(inteiro("abc"))', "não é um inteiro"),
                     ('mostra(ler_arquivo("/nao/existe"))', "não consegui abrir"),
                     ('mostra(fatia("abc", 2, 9))', "fora do texto"),
                     ('mostra(dividir("a", ""))', "separador vazio")]:
        rc, out, err = roda(src, san=False)
        assert rc == 101 and msg in err, (src, err)


def test_dormir_e_tempo():
    ok('t0 = agora_unix()\ndormir(0.05)\nmostra(agora_unix() - t0 >= 0.04)', "verdadeiro\n")
