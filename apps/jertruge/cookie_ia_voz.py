"""Voz da Cookie IA: texto -> mp3 por API gratuita (sem chave, vários idiomas).
1) Google Tradutor (chamada direta, sem instalar nada)  2) edge-tts  3) gTTS."""
import asyncio, importlib, importlib.util, io, os, re, subprocess, sys, tempfile, traceback
import urllib.parse, urllib.request

_tentou_instalar = False


def _idioma(texto):
    """Descobre o idioma do texto (pt por padrão)."""
    if re.search(r"[぀-ヿ]", texto): return "ja"
    if re.search(r"[가-힯]", texto): return "ko"
    if re.search(r"[一-鿿]", texto): return "zh-CN"
    if re.search(r"[Ѐ-ӿ]", texto): return "ru"
    if re.search(r"[؀-ۿ]", texto): return "ar"
    if re.search(r"[ऀ-ॿ]", texto): return "hi"
    try:
        from langdetect import detect
        cod = detect(texto)
        return {"zh-cn": "zh-CN", "zh-tw": "zh-TW"}.get(cod, cod)
    except Exception:
        pass
    p = " " + texto.lower() + " "
    if sum(p.count(w) for w in (" the ", " and ", " is ", " you ", " to ")) >= 2: return "en"
    if sum(p.count(w) for w in (" el ", " los ", " una ", " que ", " por ")) >= 3 and " você " not in p: return "es"
    return "pt-BR"


def _pedacos(texto, tam=180):
    partes = re.findall(r"[^.!?;:\n]+[.!?;:]*", texto) or [texto]
    saida = []
    for f in partes:
        f = f.strip()
        while len(f) > tam:
            corte = f.rfind(" ", 0, tam)
            corte = corte if corte > 40 else tam
            saida.append(f[:corte]); f = f[corte:].strip()
        if f:
            saida.append(f)
    return saida


def _google(texto, lang):
    dados = b""
    for i, p in enumerate(_pedacos(texto)):
        url = ("https://translate.google.com/translate_tts?ie=UTF-8&client=tw-ob&tl=" + urllib.parse.quote(lang)
               + "&total=1&idx=0&textlen=%d&q=%s" % (len(p), urllib.parse.quote(p)))
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Referer": "https://translate.google.com/"})
        with urllib.request.urlopen(req, timeout=8) as r:
            dados += r.read()
    if not dados:
        raise RuntimeError("resposta vazia")
    return dados


def _instalar(pacotes):
    global _tentou_instalar
    faltam = [p for p, m in pacotes if importlib.util.find_spec(m) is None]
    if faltam and not _tentou_instalar:
        _tentou_instalar = True
        subprocess.run([sys.executable, "-m", "pip", "install", "--quiet"] + faltam, timeout=240)
        importlib.invalidate_caches()


def _edge(texto, lang):
    _instalar([("edge-tts", "edge_tts")])
    import edge_tts
    voz = {"pt-BR": "pt-BR-FranciscaNeural", "en": "en-US-JennyNeural", "es": "es-ES-ElviraNeural",
           "ja": "ja-JP-NanamiNeural", "ko": "ko-KR-SunHiNeural", "zh-CN": "zh-CN-XiaoxiaoNeural",
           "ru": "ru-RU-SvetlanaNeural", "ar": "ar-SA-ZariyahNeural", "hi": "hi-IN-SwaraNeural",
           "fr": "fr-FR-DeniseNeural", "de": "de-DE-KatjaNeural", "it": "it-IT-ElsaNeural"}.get(lang, "pt-BR-FranciscaNeural")

    async def _go():
        d = b""
        async for ch in edge_tts.Communicate(texto, voz).stream():
            if ch["type"] == "audio":
                d += ch["data"]
        return d
    loop = asyncio.new_event_loop()
    try:
        d = loop.run_until_complete(_go())
    finally:
        loop.close()
    if not d:
        raise RuntimeError("resposta vazia")
    return d


def _gtts(texto, lang):
    _instalar([("gTTS", "gtts")])
    from gtts import gTTS
    buf = io.BytesIO()
    gTTS(texto, lang=lang.split("-")[0]).write_to_fp(buf)
    return buf.getvalue()


def _windows(texto, lang):
    """Voz do próprio Windows (offline, sem internet). Usa uma voz pt-BR se houver."""
    if os.name != "nt":
        raise RuntimeError("só no Windows")
    with tempfile.TemporaryDirectory() as d:
        t, w = os.path.join(d, "t.txt"), os.path.join(d, "v.wav")
        with open(t, "w", encoding="utf-8") as f:
            f.write(texto)
        ps = ("Add-Type -AssemblyName System.Speech; $s=New-Object System.Speech.Synthesis.SpeechSynthesizer; "
              "try{$s.SelectVoiceByHints('NotSet','NotSet',0,[Globalization.CultureInfo]'" + lang + "')}catch{}; "
              "$s.SetOutputToWaveFile($env:COOKIE_VOZ_W); $s.Speak([IO.File]::ReadAllText($env:COOKIE_VOZ_T,[Text.Encoding]::UTF8)); $s.Dispose()")
        env = dict(os.environ, COOKIE_VOZ_T=t, COOKIE_VOZ_W=w)
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], env=env,
                           capture_output=True, timeout=60)
        if not os.path.exists(w):
            raise RuntimeError("PowerShell: " + r.stderr.decode("utf-8", "replace")[:200])
        with open(w, "rb") as f:
            return f.read()


def tipo(audio):
    """Tipo MIME do áudio gerado."""
    return "audio/wav" if audio[:4] == b"RIFF" else "audio/mpeg"


def sintetizar(texto):
    """Devolve bytes de mp3. Tenta 3 serviços gratuitos; se todos falharem, explica por quê."""
    texto = (texto or "").strip()[:1500]
    if not texto:
        raise ValueError("sem texto para falar")
    lang = _idioma(texto)
    erros = []
    for nome, fn in (("Google", _google), ("edge-tts", _edge), ("gTTS", _gtts), ("Windows", _windows)):
        try:
            return fn(texto, lang)
        except Exception as e:
            erros.append("%s: %s" % (nome, e))
            print("[voz] %s falhou: %s" % (nome, e)); traceback.print_exc(limit=1)
    raise RuntimeError("Nenhum serviço de voz respondeu (" + " | ".join(erros) + "). Confira a internet/firewall.")
