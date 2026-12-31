"""Gera o áudio do "Ouvir" do Sola (https://solabiblia.com.br) com a voz faber do Piper: os capítulos da Bíblia Livre e,
desde dez/2026, as páginas de leitura do site (confissões, catecismos, credos, leituras em família, obras clássicas e
Pais da Igreja), tudo a partir do repositório logos-biblia.

Bíblia: cada versículo é sintetizado à parte, com 5 ms de suavização nas pontas e 300 ms de silêncio entre eles; o
capítulo inteiro é codificado uma vez só em Opus 24 kbps (audio/<LIVRO>/<cap>.ogg). Para cada livro sai um tempos.json
com o início de cada versículo (o site usa para destacar o versículo e pular de um a outro).

Páginas: os trechos são exatamente os que o /ouvir.js do site lê (os mesmos seletores do iniciarPagina), tirados do HTML
gerado da página; o hash é o do texto desses trechos, então, se a página mudar, o site percebe e usa a voz do aparelho.
Cada página vira audio/p/<endereço>/<n>.ogg, em partes de até ~15 min (o site baixa o arquivo inteiro antes de tocar,
e o Cloudflare não aceita arquivo acima de 25 MiB), e cada coleção (confissoes/heidelberg, familia/marco,
leituras/calvino/institutas…) tem um audio/p/<coleção>/tempos.json: {página: {t: início de cada trecho, d: duração,
h: hash, p: início de cada parte}}.

A publicação substitui tudo o que está no ar, então nada se perde: o que não foi gerado nesta execução é baixado do
endereço publicado (completar), e o que foi pedido mas não mudou (mesmo hash) também é baixado em vez de sintetizado.
Antes de publicar, conferir() recusa um índice com menos livros, capítulos, coleções ou páginas que o publicado.

uso:
  python3 gerar.py plano <escopo> <partes>          divisão em <partes> máquinas (JSON para a matrix: {"parte": [0, 1, …]})
  python3 gerar.py parte <escopo> <partes> <k>      gera a parte k dessa divisão (livros e páginas)
  python3 gerar.py livros MAT,MRK                   gera livros da Bíblia
  python3 gerar.py paginas confissoes/heidelberg    gera páginas (prefixos de endereço)
  python3 gerar.py mudancas                         o escopo do que mudou no site desde a última publicação (automático)
  python3 gerar.py completar|montar|indice|conferir [--saida site/audio]   passos da publicação (veja o workflow)
escopo (separado por vírgula): nt, at, salmos, tudo ou códigos (MAT,PSA) para a Bíblia; confissoes, familia, leituras,
pais, acervo (as quatro) ou um prefixo de endereço (confissoes/heidelberg, leituras/calvino) para as páginas; nada =
só publicar de novo o que está no ar."""
import copy, hashlib, json, os, re, subprocess, sys, time, wave
import concurrent.futures as cf
import urllib.error
import urllib.request
from pathlib import Path

SITE = Path(os.environ.get("SITE", "textos"))        # a raiz do logos-biblia, com as páginas geradas


def traducao_padrao():
    """a tradução em português que o site usa: a ficha com "padrao" em data/books.json (a mesma que o app lê)"""
    try:
        fichas = json.loads((SITE / "data" / "books.json").read_text(encoding="utf-8"))["translations"]
    except (OSError, ValueError, KeyError):
        return "blivre"
    return next((f["id"] for f in fichas if f.get("lang") == "pt" and f.get("padrao")), "blivre")


TEXTOS = Path(os.environ.get("TEXTOS", SITE / "data" / "bibles" / traducao_padrao()))
VOZ = Path(os.environ.get("VOZ", "vozes/pt_BR-faber-medium.onnx"))
SR, SILENCIO, FADE = 22050, 0.30, 0.005
PAUSA_TITULO = 0.60                                    # depois de um título (Pergunta 1, Capítulo 3…)
PARTE_MAX = float(os.environ.get("PARTE_MAX", 15 * 60))  # segundos de fala por arquivo nas páginas
REFAZER = os.environ.get("REFAZER") == "1"             # sintetiza de novo mesmo o que não mudou
PUBLICADO = os.environ.get("PUBLICADO", "https://sola-audio-pages.pages.dev/audio/,"
                           "https://khennedysantos.github.io/sola-audio/audio/").split(",")

