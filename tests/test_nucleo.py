# -*- coding: utf-8 -*-
"""Testes do núcleo único: linguagem (cookie_lang) + motor de tensores (cookie_tensor)."""
import json, threading, urllib.request
import numpy as np
import pytest

import cookie_lang as cl
import cookie_tensor as tz


def roda(src):
    """Executa e devolve o ambiente (variáveis do programa)."""
    return cl.executar(src, servir=False).env


# ------------------------------------------------------------------ linguagem ----
def test_aritmetica_e_precedencia():
    env = roda("a = 2 + 3 * 4\nb = -2 ** 2\nc = (2 + 3) * 4\nd = 7 % 4")
    assert (env["a"], env["b"], env["c"], env["d"]) == (14, -4, 20, 3)


def test_controle_de_fluxo_e_funcoes():
    env = roda("""
fn fat(n) { se n <= 1 { retorna 1 } retorna n * fat(n - 1) }
soma_ = 0
para i em intervalo(5) { soma_ += i }
k = 0
enquanto k < 3 { k += 1 }
se k == 3 { r = "tres" } senao se k == 4 { r = "quatro" } senao { r = "outro" }
f5 = fat(5)
""")
    assert (env["f5"], env["soma_"], env["k"], env["r"]) == (120, 10, 3, "tres")


def test_funcao_altera_global_e_param_default():
    env = roda("contador = 0\nfn inc(n = 2) { contador += n }\ninc()\ninc(5)")
    assert env["contador"] == 7


def test_interpolacao_e_escape():
    env = roda('nome = "Ana"\nx = 3\nt = "Olá ${nome}, ${x * 2} \\"ok\\" \\${literal}"')
    assert env["t"] == 'Olá Ana, 6 "ok" ${literal}'


def test_listas_dicts_indices_e_argumentos_nomeados():
    env = roda('l = [1, 2, 3]\nd = {"a": 1,\n "b": [l[0], l[-1]]}\nfat = l[1:]\nj = json({"x": 1}, indent=2)')
    assert env["d"] == {"a": 1, "b": [1, 3]} and env["fat"] == [2, 3] and '"x": 1' in env["j"]


def test_tente_pega_traduz_erro():
    env = roda("tente { x = 1 / 0 } pega err { m = texto(err) }")
    assert env["m"] == "divisão por zero"


def test_nomes_reservados_do_python_sao_aceitos():
    env = roda("class = 5\nlambda = class + 1")
    assert env["lambda_"] == 6


def test_e_ou_nao_com_curto_circuito():
    env = roda("fn vazio_ou(x) { retorna tamanho(x) == 0 ou x[0] > 1 }\nl = []\nok = vazio_ou(l)")
    assert env["ok"] is True


def test_comentarios_estilo_js_e_python():
    assert roda("a = 1 // c1\n# c2\nb = a + 1")["b"] == 2


def test_erro_informa_linha_do_cookie():
    with pytest.raises(cl.CookieErro) as e:
        roda("a = 1\nb = 2\nc = a / 0\n")
    assert e.value.linha == 3 and "divisão por zero" in str(e.value)


def test_erro_de_sintaxe_informa_linha():
    with pytest.raises(cl.CookieErro) as e:
        roda("a = 1\nse a == 1 {\n  b = \n}\n")
    assert e.value.linha in (3, 4)


def test_variavel_inexistente_tem_mensagem_amigavel():
    with pytest.raises(cl.CookieErro) as e:
        roda("x = nao_existe + 1")
    assert "nao_existe" in str(e.value) and "não existe" in str(e.value)


def test_alias_ingles_do_legado():
    env = roda("n = 0\nfor i in [1,2,3] { if i > 1 { n += i } }\nwhile n < 10 { n += 1 }")
    assert env["n"] == 10


def test_usar_modulo_python():
    assert roda('usar "math" como m\nr = m.floor(2.7)')["r"] == 2


# --------------------------------------------------------------------- tensor ----
def ref(n=1000):
    return tz.lin(0, 1, n), np.linspace(0, 1, n, dtype=np.float32)


def test_expressao_fundida_bate_com_numpy():
    x, h = ref()
    y = tz.onde(tz.seno(x * 6.28) ** 2 + tz.raiz(x) * 0.5 > 0.8, x * 2, -x)
    r = np.where(np.sin(h * np.float32(6.28)) ** 2 + np.sqrt(h) * 0.5 > 0.8, h * 2, -h)
    assert np.allclose(tz.lista(y), r, atol=1e-5)


