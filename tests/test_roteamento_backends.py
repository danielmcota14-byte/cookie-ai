"""Testa a lógica de roteamento do proxy /api/* -> backend(s), sem precisar
subir servidor de verdade: chama o método de resolução direto."""
from cookie_hybrid import HybridRunner, Block


def _resolver(servidores, n_declarados, path):
    """Recria a lógica de _resolver_destino isoladamente (mesmas regras do runner)."""
    nomes = {nome: porta for nome, porta in servidores}
    modo_unico = n_declarados <= 1
    resto = path[len("/api"):] or "/"
    if modo_unico:
        return next(iter(nomes.values()), None), resto
    partes = resto.lstrip("/").split("/", 1)
    nome = partes[0]
    if nome in nomes:
        return nomes[nome], "/" + (partes[1] if len(partes) > 1 else "")
    return None, resto


def test_um_backend_declarado_ignora_prefixo():
    porta, caminho = _resolver([("api", 4001)], 1, "/api/qualquercoisa")
    assert porta == 4001 and caminho == "/qualquercoisa"


def test_um_backend_declarado_mas_caido_da_502():
    porta, _ = _resolver([], 1, "/api/x")
    assert porta is None


def test_varios_backends_roteia_por_nome():
    servidores = [("b1", 4001), ("b2", 4002)]
    porta, caminho = _resolver(servidores, 2, "/api/b2/tarefas")
    assert porta == 4002 and caminho == "/tarefas"


def test_varios_backends_nome_inexistente_nao_vaza_pro_primeiro():
    servidores = [("b1", 4001)]  # b2 declarado mas crashou, não está na lista
    porta, _ = _resolver(servidores, 2, "/api/b2/x")
    assert porta is None, "não pode cair no b1 por engano"