AT = ("GEN EXO LEV NUM DEU JOS JDG RUT 1SA 2SA 1KI 2KI 1CH 2CH EZR NEH EST JOB PSA PRO ECC SNG ISA JER LAM EZK "
      "DAN HOS JOL AMO OBA JON MIC NAM HAB ZEP HAG ZEC MAL").split()
NT = ("MAT MRK LUK JHN ACT ROM 1CO 2CO GAL EPH PHP COL 1TH 2TH 1TI 2TI TIT PHM HEB JAS 1PE 2PE 1JN 2JN 3JN "
      "JUD REV").split()
# seção do site → quantas partes do endereço formam a coleção (o tempos.json): confissoes/heidelberg, familia/marco,
# leituras/calvino/institutas, pais/agostinho/confissoes. O /ouvir.js do site usa a mesma tabela (SECOES)
SECOES = {"confissoes": 2, "familia": 2, "leituras": 3, "livros": 2, "pais": 3}

# palavras que a voz lê errado (pronuncia.json): "grafia no texto": "grafia que soa certo" (ou [[ fonemas do espeak ]]);
# troca só a palavra inteira, a mais longa primeiro ("Ben-Hadade" antes de "Hadade")
PRONUNCIA = json.loads((Path(__file__).parent / "pronuncia.json").read_text(encoding="utf-8"))
RE_PRONUNCIA = re.compile(r"(?<![\w-])(" + "|".join(re.escape(k) for k in sorted(PRONUNCIA, key=len, reverse=True)) +
                          r")(?![\w-])")


def normalizar(t):
    t = RE_PRONUNCIA.sub(lambda m: PRONUNCIA[m.group()], t)
    # maiúsculas de destaque (SENHOR, DEUS, EU SOU) seriam soletradas
    t = re.sub(r"\b[A-ZÁÉÍÓÚÂÊÔÃÕÇ]{2,}\b", lambda m: m.group().capitalize(), t)
    t = re.sub(r"[“”\"*]", "", t)
    return re.sub(r"\s+", " ", t).strip()


# ---------- o texto das páginas como se fala (o falado() do /ouvir.js, mais os números romanos) ----------
ROMANOS = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}


