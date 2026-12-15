"""Teste de integração REAL com a IA (DeepSeek local). Fica OFF por padrão porque:
- baixa ~2.7GB na primeira vez (deepseek-coder-1.3b-instruct)
- demora (CPU) e eu (o assistente que escreveu isso) não tenho acesso ao Hugging Face
  no ambiente onde desenvolvi, então nunca rodei isto de verdade - só a lógica em volta.

Pra confirmar você mesmo que a tradução por IA funciona com qualidade de verdade:
    RUN_AI_TESTS=1 python3 -m pytest tests/test_ai_integration.py -v -s
"""
import os
import shutil
import subprocess
import sys

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_AI_TESTS") != "1",
    reason="só roda com RUN_AI_TESTS=1 (baixa/usa o modelo DeepSeek de verdade)",
)


@pytest.fixture
def ai():
    from cookie_ai import CookieAIGenerator
    return CookieAIGenerator()


def _extrair_codigo(texto):
    import re
    m = re.search(r"```[\w+]*\n(.*?)```", texto, re.S)
    return (m.group(1) if m else texto).strip()


def test_deepseek_gera_python_que_compila(ai, tmp_path):
    codigo = _extrair_codigo(ai.gerar_codigo(
        "escreva uma função chamada 'soma' que recebe dois números e devolve a soma", "python"))
    print("\n--- código gerado (python) ---\n" + codigo)
    arq = tmp_path / "t.py"
    arq.write_text(codigo, encoding="utf-8")
    r = subprocess.run([sys.executable, "-m", "py_compile", str(arq)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_deepseek_gera_cpp_que_compila(ai, tmp_path):
    if not shutil.which("g++"):
        pytest.skip("g++ não instalado")
    codigo = _extrair_codigo(ai.gerar_codigo(
        "programa C++ que imprime a soma dos números de 1 a 100", "cpp"))
    print("\n--- código gerado (cpp) ---\n" + codigo)
    arq = tmp_path / "t.cpp"
    arq.write_text(codigo, encoding="utf-8")
    out = tmp_path / "t.bin"
    r = subprocess.run(["g++", "-std=c++17", str(arq), "-o", str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_deepseek_gera_react_plausivel(ai):
    codigo = _extrair_codigo(ai.gerar_codigo(
        "componente React chamado App com um botão que mostra um contador", "react"))
    print("\n--- código gerado (react) ---\n" + codigo)
    assert "function App" in codigo or "const App" in codigo