def test_reducoes_e_escalares_misturados():
    x, h = ref()
    assert float(tz.soma(x * x)) == pytest.approx(float((h.astype(np.float64) ** 2).sum()), rel=1e-5)
    assert float(tz.maximo(x * 3)) == pytest.approx(3.0)
    assert float(tz.minimo(x - 5)) == pytest.approx(-5.0)
    assert float(tz.media(x > 0.25)) == pytest.approx(0.75, abs=1e-3)
    assert np.allclose(tz.lista(x - tz.media(x)), h - h.mean(), atol=1e-5)    # reduz dentro de expressão vetorial
    assert float(tz.soma(x) / tz.tamanho(x) + 1) == pytest.approx(1.5, abs=1e-4)


@pytest.mark.parametrize("bloco", [7, 64, 1 << 16])
def test_fronteira_de_blocos(bloco):
    B = tz.backend()
    if B.nome != "numpy": pytest.skip("blocos só na CPU")
    antigo, B.bloco = B.bloco, bloco
    try:
        x, h = ref(1000)       # 1000 não é múltiplo de 7 nem de 64
        assert np.allclose(tz.lista(tz.seno(x) * 2 + 1), np.sin(h) * 2 + 1, atol=1e-5)
        assert float(tz.soma(tz.seno(x) * 2 + 1)) == pytest.approx(float((np.sin(h.astype(np.float64)) * 2 + 1).sum()), rel=1e-4)
    finally:
        B.bloco = antigo


def test_reuso_de_buffer_nao_corrompe_argumentos():
    x, h = ref()
    z = (x + 1) * (x + 1) - (x + 1) * 0.5
    assert np.allclose(tz.lista(z), (h + 1) * (h + 1) - (h + 1) * 0.5, atol=1e-5)
    w = tz.onde(x > 0.5, x - 1, x + 1)       # where nunca escreve sobre os próprios argumentos
    assert np.allclose(tz.lista(w), np.where(h > 0.5, h - 1, h + 1), atol=1e-6)


def test_subexpressoes_repetidas_sao_calculadas_uma_vez():
    x, _ = ref()
    onda = lambda: tz.seno(x * 2.0) ** 2
    y = tz.onde(onda() > 0.5, onda() * 2, onda())
    prog, *_ = tz._planejar(y, None)
    assert sum(1 for op, _ in prog if op == "sin") == 1


def test_segundo_consumo_materializa():
    x, _ = ref()
    y = tz.seno(x) * 3
    tz.media(y); float(tz.media(y)); assert y.op == "mul"       # 1º uso: segue lazy
    float(tz.maximo(y)); assert y.op == "leaf"                  # 2º uso: calculado e guardado


def test_laco_longo_nao_estoura_recursao():
    a = tz.lin(0, 1, 100)
    for _ in range(2000): a = a * 0.999 + 0.001
    assert len(tz.amostra(a, 3)) == 3


def test_amostra_calcula_so_o_pedaco(monkeypatch):
    x, _ = ref(10_000)
    vistos = []
    original = tz._rodar
    monkeypatch.setattr(tz, "_rodar", lambda B, prog, kinds, ins, tags, plano, n, red: (vistos.append(n), original(B, prog, kinds, ins, tags, plano, n, red))[1])
    tz.amostra(tz.seno(x) * 2, 5)
    assert vistos == [5]


def test_tamanhos_incompativeis_dao_erro_claro():
    with pytest.raises(TypeError, match="tamanhos diferentes"):
        tz.lin(0, 1, 3) + tz.lin(0, 1, 4)


def test_reducoes_de_listas_comuns():
    assert (tz.soma([1, 2, 3]), tz.media([1, 2, 3]), tz.maximo([4, 9]), tz.onde(True, 1, 2)) == (6, 2, 9, 1)


# ----------------------------------------------------------------- app/servidor ----
APP = '''
app "T" porta 0
kernel dobro(x) = x * 2
v = fixa(lin(0, 1, 1000))
total = 0
rota GET /api/media { retorna {"m": media(dobro(v)), "f": q.f ou 1} }
rota POST /api/soma { total += q.n; retorna {"total": total} }
rota GET /api/item/:id { retorna {"id": q.id} }
rota GET /api/erro { retorna 1 / 0 }
rota GET /api/vetor { retorna dobro(v) }
tela "/" {
  titulo "Oi"
  botao "Ir" -> /api/media
  entrada f "freq"
}
'''


@pytest.fixture(scope="module")
def srv():
    est = cl.executar(APP, bloquear=False)
    t = threading.Thread(target=est.srv.serve_forever, daemon=True); t.start()
    yield f"http://127.0.0.1:{est.srv.server_address[1]}"
    est.srv.shutdown(); est.srv.server_close()