def romano(r):
    """valor do numeral romano, ou None se a grafia não for a canônica (assim "DI", "MIL"… não viram número à toa)"""
    n = 0
    for k, ch in enumerate(r):
        v = ROMANOS[ch]
        n += -v if k + 1 < len(r) and ROMANOS[r[k + 1]] > v else v
    if not 0 < n < 4000:
        return None
    s, x = "", n
    for v, c in ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
                 (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        while x >= v:
            s += c; x -= v
    return n if s == r else None


LIVROS_NUMERADOS = r"(?:Samuel|Reis|Crônicas|Coríntios|Tessalonicenses|Timóteo|Pedro|João|Macabeus|Esdras)"
DEPOIS_DE = r"(?:Livro|livro|Parte|parte|Capítulo|capítulo|Cap\.|cap\.|Artigo|artigo|Art\.|art\.|Sermão|sermão|Seção|seção|Tomo|tomo|Volume|volume|Pergunta|pergunta|Domingo|domingo)"


ORDINAIS = "primeiro segundo terceiro quarto quinto sexto sétimo oitavo nono décimo".split()
NAO_ROMANOS = {"DI", "CI", "LI", "MI", "VI", "CD", "DC", "MD", "DL", "MC", "DIM", "MIX", "LID"}


def romanos(t):
    t = re.sub(r"\bLXX\b", "Septuaginta", t)
    # "Livro IV", "cap. V", "Artigo II": número; "I Coríntios": 1 Coríntios
    t = re.sub(r"\b(" + DEPOIS_DE + r")\s+([IVXLCDM]+)\b",
               lambda m: m.group(1) + " " + str(romano(m.group(2)) or m.group(2)), t)
    t = re.sub(r"\b(I{1,3})\s+(?=" + LIVROS_NUMERADOS + r"\b)", lambda m: str(len(m.group(1))) + " ", t)

    # "século V", "Leão I", "Gregório VII": ordinal até o décimo ("século quinto", "Gregório sétimo"), depois número
    def ordinal(m):
        n = romano(m.group(2))
        return m.group(1) + " " + (ORDINAIS[n - 1] if n and n <= 10 else str(n or m.group(2)))
    t = re.sub(r"\b(séculos?|[A-ZÁÉÍÓÚÂÊÔÃÕ][a-záéíóúâêôãõç]+)\s+([IVXLCDM]+)\b", ordinal, t)
    # soltos, com duas letras ou mais: "XII."
    return re.sub(r"\b[IVXLCDM]{2,}\b",
                  lambda m: m.group() if m.group() in NAO_ROMANOS else str(romano(m.group()) or m.group()), t)


ABREVIACOES = {"cap.": "capítulo", "Cap.": "Capítulo", "caps.": "capítulos", "art.": "artigo", "Art.": "Artigo",
               "arts.": "artigos", "cf.": "confira", "Cf.": "Confira", "Inst.": "Institutas", "vv.": "versículos",
               "ss.": "seguintes", "etc.": "etcétera", "Sr.": "Senhor", "Dr.": "Doutor", "Sto.": "Santo"}
RE_ABREV = re.compile(r"(?<![\w.])(" + "|".join(re.escape(a) for a in ABREVIACOES) + ")")


def falado(t):
    t = re.sub(r"\[\d+\]", "", t)
    t = RE_ABREV.sub(lambda m: ABREVIACOES[m.group()], t)
    t = re.sub(r"§\s*", "parágrafo ", t)
    t = re.sub(r"(\d+):(\d+)(?:\s*[-–]\s*(\d+))?",
               lambda m: f"{m.group(1)}, " + (f"versículos {m.group(2)} a {m.group(3)}" if m.group(3)
                                             else f"versículo {m.group(2)}"), t)
    return normalizar(romanos(t))


# ---------- os trechos de uma página: a mesma escolha do iniciarPagina() do /ouvir.js ----------
SEL = "h1, .lex-resumo, .pa-epigrafe, .fa-bloco > h2, .fa-tit, .fa-verso, .cf-texto, .pa-hino, h2.pa-cap, h2.cf-n"
FORA = ("details", ".cf-contexto", ".cf-provas", "nav", ".lt-eventos")
TITULOS = ("h1", "h2")
# o \s do JavaScript (o hash tem de bater com o do navegador, que junta os espaços com /\s+/ e usa trim())
ESPACOS_JS = "\t\n\v\f\r              " \
             "    　﻿"
RE_ESPACOS_JS = re.compile("[" + re.escape(ESPACOS_JS) + "]+")


def _dentro(el, seletores):
    p = el
    while p is not None and getattr(p, "name", None):
        classes = p.get("class") or []
        for s in seletores:
            if (s.startswith(".") and s[1:] in classes) or p.name == s:
                return True
        p = p.parent
    return False


def itens_html(html):
    """[(texto, título?, resposta?)] da página, ou None se a página não tem o botão Ouvir"""
    from bs4 import BeautifulSoup
    s = BeautifulSoup(html, "lxml")
    main = s.select_one("main.lex")
    if not main or not main.select_one("h1"):
        return None
    todos = [el for el in main.select(SEL) if not _dentro(el, FORA)]
    if not any({"cf-texto", "lex-resumo", "fa-verso"} & set(el.get("class") or []) for el in todos):
        return None
    lista = []
    for el in todos:
        if el.name == "h2" and "cf-n" in (el.get("class") or []):
            continue                                  # "1.1", "§ 3": só o rótulo da barra
        c = copy.copy(el)
        for x in c.select("sup, button, .cf-ver"):
            x.decompose()
        t = RE_ESPACOS_JS.sub(" ", c.get_text()).strip(ESPACOS_JS)
        if t:
            lista.append((t, el.name in TITULOS or "fa-tit" in (el.get("class") or []), _dentro(el, (".cf-resposta",))))
    return lista


def hash_texto(textos):
    return hashlib.sha1("\n".join(textos).encode()).hexdigest()[:10]


def paginas_de(prefixos):
    """os endereços (confissoes/heidelberg/1) das páginas com Ouvir debaixo dos prefixos, com os trechos"""
    achadas = {}
    for pref in prefixos:
        base = SITE / pref
        if not base.is_dir():
            print(f"  aviso: {pref} não existe em {SITE}", flush=True)
            continue
        for f in sorted(base.rglob("index.html")):
            pg = f.parent.relative_to(SITE).as_posix()
            if pg in achadas or pg.split("/")[0] not in SECOES or len(pg.split("/")) < SECOES[pg.split("/")[0]]:
                continue
            it = itens_html(f.read_text(encoding="utf-8"))
            if it:
                achadas[pg] = it
    return dict(sorted(achadas.items()))


def colecao(pg):
    partes = pg.split("/")
    return "/".join(partes[:SECOES[partes[0]]])


# ---------- escopo e divisão entre as máquinas ----------
def escopo(e):
    """os livros da Bíblia do escopo (o que é de páginas fica para escopo_paginas)"""
    livros = []
    for x in e.split(","):
        x = x.strip()
        low = x.lower()
        if not x or low in ("nada", "acervo") or low.split("/")[0] in SECOES:
            continue
        livros += {"tudo": AT + NT, "nt": NT, "at": AT, "salmos": ["PSA"]}.get(low, [x.upper()])
    return list(dict.fromkeys(livros))


def escopo_paginas(e):
    prefixos = []
    for x in e.split(","):
        low = x.strip().lower().strip("/")
        if low == "acervo":
            prefixos += list(SECOES)
        elif low.split("/")[0] in SECOES:
            prefixos.append(low)
    return list(dict.fromkeys(prefixos))


def tamanho(livro):
    return sum(len(v) for c in json.load(open(TEXTOS / f"{livro}.json")) for v in c)


def grupos(e, partes):
    """divide livros e páginas em grupos de tamanho parecido (o maior primeiro no grupo mais leve)"""
    unidades = [(tamanho(l), "livro", l) for l in escopo(e)]
    paginas = paginas_de(escopo_paginas(e))
    unidades += [(sum(len(t) for t, _, _ in it), "pagina", pg) for pg, it in paginas.items()]
    gs = [[0, [], {}] for _ in range(partes)]
    for peso, tipo, nome in sorted(unidades, key=lambda u: (-u[0], u[2])):
        g = min(gs, key=lambda x: x[0])
        g[0] += peso
        if tipo == "livro":
            g[1].append(nome)
        else:
            g[2][nome] = paginas[nome]
    return gs


def mudancas():
    """o escopo do que mudou no site desde a última publicação (para a execução automática): os livros da Bíblia com
    algum capítulo de texto diferente do publicado e as páginas de leitura novas ou com texto diferente; vazio = nada"""
    idx = indice_publicado()
    v = idx.get("gerado", "")
    livros = []
    for livro in AT + NT:
        pub = pegar_json(f"{livro}/tempos.json?v={v}") or {}
        caps = json.load(open(TEXTOS / f"{livro}.json"))
        if len(pub) != len(caps) or any(pub.get(str(c), {}).get("h") != hashlib.sha1("\n".join(vs).encode()).hexdigest()[:10]
                                         for c, vs in enumerate(caps, 1)):
            livros.append(livro)
    paginas = []
    for pg, it in paginas_de(list(SECOES)).items():
        pub = tempos_publicados(colecao(pg)).get(pg)
        if not pub or pub.get("h") != hash_texto([t for t, _, _ in it]) or len(pub.get("t", [])) != len(it):
            paginas.append(pg)
    print(f"mudaram: {len(livros)} livros, {len(paginas)} páginas", file=sys.stderr)
    print(",".join(livros + paginas))


def plano(e, partes):
    gs = grupos(e, partes)
    for k, g in enumerate(gs):
        if g[1] or g[2]:
            print(f"  parte {k}: {len(g[1])} livros, {len(g[2])} páginas, {g[0]:,} letras".replace(",", "."), file=sys.stderr)
    print(json.dumps({"parte": [k for k, g in enumerate(gs) if g[1] or g[2]] or [-1]}))


def parte(e, partes, k, saida):
    if k < 0:
        print("nada para gerar"); return
    g = grupos(e, partes)[k]
    if g[1]:
        gerar(g[1], saida)
    if g[2]:
        gerar_paginas(g[2], saida)


# ---------- o que já está publicado ----------
# o Cloudflare recusa (403) o nome padrão do Python ("Python-urllib"): sem um nome próprio, cada arquivo levava três
# tentativas perdidas antes de cair na reserva
CABECALHOS = {"User-Agent": "sola-audio/1.0 (+https://solabiblia.com.br)"}


def pegar(caminho, tentativas=3):
    """bytes de audio/<caminho> no endereço publicado (Cloudflare; GitHub Pages de reserva), ou None"""
    for base in PUBLICADO:
        for n in range(tentativas):
            try:
                with urllib.request.urlopen(urllib.request.Request(base + caminho, headers=CABECALHOS), timeout=120) as r:
                    return r.read()
            except urllib.error.HTTPError as erro:
                if 400 <= erro.code < 500 and erro.code != 429:
                    break                                # não adianta repetir: tenta o outro endereço
            except Exception:
                pass
            time.sleep(2 * (n + 1))
    return None


def pegar_json(caminho):
    b = pegar(caminho)
    return json.loads(b) if b else None


_indice = None


def indice_publicado(obrigatorio=False):
    global _indice
    if _indice is None:
        _indice = pegar_json("indice.json") or {}
    if obrigatorio and not _indice.get("livros"):
        if os.environ.get("PERMITIR_VAZIO") == "1":
            return _indice
        sys.exit("Não consegui ler o indice.json publicado: sem ele, publicar agora apagaria o que está no ar. "
                 "Tente de novo mais tarde (ou, para publicar do zero de propósito, PERMITIR_VAZIO=1).")
    return _indice


_tempos_pub = {}


def tempos_publicados(col):
    if col not in _tempos_pub:
        idx = indice_publicado()
        _tempos_pub[col] = (pegar_json(f"p/{col}/tempos.json?v={idx.get('gerado', '')}") or {}) \
            if col in idx.get("paginas", {}) else {}
    return _tempos_pub[col]


def baixar_pagina(pg, ent, saida):
    """traz do ar as partes de uma página já publicada; True se veio tudo"""
    pasta = Path(saida) / "p" / pg
    pasta.mkdir(parents=True, exist_ok=True)
    v = indice_publicado().get("gerado", "")
    for n in range(1, len(ent.get("p", [0])) + 1):
        b = pegar(f"p/{pg}/{n}.ogg?v={v}")
        if not b:
            return False
        (pasta / f"{n}.ogg").write_bytes(b)
    (pasta / "_t.json").write_text(json.dumps(ent, separators=(",", ":")))
    return True


# ---------- síntese ----------
_voz = None


def voz():
    global _voz
    if _voz is None:
        from piper import PiperVoice
        _voz = PiperVoice.load(str(VOZ))
    return _voz


def sintetizar(texto, onde):
    import numpy as np
    pedacos = [np.frombuffer(ch.audio_int16_bytes, dtype=np.int16).astype(np.float32) / 32768
               for ch in voz().synthesize(texto)]
    if not pedacos:                                    # só pontuação: a voz não diz nada
        print(f"  aviso: {onde} sem fala: {texto!r}", flush=True)
        return None
    x = np.concatenate(pedacos)
    n = int(FADE * SR)
    if len(x) > 2 * n:
        rampa = np.linspace(0, 1, n, dtype=np.float32)
        x[:n] *= rampa; x[-n:] *= rampa[::-1]
    return x


def codificar(audio, destino):
    import numpy as np
    wav = destino.with_suffix(".wav")
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-c:a", "libopus", "-b:a", "24k",
                    "-application", "voip", str(destino)], check=True)
    wav.unlink()


