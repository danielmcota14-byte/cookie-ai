"""Cota por usuário (Firebase anônimo): token, contagem, renovação e estorno."""
import datetime, os, sys, time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "cookie_ia"))
jwt = pytest.importorskip("jwt")
pytest.importorskip("cryptography")
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

import cookie_ia_cota as cota

PROJ = "cookiescript-bf257"


def _par_de_chaves():
    chave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    nome = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "teste")])
    agora = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(nome).issuer_name(nome).public_key(chave.public_key())
            .serial_number(1).not_valid_before(agora - datetime.timedelta(days=1))
            .not_valid_after(agora + datetime.timedelta(days=30)).sign(chave, hashes.SHA256()))
    pem = cert.public_bytes(serialization.Encoding.PEM).decode()
    priv = chave.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    return priv, pem


PRIV, CERT = _par_de_chaves()


def token(uid="user-1", **extra):
    agora = int(time.time())
    p = {"iss": f"https://securetoken.google.com/{PROJ}", "aud": PROJ, "sub": uid,
         "iat": agora - 5, "exp": agora + 3600, "firebase": {"sign_in_provider": "anonymous"}}
    p.update(extra)
    return jwt.encode(p, PRIV, algorithm="RS256", headers={"kid": "k1"})


@pytest.fixture(autouse=True)
def ambiente(tmp_path, monkeypatch):
    monkeypatch.setenv("COOKIE_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(cota, "_db_path", lambda: tmp_path / "cota.db")
    monkeypatch.setattr(cota, "_db_pronto", None)
    monkeypatch.setattr(cota, "_certificados", lambda forcar=False: {"k1": CERT})
    monkeypatch.setenv("COTA_MENSAGENS", "3")
    monkeypatch.setenv("COTA_JANELA_HORAS", "24")
    monkeypatch.delenv("COTA_EXIGIR_LOGIN", raising=False)


def test_token_valido_devolve_uid():
    assert cota.verificar_token(token("abc")) == "abc"


@pytest.mark.parametrize("ruim", [
    lambda: "lixo",
    lambda: token(exp=int(time.time()) - 3600),
    lambda: token(aud="outro-projeto"),
    lambda: token(iss="https://securetoken.google.com/outro"),
    lambda: jwt.encode({"sub": "x", "aud": PROJ, "iss": f"https://securetoken.google.com/{PROJ}",
                        "iat": int(time.time()), "exp": int(time.time()) + 60}, "segredo", algorithm="HS256"),
])
def test_token_ruim_e_recusado(ruim):
    with pytest.raises(cota.ErroToken):
        cota.verificar_token(ruim())


def test_token_assinado_por_outra_chave_e_recusado():
    outra, _ = _par_de_chaves()
    agora = int(time.time())
    falso = jwt.encode({"iss": f"https://securetoken.google.com/{PROJ}", "aud": PROJ, "sub": "x",
                        "iat": agora, "exp": agora + 60}, outra, algorithm="RS256", headers={"kid": "k1"})
    with pytest.raises(cota.ErroToken):
        cota.verificar_token(falso)


def test_conta_ate_o_limite_e_bloqueia():
    t = token("u1")
    restos = [cota.consumir(t) for _ in range(3)]
    assert all(r["ok"] for r in restos)
    assert [r["restantes"] for r in restos] == [2, 1, 0]
    r = cota.consumir(t)
    assert not r["ok"] and r["motivo"] == "cota" and "renova" in r["erro"]


def test_cada_usuario_tem_a_propria_cota():
    for _ in range(3):
        assert cota.consumir(token("a"))["ok"]
    assert not cota.consumir(token("a"))["ok"]
    assert cota.consumir(token("b"))["ok"]


def test_devolver_estorna():
    t = token("u2")
    for _ in range(3):
        cota.consumir(t)
    cota.devolver("u2")
    r = cota.consumir(t)
    assert r["ok"] and r["restantes"] == 0


def test_status_nao_gasta():
    t = token("u3")
    assert cota.status(t)["restantes"] == 3
    assert cota.status(t)["restantes"] == 3
    cota.consumir(t)
    assert cota.status(t)["restantes"] == 2


def test_janela_renova(monkeypatch):
    t = token("u4")
    for _ in range(3):
        cota.consumir(t)
    assert not cota.consumir(t)["ok"]
    futuro = time.time() + 25 * 3600
    monkeypatch.setattr(cota, "_agora", lambda: futuro)
    r = cota.consumir(t)
    assert r["ok"] and r["restantes"] == 2


def test_cota_unica_sem_renovar(monkeypatch):
    monkeypatch.setenv("COTA_JANELA_HORAS", "0")
    t = token("u5")
    for _ in range(3):
        cota.consumir(t)
    r = cota.consumir(t)
    assert not r["ok"] and r["reseta_em"] is None and "renova" not in r["erro"]


def test_sem_token_e_recusado_ou_liberado(monkeypatch):
    r = cota.consumir(None)
    assert not r["ok"] and r["motivo"] == "auth"
    monkeypatch.setenv("COTA_EXIGIR_LOGIN", "0")
    assert cota.consumir(None)["ok"]


def test_limite_zero_desliga():
    os.environ["COTA_MENSAGENS"] = "0"
    for _ in range(10):
        assert cota.consumir(token("u6"))["ok"]


def test_publico_esconde_uid():
    r = cota.consumir(token("segredo"))
    assert "uid" in r and "uid" not in cota.publico(r)
