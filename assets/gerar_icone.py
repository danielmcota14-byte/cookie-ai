"""Gera assets/cookie.ico: um cookie mordido dos dois lados (esquerdo e direito),
usado como ícone dos arquivos .cookiescript. Rode `pip install pillow` e depois
`python3 assets/gerar_icone.py` pra regenerar (ex: se quiser mudar as cores/tamanho)."""
from PIL import Image, ImageDraw
import math, random

def desenhar(tam):
    escala = 4
    T = tam * escala
    img = Image.new("RGBA", (T, T), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx, cy = T / 2, T / 2
    r = T * 0.40

    marrom = (196, 142, 76, 255)
    marrom_borda = (150, 103, 50, 255)
    chip = (92, 56, 28, 255)

    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=marrom, outline=marrom_borda,
               width=max(1, T // 100))

    raio_mordida = r * 0.58
    centro_offset = r * 1.32  # quanto mais longe do centro, menor o pedaço mordido
    for sinal in (-1, 1):
        mx = cx + sinal * centro_offset
        my = cy
        bbox = [mx - raio_mordida, my - raio_mordida, mx + raio_mordida, my + raio_mordida]
        buraco = Image.new("L", img.size, 0)
        bd = ImageDraw.Draw(buraco)
        bd.ellipse(bbox, fill=255)
        transparente = Image.new("RGBA", img.size, (0, 0, 0, 0))
        img = Image.composite(transparente, img, buraco)
        d = ImageDraw.Draw(img)

    random.seed(7)
    chips = 0
    tentativas = 0
    while chips < max(6, T // 90) and tentativas < 400:
        tentativas += 1
        ang = random.uniform(0, 2 * math.pi)
        dist = random.uniform(0, r * 0.62)
        px = cx + dist * math.cos(ang)
        py = cy + dist * math.sin(ang)
        dentro = False
        for sinal in (-1, 1):
            mx = cx + sinal * centro_offset
            if math.hypot(px - mx, py - cy) < raio_mordida * 1.08:
                dentro = True
        if dentro:
            continue
        raio_chip = r * random.uniform(0.045, 0.085)
        d.ellipse([px - raio_chip, py - raio_chip, px + raio_chip, py + raio_chip], fill=chip)
        chips += 1

    return img.resize((tam, tam), Image.LANCZOS)

if __name__ == "__main__":
    from pathlib import Path
    aqui = Path(__file__).resolve().parent
    tamanhos = [16, 24, 32, 48, 64, 128, 256]
    imagens = [desenhar(t) for t in tamanhos]
    imagens[-1].save(aqui / "cookie.ico", format="ICO", sizes=[(t, t) for t in tamanhos])
    imagens[-1].save(aqui / "cookie_preview.png")
    print("ok:", aqui / "cookie.ico")
