"""Ajudantes da Cookie IA: gera PDF e processa os blocos de arquivo que a IA devolve."""
import base64, io, mimetypes, os, re
from xml.sax.saxutils import escape

BLOCO = re.compile(r'<<<(FILE|PDF)\s+path=["\']([^"\']+)["\']\s*>>>\s*(.*?)\s*<<<END_(?:FILE|PDF)>>>', re.S | re.I)
LIMITE_ARQUIVOS = 8


def _fonte():
    """Usa DejaVu (cobre mais caracteres) se existir; senão Helvetica."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    for base in ("/usr/share/fonts/truetype/dejavu", "C:/Windows/Fonts", "/Library/Fonts", "/System/Library/Fonts/Supplemental"):
        for normal, negrito in (("DejaVuSans.ttf", "DejaVuSans-Bold.ttf"), ("arial.ttf", "arialbd.ttf"), ("Arial.ttf", "Arial Bold.ttf")):
            a, b = os.path.join(base, normal), os.path.join(base, negrito)
            if os.path.exists(a) and os.path.exists(b):
                try:
                    pdfmetrics.registerFont(TTFont("CK", a)); pdfmetrics.registerFont(TTFont("CK-B", b))
                    pdfmetrics.registerFontFamily("CK", normal="CK", bold="CK-B", italic="CK", boldItalic="CK-B")
                    return "CK", "CK-B"
                except Exception:
                    pass
    return "Helvetica", "Helvetica-Bold"


def _inline(t):
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escape(t))


def gerar_pdf(texto, titulo="Documento"):
    """Texto com marcação simples (# ## ### - **negrito**) -> bytes de PDF."""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer
    normal, negrito = _fonte()
    est = {
        "p": ParagraphStyle("p", fontName=normal, fontSize=11, leading=16, spaceAfter=6),
        "h1": ParagraphStyle("h1", fontName=negrito, fontSize=20, leading=26, spaceAfter=10, spaceBefore=4),
        "h2": ParagraphStyle("h2", fontName=negrito, fontSize=15, leading=20, spaceAfter=8, spaceBefore=8),
        "h3": ParagraphStyle("h3", fontName=negrito, fontSize=12.5, leading=17, spaceAfter=6, spaceBefore=6),
    }
    flow, itens, par = [], [], []

    def fecha_par():
        if par:
            flow.append(Paragraph(_inline(" ".join(par)), est["p"])); par.clear()

    def fecha_lista():
        if itens:
            flow.append(ListFlowable([ListItem(Paragraph(_inline(i), est["p"]), leftIndent=14) for i in itens],
                                     bulletType="bullet", start="•", leftIndent=14))
            flow.append(Spacer(1, 4)); itens.clear()

    for linha in (texto or "").replace("\r", "").split("\n"):
        s = linha.strip()
        if not s:
            fecha_par(); fecha_lista(); continue
        m = re.match(r"^(#{1,3})\s+(.*)$", s)
        if m:
            fecha_par(); fecha_lista(); flow.append(Paragraph(_inline(m.group(2)), est["h%d" % len(m.group(1))])); continue
        m = re.match(r"^[-*•]\s+(.*)$", s)
        if m:
            fecha_par(); itens.append(m.group(1)); continue
        fecha_lista(); par.append(s)
    fecha_par(); fecha_lista()
    if not flow:
        flow.append(Paragraph("(documento vazio)", est["p"]))
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=2.2 * cm, rightMargin=2.2 * cm, topMargin=2 * cm, bottomMargin=2 * cm,
                      title=titulo, author="Cookie IA").build(flow)
    return buf.getvalue()


def _nome_seguro(nome, padrao):
    nome = os.path.basename((nome or "").replace("\\", "/")).strip().lstrip(".")
    nome = re.sub(r"[^\w.\- ]", "_", nome)[:80]
    return nome or padrao


def processar_resposta(texto, pasta_saida=None):
    """Tira os blocos <<<FILE>>>/<<<PDF>>> da resposta.
    Devolve {"texto": texto sem blocos, "arquivos": [{nome, mime, b64, tamanho}]}.
    Se pasta_saida for dada, grava também os arquivos lá."""
    arquivos = []
    for m in BLOCO.finditer(texto or ""):
        if len(arquivos) >= LIMITE_ARQUIVOS:
            break
        tipo, caminho, conteudo = m.group(1).upper(), m.group(2), m.group(3)
        if tipo == "PDF":
            nome = _nome_seguro(caminho, "documento.pdf")
            if not nome.lower().endswith(".pdf"):
                nome += ".pdf"
            try:
                dados = gerar_pdf(conteudo, titulo=os.path.splitext(nome)[0])
            except Exception as e:
                arquivos.append({"nome": nome + ".erro.txt", "mime": "text/plain", "tamanho": 0,
                                 "b64": base64.b64encode(f"Falha ao gerar o PDF: {e}".encode()).decode()})
                continue
        else:
            nome = _nome_seguro(caminho, "arquivo.txt")
            dados = conteudo.encode("utf-8")
        mime = "image/svg+xml" if nome.lower().endswith(".svg") else (mimetypes.guess_type(nome)[0] or "text/plain")
        if pasta_saida:
            os.makedirs(pasta_saida, exist_ok=True)
            with open(os.path.join(pasta_saida, nome), "wb") as f:
                f.write(dados)
        arquivos.append({"nome": nome, "mime": mime, "tamanho": len(dados), "b64": base64.b64encode(dados).decode()})
    visivel = BLOCO.sub("", texto or "").strip()
    return {"texto": visivel or ("Pronto! Arquivos gerados." if arquivos else ""), "arquivos": arquivos}