def gerar(livros, saida):
    import numpy as np
    from piper import PiperVoice
    voz = PiperVoice.load(str(VOZ))
    sil = np.zeros(int(SILENCIO * SR), dtype=np.float32)
    n = int(FADE * SR); rampa = np.linspace(0, 1, n, dtype=np.float32)
    for livro in livros:
        pasta = Path(saida) / livro; pasta.mkdir(parents=True, exist_ok=True)
        tempos, inicio = {}, time.time()
        for c, versos in enumerate(json.load(open(TEXTOS / f"{livro}.json")), 1):
            blocos, ts, t0 = [], [], 0.0
            for v in versos:
                texto = normalizar(v)
                ts.append(round(t0, 3))
                if not texto:
                    blocos.append(sil); t0 += len(sil) / SR
                    continue
                pedacos = [np.frombuffer(ch.audio_int16_bytes, dtype=np.int16).astype(np.float32) / 32768
                           for ch in voz.synthesize(texto)]
                if not pedacos:                         # só pontuação: a voz não diz nada, fica o silêncio
                    print(f"  aviso: {livro} {c}:{len(ts)} sem fala: {texto!r}", flush=True)
                    blocos.append(sil); t0 += len(sil) / SR
                    continue
                x = np.concatenate(pedacos)
                if len(x) > 2 * n:
                    x[:n] *= rampa; x[-n:] *= rampa[::-1]
                blocos += [x, sil]; t0 += (len(x) + len(sil)) / SR
            audio = np.concatenate(blocos[:-1])
            wav = pasta / f"{c}.wav"
            with wave.open(str(wav), "wb") as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
                w.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-c:a", "libopus", "-b:a", "24k",
                            "-application", "voip", str(pasta / f"{c}.ogg")], check=True)
            wav.unlink()
            h = hashlib.sha1("\n".join(versos).encode()).hexdigest()[:10]
            tempos[c] = {"t": ts, "d": round(len(audio) / SR, 2), "h": h}
        (pasta / "tempos.json").write_text(json.dumps(tempos, separators=(",", ":")))
        fala = sum(x["d"] for x in tempos.values())
        print(f"{livro}: {len(tempos)} capítulos, {fala / 60:.0f} min de fala em {time.time() - inicio:.0f} s", flush=True)


