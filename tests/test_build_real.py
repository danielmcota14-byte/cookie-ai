"""Testes de verdade: compila cada linguagem com o toolchain real da máquina
(pula sozinho se faltar g++/gcc/node). Usa blocos CRUS (sem IA) pra não precisar
baixar modelo nenhum - valida o cano de tradução->validação->compilação."""
import shutil
import pytest
from cookie_hybrid import _carregar, HybridRunner

pytestmark = pytest.mark.usefixtures("chdir_tmp")


@pytest.fixture
def chdir_tmp(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def _runner_para(tmp_path, codigo):
    arq = tmp_path / "app.cookiescript"
    arq.write_text(codigo, encoding="utf-8")
    path, config, blocks = _carregar(arq)
    return HybridRunner(config, blocks, path.parent, no_ai=True), blocks


def test_build_cpp_real(tmp_path):
    if not shutil.which("g++"):
        pytest.skip("g++ não instalado")
    runner, blocks = _runner_para(tmp_path, 'cpp "n" { #include <iostream>\nint main(){std::cout<<"ok";} }')
    caminho = runner.preparar(blocks[0])
    assert caminho.exists()
    assert blocks[0].name in runner.artifacts


def test_build_python_real(tmp_path):
    runner, blocks = _runner_para(tmp_path, 'python "p" { print("ok") }')
    caminho = runner.preparar(blocks[0])
    assert caminho.read_text().strip() == 'print("ok")'


def test_build_js_real(tmp_path):
    if not shutil.which("node"):
        pytest.skip("node não instalado")
    runner, blocks = _runner_para(tmp_path, 'js "j" { console.log("ok") }')
    caminho = runner.preparar(blocks[0])
    assert caminho.exists()


def test_build_go_real(tmp_path):
    if not shutil.which("go"):
        pytest.skip("go não instalado")
    codigo = ('go "g" { package main\nimport "fmt"\nfunc main(){fmt.Println("ok")} }')
    runner, blocks = _runner_para(tmp_path, codigo)
    caminho = runner.preparar(blocks[0])
    assert caminho.exists()
    assert blocks[0].name in runner.artifacts
    import subprocess
    r = subprocess.run([str(runner.artifacts[blocks[0].name])], capture_output=True, text=True)
    assert r.stdout.strip() == "ok"


def test_build_go_real_com_caminho_relativo(tmp_path, monkeypatch):
    """Regressão: 'go build' exige GOPATH absoluto. self.base vem de path.parent, que é
    relativo quando o usuário roda `cookie run app.cookiescript` sem caminho completo."""
    if not shutil.which("go"):
        pytest.skip("go não instalado")
    monkeypatch.chdir(tmp_path)
    codigo = 'go "g" { package main\nimport "fmt"\nfunc main(){fmt.Println("ok")} }'
    arq = tmp_path / "app.cookiescript"
    arq.write_text(codigo, encoding="utf-8")
    path, config, blocks = _carregar("app.cookiescript")  # caminho relativo de propósito
    runner = HybridRunner(config, blocks, path.parent, no_ai=True)
    caminho = runner.preparar(blocks[0])
    assert caminho.exists()
    assert blocks[0].name in runner.artifacts


def test_build_rust_real(tmp_path):
    if not shutil.which("rustc"):
        pytest.skip("rustc não instalado")
    runner, blocks = _runner_para(tmp_path, 'rust "r" { fn main() { println!("ok"); } }')
    caminho = runner.preparar(blocks[0])
    assert caminho.exists()
    assert blocks[0].name in runner.artifacts
    import subprocess
    r = subprocess.run([str(runner.artifacts[blocks[0].name])], capture_output=True, text=True)
    assert r.stdout.strip() == "ok"


def test_go_com_erro_de_sintaxe_falha_a_validacao(tmp_path):
    if not shutil.which("go"):
        pytest.skip("go não instalado")
    runner, blocks = _runner_para(tmp_path, 'go "g" { package main\nfunc main(){ sem_fechar( } }')
    with pytest.raises(Exception):
        runner.preparar(blocks[0])


def test_rust_com_erro_de_sintaxe_falha_a_validacao(tmp_path):
    if not shutil.which("rustc"):
        pytest.skip("rustc não instalado")
    runner, blocks = _runner_para(tmp_path, 'rust "r" { fn main() { sem_fechar( } }')
    with pytest.raises(Exception):
        runner.preparar(blocks[0])


def test_cpp_com_erro_de_sintaxe_falha_a_validacao(tmp_path):
    if not shutil.which("g++"):
        pytest.skip("g++ não instalado")
    runner, blocks = _runner_para(tmp_path, 'cpp "n" { int main(){ sem_ponto_e_virgula } }')
    with pytest.raises(Exception):
        runner.preparar(blocks[0])


def test_sem_ia_recusa_bloco_que_precisa_de_ia(tmp_path):
    runner, blocks = _runner_para(tmp_path, 'nativo "n" { diga oi }')
    with pytest.raises(Exception, match="precisa de IA"):
        runner.preparar(blocks[0])
