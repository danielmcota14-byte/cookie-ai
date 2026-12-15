"""Testes da VM clássica (cookiescript_vm.py): o estilo 'module.funcao(x=1)' linha a linha."""
import pytest
from cookiescript_vm import CookieScriptVM, CookieScriptError


def test_atribuicao_e_math_simples():
    vm = CookieScriptVM()
    vm.executar("x = math.somar(a=2, b=3)")
    assert vm.vars["x"] == 5


def test_if_for_while_rodam():
    vm = CookieScriptVM()
    vm.executar('''
lista = [1, 2, 3, 4]
total = 0
for item in lista {
  total = math.somar(total, item)
}
if total > 0 {
  resultado = "positivo"
}
''')
    assert vm.vars["total"] == 10
    assert vm.vars["resultado"] == "positivo"


def test_filesystem_e_crypto(tmp_path):
    vm = CookieScriptVM()
    arq = tmp_path / "saida.txt"
    vm.executar(f'''
filesystem.escrever_arquivo(caminho="{arq}", conteudo="ok")
h = crypto.hash_sha256(dados="cookiescript")
''')
    assert arq.read_text() == "ok"
    assert len(vm.vars["h"]) == 64  # sha256 em hex


def test_erro_aponta_a_linha_certa():
    vm = CookieScriptVM()
    codigo = "x = 1\ny = 2\nz = modulo_fantasma.funcao_fantasma()\n"
    with pytest.raises(CookieScriptError) as exc:
        vm.executar(codigo)
    assert exc.value.linha == 3
    assert "modulo_fantasma" in str(exc.value)


def test_erro_nao_embrulha_duas_vezes():
    """Um erro dentro de um for deve apontar a linha do for, não embrulhar 2x."""
    vm = CookieScriptVM()
    codigo = 'for item in [1] {\n  z = modulo_fantasma.x()\n}\n'
    with pytest.raises(CookieScriptError) as exc:
        vm.executar(codigo)
    msg = str(exc.value)
    assert msg.count("linha ") == 1


def test_modulos_maliciosos_nao_existem_mais():
    """Trava de regressão: garante que ninguém reintroduz os módulos perigosos."""
    vm = CookieScriptVM()
    nomes_proibidos = {"keylogger", "antidebug", "registry", "process"}
    assert not (nomes_proibidos & set(vm.modulos.keys()))
    import cookiescript_vm as m
    for classe in ("KeyloggerCapture", "AntiDebugOps", "RegistryPersistence", "ProcessOps"):
        assert not hasattr(m, classe), f"{classe} não deveria existir"