def gerar_paginas(achadas, saida):
    """achadas: {endereço (confissoes/heidelberg/1): trechos}, de paginas_de(); grava audio/p/<página>/<n>.ogg e
    _t.json (juntados depois em tempos.json por coleção, no montar)"""
    import numpy as np
    inicio, feitas, baixadas, fala = time.time(), 0, 0, 0.0
    for pg, it in achadas.items():
        textos = [t for t, _, _ in it]
        h = hash_texto(textos)
        pub = tempos_publicados(colecao(pg)).get(pg)
        if pub and pub.get("h") == h and len(pub.get("t", [])) == len(it) and not REFAZER:
            if baixar_pagina(pg, pub, saida):          # não mudou: o áudio publicado serve
                baixadas += 1; fala += pub.get("d", 0)
                continue
        pasta = Path(saida) / "p" / pg
        pasta.mkdir(parents=True, exist_ok=True)
        for velho in pasta.glob("*.ogg"):
            velho.unlink()
        ts, inis, blocos, local, ini = [], [0.0], [], 0.0, 0.0
        for k, (texto, titulo, _) in enumerate(it):
            # parte nova quando a atual passou de ~15 min (sempre entre dois trechos, nunca no meio de uma frase)
            if blocos and local >= PARTE_MAX:
                blocos.pop()                            # sem o silêncio do fim
                audio = np.concatenate(blocos)
                codificar(audio, pasta / f"{len(inis)}.ogg")
                ini += len(audio) / SR; inis.append(round(ini, 3)); blocos, local = [], 0.0
            ts.append(round(ini + local, 3))
            sil = np.zeros(int((PAUSA_TITULO if titulo else SILENCIO) * SR), dtype=np.float32)
            x = sintetizar(falado(texto), f"{pg} #{k + 1}")
            blocos += ([x] if x is not None else []) + [sil]
            local += ((len(x) if x is not None else 0) + len(sil)) / SR
        blocos.pop()
        audio = np.concatenate(blocos)
        codificar(audio, pasta / f"{len(inis)}.ogg")
        d = round(ini + len(audio) / SR, 2)
        (pasta / "_t.json").write_text(json.dumps({"t": ts, "d": d, "h": h, "p": inis}, separators=(",", ":")))
        feitas += 1; fala += d
    print(f"páginas: {feitas} geradas, {baixadas} reaproveitadas do ar, {fala / 60:.0f} min de fala "
          f"em {time.time() - inicio:.0f} s", flush=True)