def get(url, **kw):
    rq = urllib.request.Request(url, **kw)
    try:
        with urllib.request.urlopen(rq) as r: return r.status, json.loads(r.read()), r.headers
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read()), e.headers


def test_rota_get_com_query_e_tensor(srv):
    s, j, h = get(srv + "/api/media?f=2.5")
    assert s == 200 and j["m"] == pytest.approx(1.0, abs=1e-3) and j["f"] == 2.5 and float(h["X-Cookie-Ms"]) >= 0


def test_rota_post_json_e_estado_global(srv):
    for esperado in (3, 5):
        corpo = json.dumps({"n": esperado - (0 if esperado == 3 else 3)}).encode()
        s, j, _ = get(srv + "/api/soma", data=corpo, headers={"Content-Type": "application/json"}, method="POST")
        assert s == 200 and j["total"] == esperado


def test_parametro_de_caminho_e_404(srv):
    assert get(srv + "/api/item/42")[1] == {"id": 42}
    assert get(srv + "/nada")[0] == 404


def test_erro_vira_500_com_linha(srv):
    s, j, _ = get(srv + "/api/erro")
    assert s == 500 and j["erro"] == "divisão por zero" and j["linha"] == 9


def test_vetor_nunca_e_serializado_inteiro(srv):
    s, j, _ = get(srv + "/api/vetor")
    assert j == {"tipo": "vetor", "n": 1000, "amostra": pytest.approx([0, 0.002002, 0.004004, 0.006006, 0.008008, 0.01001, 0.012012, 0.014014], abs=1e-5)}


def test_tela_html(srv):
    with urllib.request.urlopen(srv + "/") as r:
        h = r.read().decode()
    assert "<h1>Oi</h1>" in h and "chamar('GET','/api/media')" in h and 'id="f"' in h


def test_item_de_tela_na_mesma_linha_da_erro_claro():
    with pytest.raises(cl.CookieErro, match="um item por linha"):
        roda('tela "/" { titulo "Oi" botao "Ir" -> /api/x }')


# ------------------------------------------------- gerador de kernel CUDA (sem GPU) ----
@pytest.mark.skipif(__import__("shutil").which("g++") is None, reason="precisa de g++")
def test_kernel_cuda_gerado_compila_e_bate_com_a_cpu(tmp_path):
    """Não dá para rodar CUDA aqui, mas dá para compilar o corpo gerado como C++ (T=float) e comparar
    o resultado numérico elemento a elemento com o caminho de CPU: valida a semântica de cada operação."""
    import subprocess
    n = 2000
    x = tz.lin(0, 1, n)
    y = tz.onde(tz.seno(x * 6.2831853) ** 2 + tz.raiz(x) * 0.5 > 0.9,
                tz.maior(x, 0.3) - tz.menor(x * x, 0.2) + (x % 0.25) / 3.0,
                tz.exp(-x) + tz.piso(x * 4) - tz.teto(x * 1.5) + tz.tanh(x) + tz.absoluto(x - 0.5) + tz.quadrado(x))
    y = y * ((x >= 0.1) & (x != 0.5))           # comparação, e-lógico elementwise
    prog, kinds, ins, tags, ref = tz._planejar(y, None)
    params, corpo = tz.fonte_cuda(prog, len(tags))
    arrs = [i for i, t in enumerate(tags) if t == "a"]
    leituras = "".join(
        (f"T i{i}; {{ float v; fread(&v, 4, 1, f{i}); i{i} = v; }}\n" if tags[i] == "a" else f"T i{i} = {float(ins[i])!r}f;\n")
        for i in range(len(tags)))
    fontes = f"""#include <cmath>
#include <cstdio>
typedef float T;
int main(int, char** argv) {{
  FILE* o = fopen(argv[1], "wb");
  {"".join(f'FILE* f{i} = fopen(argv[{2 + k}], "rb");' for k, i in enumerate(arrs))}
  for (int k = 0; k < {n}; k++) {{
    {leituras}
    T y; {corpo}
    float r = y; fwrite(&r, 4, 1, o);
  }}
  return 0;
}}"""
    (tmp_path / "k.cpp").write_text(fontes)
    for i in arrs: ins[i].astype(np.float32).tofile(tmp_path / f"in{i}.bin")
    subprocess.run(["g++", "-O1", "-o", str(tmp_path / "k"), str(tmp_path / "k.cpp")], check=True, capture_output=True)
    subprocess.run([str(tmp_path / "k"), str(tmp_path / "out.bin")] + [str(tmp_path / f"in{i}.bin") for i in arrs], check=True)
    c = np.fromfile(tmp_path / "out.bin", dtype=np.float32)
    assert np.allclose(c, tz.lista(y), atol=1e-4, rtol=1e-4)
