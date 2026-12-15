"""Testes do parser de blocos híbridos (front/back/nativo) em cookie_hybrid.py."""
import pytest
from cookie_hybrid import parse_hibrido, tem_blocos_hibridos, HybridError


def test_detecta_classico_vs_hibrido():
    assert not tem_blocos_hibridos('filesystem.escrever_arquivo(caminho="x", conteudo="y")')
    assert tem_blocos_hibridos('front { botão }')
    assert tem_blocos_hibridos('nativo "n" { soma }')
    assert tem_blocos_hibridos('python { print(1) }')


def test_parse_blocos_ai_com_linguagem_padrao():
    config, blocks = parse_hibrido('''
app "Teste"
porta 3000

nativo "soma" { imprima a soma }
back "api" { rota GET /x }
front "tela" { botão }
''')
    assert config["app"] == "Teste"
    assert config["porta"] == "3000"
    by_name = {b.name: b for b in blocks}
    assert by_name["soma"].lang == "cpp" and by_name["soma"].role == "nativo"
    assert by_name["api"].lang == "python" and by_name["api"].role == "back"
    assert by_name["tela"].lang == "react" and by_name["tela"].role == "front"


def test_parse_respeita_usando_linguagem():
    _, blocks = parse_hibrido('back "b" usando js { api }\nnativo "n" usando asm { oi }')
    by_name = {b.name: b for b in blocks}
    assert by_name["b"].lang == "js"
    assert by_name["n"].lang == "asm"


def test_linguagem_invalida_para_o_tipo_de_bloco():
    with pytest.raises(HybridError):
        parse_hibrido('back usando cpp { x }')


def test_bloco_sem_fechar_chave_da_erro():
    with pytest.raises(HybridError):
        parse_hibrido('front { botão sem fechar')


def test_blocos_crus_nao_usam_ia():
    _, blocks = parse_hibrido('python "p" { print(1) }\njs "j" { console.log(1) }')
    assert all(not b.ai for b in blocks)


def test_chaves_dentro_de_string_nao_quebram_o_bloco():
    _, blocks = parse_hibrido('python "p" {\nx = "{ isso não é um bloco }"\nprint(x)\n}')
    assert len(blocks) == 1
    assert '{ isso não é um bloco }' in blocks[0].body
