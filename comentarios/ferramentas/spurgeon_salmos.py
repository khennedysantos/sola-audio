"""Charles H. Spurgeon, O Tesouro de Davi (The Treasury of David, 1869–1885), Salmos 1 a 57: só a exposição dele e a
introdução de cada salmo (título, assunto, divisão). Ficam de fora as citações de outros autores ("Explanatory Notes and
Quaint Sayings"), as sugestões para pregadores e as notas de rodapé.

Fonte: volumes 1 e 2 no Projeto Gutenberg (nº 79723 e 79727, revisados, domínio público), baixados de
https://www.gutenberg.org/cache/epub/<n>/pg<n>-images.html para comentarios/fontes/gutenberg/<n>.html (fora do git). Os
Salmos 58 a 150 ainda não têm texto livre e limpo: quando os volumes 3 a 6 saírem lá, acrescente-os em VOLUMES.

O livro imprime um ou mais versículos e depois comenta. Este script põe cada parágrafo no versículo que ele explica: pelo
número no começo ("2, 3."), pela frase do versículo citada no começo do parágrafo ou, sem isso, no versículo em que já
estava. Nunca volta atrás. Os versículos impressos saem (o site já os mostra); as referências em romanos ("Psalm xc. 1")
passam a algarismos. AJUSTES corrige à mão o que a conta errar.

Grava comentarios/dados/spurgeon-salmos.json no formato das obras dos Pais (gemini_pais.py), um "cap" por salmo:
  secoes: [{"n": versículo (0 = introdução), "v": "23:1", "q": ordem de abertura, "en": …, "pt": …}]
A tradução já feita é mantida quando o inglês não mudou.

uso: python3 comentarios/ferramentas/spurgeon_salmos.py"""
import difflib, html, json, re
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
KJV = BASE.parents[1] / "logos-biblia/data/bibles/kjv/PSA.json"        # o repositório do site, clonado ao lado
SAIDA = BASE / "dados" / "spurgeon-salmos.json"
VOLUMES = [(79723, 1, 26), (79727, 27, 57)]
NAO_SAO_VERSO = {"c005", "c006", "c011"}            # as classes dos parágrafos de comentário
AJUSTES = {}                                        # (salmo, começo do parágrafo): versículo
ROMANOS = {"i": 1, "v": 5, "x": 10, "l": 50, "c": 100}


def romano(r):
    n = [ROMANOS[x] for x in r.lower()]
    return sum(-a if i + 1 < len(n) and a < n[i + 1] else a for i, a in enumerate(n))


def limpar(x):
    x = re.sub(r'<span class="sc">Lord(’s)?</span>', lambda m: "LORD" + (m[1] or ""), x)
    x = html.unescape(re.sub(r"<[^>]+>", "", x))
    x = re.sub(r"\s+", " ", re.sub(r"\[\d+\]", "", x)).strip()
    x = re.sub(r"((?:[1-3] )?[A-Z][a-z]+\.?),? ([ivxlc]+)\. (\d+)", lambda m: f"{m[1]} {romano(m[2])}:{m[3]}", x)
    x = re.sub(r"\b(Psalms?|Ps\.) ([ivxlc]+)\b\.?(?= [a-z]|[,;:)—]|$)", lambda m: f"{m[1]} {romano(m[2])}", x)
    x = re.sub(r"(?<![’\w])(?=[ivxlc]{2,}\b)(c?(?:xc|xl|l?x{0,3})(?:ix|iv|v?i{0,3}))\. (?=\d)", lambda m: f"{romano(m[1])}:", x)
    return re.sub(r"(?<![’\w])(?=[ivxlc]{2,}\b)(c?(?:xc|xl|l?x{0,3})(?:ix|iv|v?i{0,3}))(?![a-z])(?:\.(?=\W? ?[a-z,;:)]))?",
                  lambda m: str(romano(m[1])), x)


def palavras(x):
    return re.sub(r"[^a-z ]", "", x.lower().replace("—", " ").replace("-", " ")).split()


def blocos(seg):
    """(classe, texto) de cada parágrafo, poema ou tabela, na ordem"""
    for m in re.finditer(r'<p class="(c\d+)"[^>]*>(.*?)</p>|<div class="linegroup">(.*?)</div>\s*</div>\s*</div>|<table.*?</table>', seg, re.S):
        if m[1]:
            yield m[1], limpar(m[2])
        elif m[3] is not None:
            linhas = [limpar(x) for x in re.findall(r'<div class="line[^"]*">(.*?)</div>', m[0], re.S)]
            yield "poema", "\n".join(x for x in linhas if x)
        else:
            yield "poema", "\n".join(" ".join(limpar(c) for c in re.findall(r"<td.*?</td>", l, re.S))
                                     for l in re.findall(r"<tr>.*?</tr>", m[0], re.S))