# ---------- publicação ----------
def completar(saida):
    """baixa do ar tudo o que está publicado e não foi gerado nesta execução: a publicação substitui tudo, então o que
    ficasse de fora sumiria"""
    saida = Path(saida)
    idx = indice_publicado(obrigatorio=True)
    v = idx.get("gerado", "")
    tarefas = []
    for livro, n in idx.get("livros", {}).items():
        if (saida / livro / "tempos.json").exists():
            continue
        tempos = pegar(f"{livro}/tempos.json?v={v}")
        if not tempos:
            sys.exit(f"Não consegui baixar {livro}/tempos.json publicado")
        (saida / livro).mkdir(parents=True, exist_ok=True)
        (saida / livro / "tempos.json").write_bytes(tempos)
        tarefas += [(f"{livro}/{c}.ogg?v={v}", saida / livro / f"{c}.ogg") for c in json.loads(tempos)]
    paginas = 0
    for col in idx.get("paginas", {}):
        for pg, ent in tempos_publicados(col).items():
            pasta = saida / "p" / pg
            if (pasta / "_t.json").exists():
                continue                                # gerada (ou já baixada) nesta execução
            pasta.mkdir(parents=True, exist_ok=True)
            (pasta / "_t.json").write_text(json.dumps(ent, separators=(",", ":")))
            tarefas += [(f"p/{pg}/{n}.ogg?v={v}", pasta / f"{n}.ogg") for n in range(1, len(ent.get("p", [0])) + 1)]
            paginas += 1

    def baixar(t):
        b = pegar(t[0])
        if b:
            t[1].write_bytes(b)
        return b is not None
    with cf.ThreadPoolExecutor(16) as ex:
        falhas = [t[0] for t, ok in zip(tarefas, ex.map(baixar, tarefas)) if not ok]
    if falhas:
        sys.exit(f"{len(falhas)} arquivos publicados não vieram (ex.: {falhas[:3]}); nada foi publicado")
    print(f"completar: {len(tarefas)} arquivos baixados do ar ({paginas} páginas)", flush=True)


def montar(saida):
    """junta os _t.json das páginas no tempos.json de cada coleção"""
    base = Path(saida) / "p"
    cols = {}
    for t in sorted(base.rglob("_t.json")) if base.is_dir() else []:
        pg = t.parent.relative_to(base).as_posix()
        cols.setdefault(colecao(pg), {})[pg] = json.loads(t.read_text())
        t.unlink()
    for col, tempos in cols.items():
        (base / col).mkdir(parents=True, exist_ok=True)
        (base / col / "tempos.json").write_text(json.dumps(dict(sorted(tempos.items())), separators=(",", ":"),
                                                           ensure_ascii=False))
    print(f"montar: {len(cols)} coleções, {sum(len(t) for t in cols.values())} páginas")


def indice(saida):
    """audio/indice.json: livros e capítulos (e coleções e páginas) com áudio, para o site saber o que tocar"""
    saida = Path(saida)
    livros, paginas = {}, {}
    for p in sorted(saida.glob("*/tempos.json")):
        livros[p.parent.name] = len(json.loads(p.read_text()))
    if (saida / "p").is_dir():
        for p in sorted((saida / "p").rglob("tempos.json")):
            paginas[p.parent.relative_to(saida / "p").as_posix()] = len(json.loads(p.read_text()))
    (saida / "indice.json").write_text(json.dumps(
        {"voz": "faber", "formato": "ogg-opus-24k", "gerado": time.strftime("%Y%m%d%H%M"), "livros": livros,
         "paginas": paginas}, separators=(",", ":")))
    print(f"{len(livros)} livros e {len(paginas)} coleções de páginas no índice")


def conferir(saida):
    """trava antes de publicar: nada do que está no ar pode diminuir, e nenhum arquivo passa do limite do Cloudflare"""
    saida = Path(saida)
    novo = json.loads((saida / "indice.json").read_text())
    pub = indice_publicado(obrigatorio=True)
    erros = [f"livro {l}: {n} capítulos no ar, {novo['livros'].get(l, 0)} agora"
             for l, n in pub.get("livros", {}).items() if novo["livros"].get(l, 0) < n]
    erros += [f"coleção {c}: {n} páginas no ar, {novo['paginas'].get(c, 0)} agora"
              for c, n in pub.get("paginas", {}).items() if novo["paginas"].get(c, 0) < n]
    grandes = [str(f) for f in saida.rglob("*") if f.is_file() and f.stat().st_size > 24 * 2 ** 20]
    erros += [f"arquivo acima de 24 MiB: {f}" for f in grandes]
    if erros:
        sys.exit("Publicação recusada:\n  " + "\n  ".join(erros))
    print(f"conferido: {sum(novo['livros'].values())} capítulos em {len(novo['livros'])} livros, "
          f"{sum(novo['paginas'].values())} páginas em {len(novo['paginas'])} coleções")


if __name__ == "__main__":
    cmd, args = sys.argv[1], sys.argv[2:]
    saida = args[args.index("--saida") + 1] if "--saida" in args else "site/audio"
    if cmd == "plano":
        plano(args[0], int(args[1]))
    elif cmd == "parte":
        parte(args[0], int(args[1]), int(args[2]), saida)
    elif cmd == "livros":
        gerar(escopo(args[0]), saida)
    elif cmd == "paginas":
        gerar_paginas(paginas_de(escopo_paginas(args[0])), saida)
    elif cmd == "mudancas":
        mudancas()
    elif cmd in ("completar", "montar", "indice", "conferir"):
        globals()[cmd](saida)
    else:
        sys.exit(__doc__)