def salmo(n, intro, expo, kjv, avisos):
    total, ini = len(kjv), [t for _, t in blocos(intro) if t]
    versos, impresso, cur, comentou = {}, 0, 1, True
    for classe, t in blocos(expo):
        if not t:
            continue
        prox = impresso + 1
        if classe not in NAO_SAO_VERSO and classe != "poema" and prox <= total:
            alvo, sem = palavras(kjv[prox - 1]), palavras(re.sub(r"^\d+\s", "", t))
            alvo = alvo[-len(sem) - 2:]                  # na KJV do site, o título do salmo vem no versículo 1
            if difflib.SequenceMatcher(None, alvo, sem).ratio() > .6:
                if comentou:
                    cur = prox
                impresso, comentou = prox, False
                continue
            avisos.append(f"Sl {n}: parágrafo {classe} que não é o versículo {prox}: {t[:70]}")
        comentou = True
        m = re.match(r"(\d+)(?:(?:,| and|, and|—|-) ?\d+)*\. ", t)
        ajuste = next((v for (s, c), v in AJUSTES.items() if s == n and t.startswith(c)), None)
        if ajuste:
            cur = ajuste
        elif m and 1 <= int(m[1]) <= total:
            if int(m[1]) < cur:
                avisos.append(f"Sl {n}: número {m[1]} depois do {cur}: {t[:60]}")
            cur, t = int(m[1]), t[m.end():]
        elif re.match(r"[“‘]", t):
            frase = " ".join(palavras(re.split(r"[”]", t[1:])[0]))
            if len(frase) > 7:
                for v in range(cur, impresso + 1):
                    if f" {frase} " in f" {' '.join(palavras(kjv[v - 1]))} ":
                        cur = v
                        break
        versos.setdefault(cur, []).append(t)
    if impresso != total:
        avisos.append(f"Sl {n}: impressos {impresso} de {total} versículos")
    secoes = [{"n": 0, "v": f"{n}:1", "q": 0, "en": "\n\n".join(ini), "pt": ""}] if ini else []
    return secoes + [{"n": v, "v": f"{n}:{v}", "q": 1, "en": "\n\n".join(p), "pt": ""} for v, p in sorted(versos.items())]


def principal():
    kjv = json.loads(KJV.read_text(encoding="utf-8"))
    antes = {}
    if SAIDA.exists():
        for c in json.loads(SAIDA.read_text(encoding="utf-8"))["livros"][0]["caps"]:
            antes.update({(c["n"], s["n"]): s for s in c["secoes"]})
    caps, avisos = [], []
    for arq, de, ate in VOLUMES:
        s = (BASE / "fontes" / "gutenberg" / f"{arq}.html").read_text(encoding="utf-8")
        h = [(m.start(), m.end(), re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", m[1])).strip())
             for m in re.finditer(r"<h[23][^>]*>(.*?)</h[23]>", s, re.S)]
        n = de - 1
        for i, (_, fim, t) in enumerate(h):
            if not t.startswith("PSALM"):
                continue
            n += 1
            assert romano(t.split()[1].strip(".")) == n, (n, t)
            seg = s[fim:next(a for a, _, x in h[i + 1:] if x.startswith("EXPLANATORY"))]
            intro, expo = re.split(r"<(?:h3|p)[^>]*>\s*EXPOSITION\.\s*</(?:h3|p)>", seg)   # no 37 o título é um parágrafo
            caps.append({"n": n, "titulo_en": f"Psalm {n}", "titulo": f"Salmo {n}",
                         "secoes": salmo(n, intro, expo, kjv[n - 1], avisos)})
        assert n == ate, (arq, n)
    for c in caps:
        for s in c["secoes"]:
            a = antes.get((c["n"], s["n"]))
            if a and a["en"] == s["en"]:
                s["pt"] = a["pt"]
    SAIDA.write_text(json.dumps({"id": "spurgeon-salmos", "usfm": "PSA", "livros": [{"n": 1, "caps": caps}]},
                                ensure_ascii=False, indent=1), encoding="utf-8")
    sec = [s for c in caps for s in c["secoes"]]
    print(f"{len(caps)} salmos, {len(sec)} seções, {sum(len(s['en']) for s in sec):,} caracteres, maior {max(len(s['en']) for s in sec)}")
    print("\n".join(avisos))


if __name__ == "__main__":
    principal()
