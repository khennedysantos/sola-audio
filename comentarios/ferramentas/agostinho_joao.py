"""Agostinho, os 124 sermões (tratados) sobre o Evangelho de João, no inglês de John Gibb e James Innes (Nicene and
Post-Nicene Fathers, série 1, vol. 7, 1888, domínio público), do npnf107.xml da CCEL:
https://www.ccel.org/ccel/schaff/npnf107.xml, em comentarios/fontes/ (fora do git).

Os sermões têm seções numeradas, não notas por versículo. Este script liga cada seção ao versículo de João que ela
explica: procura nas citações entre aspas as palavras dos versículos do trecho do sermão (na KJV) e escolhe a sequência
que melhor combina sem voltar atrás dentro do sermão. AJUSTES corrige à mão o que a conta errar.

Grava comentarios/dados/agostinho-joao.json no formato das obras do logos-biblia (data/pais/), para o gemini_pais.py traduzir:
livros[0].caps = sermões, cada um com secoes = [{n, v: "1:6", q: quanto a seção cita o versículo, en, pt}]. A tradução que
já existe é preservada enquanto o inglês da seção não muda.

uso: python3 comentarios/ferramentas/agostinho_joao.py [--relatorio]"""
import html, json, re, sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
FONTE = RAIZ / "fontes/npnf107.xml"
SAIDA = RAIZ / "dados/agostinho-joao.json"
KJV = RAIZ.parents[1] / "logos-biblia/data/bibles/kjv/JHN.json"      # o repositório do site, clonado ao lado
AJUSTES = {}            # {(sermão, seção): "capítulo:versículo"}
VAZIAS = set("the and that of to in a is it he his him i ye you they them was were be for not with unto which are this but have "
             "as my me we us our shall will on by from hath had if said say saith what who also when then there did do so no one all "
             "at an or thou thee thy your their because".split())
# trechos que a CCEL marca errado ou deixa de marcar (conferidos com o texto do sermão)
TRECHOS = {17: [((5, 1), (5, 18))], 44: [((9, 1), (9, 41))], 63: [((13, 31), (13, 32))], 113: [((18, 13), (18, 27))]}


def palavras(t):
    return [p for p in re.findall(r"[a-z]+", t.lower())]


def referencia(osis):
    """'Bible:Exod.3.14' → 'Exodus 3:14'"""
    out = []
    for r in osis.replace("Bible:", "").split():
        a, _, b = r.partition("-")
        p = a.split(".")
        if len(p) < 2 or p[0] not in NOMES:
            return ""
        s = f"{NOMES[p[0]]} {p[1]}" + (f":{p[2]}" if len(p) > 2 else "")
        q = b.split(".")
        if len(q) == 3 and len(p) > 2:
            s += f"-{q[2]}" if q[1] == p[1] else f"-{q[1]}:{q[2]}"
        out.append(s)
    return "; ".join(out)


NOMES = dict(zip("Gen Exod Lev Num Deut Josh Judg Ruth 1Sam 2Sam 1Kgs 2Kgs 1Chr 2Chr Ezra Neh Esth Job Ps Prov Eccl Song Isa Jer Lam "
                 "Ezek Dan Hos Joel Amos Obad Jonah Mic Nah Hab Zeph Hag Zech Mal Matt Mark Luke John Acts Rom 1Cor 2Cor Gal Eph Phil "
                 "Col 1Thess 2Thess 1Tim 2Tim Titus Phlm Heb Jas 1Pet 2Pet 1John 2John 3John Jude Rev".split(),
                 "Genesis,Exodus,Leviticus,Numbers,Deuteronomy,Joshua,Judges,Ruth,1 Samuel,2 Samuel,1 Kings,2 Kings,1 Chronicles,"
                 "2 Chronicles,Ezra,Nehemiah,Esther,Job,Psalm,Proverbs,Ecclesiastes,Song of Solomon,Isaiah,Jeremiah,Lamentations,"
                 "Ezekiel,Daniel,Hosea,Joel,Amos,Obadiah,Jonah,Micah,Nahum,Habakkuk,Zephaniah,Haggai,Zechariah,Malachi,Matthew,Mark,"
                 "Luke,John,Acts,Romans,1 Corinthians,2 Corinthians,Galatians,Ephesians,Philippians,Colossians,1 Thessalonians,"
                 "2 Thessalonians,1 Timothy,2 Timothy,Titus,Philemon,Hebrews,James,1 Peter,2 Peter,1 John,2 John,3 John,Jude,"
                 "Revelation".split(",")))


def nota(m):
    """nota que só dá a referência bíblica vira '(Exodus 3:14)'; as dos editores ficam de fora"""
    c = m.group(0)
    refs = re.findall(r'<scripRef[^>]*osisRef="([^"]+)"[^>]*>(.*?)</scripRef>', c, re.S)
    resto = re.sub(r"<scripRef.*?</scripRef>|<[^>]+>", "", c, flags=re.S)
    if not refs or re.search(r"[A-Za-z]{4,}", html.unescape(resto)):
        return ""
    r = "; ".join(x for x in (referencia(o) for o, _ in refs) if x)
    return f" ({r})" if r else ""


def limpar(t):
    t = re.sub(r"<note.*?</note>", nota, t, flags=re.S)
    t = html.unescape(re.sub(r"<[^>]+>", "", t))
    t = re.sub(r"\s+", " ", t).strip()
    return re.sub(r"([.,;:?!”’]*) (\((?:\d )?[A-Z][a-z]+[^()]*\))([.,;:?!])", r"\1 \2\3", t)


def sermoes():
    x = FONTE.read_text(encoding="utf-8")
    x = x[x.index("Lectures or Tractates on the Gospel"):x.index("Ten Homilies on the First Epistle", x.index("Lectures or Tractates on the Gospel"))]
    # as notas têm <p> dentro: tira os <p> das notas antes de cortar em parágrafos
    x = re.sub(r"<note.*?</note>", lambda m: re.sub(r"</?p\b[^>]*>", "", m.group(0)), x, flags=re.S)
    partes = re.split(r'(?=<div2 type=")', x)[1:]
    for t, p in enumerate(partes, 1):
        osis = re.findall(r'<scripCom[^>]*osisRef="([^"]+)"', p)
        trecho = []
        for o in " ".join(osis).replace("Bible:", "").split():
            a, _, b = o.partition("-")
            a, b = a.split("."), (b or a).split(".")
            if a[0] == "John" and len(a) == 3:
                trecho.append(((int(a[1]), int(a[2])), (int(b[1]), int(b[2])) if len(b) == 3 else (int(a[1]), int(a[2]))))
        # os cabeçalhos vêm antes ou dentro do parágrafo que marca o trecho de João
        p_ = p[p.index("</p>", p.index("<scripCom")):] if "<scripCom" in p else p
        titulo = re.search(r'title="([^"]*)"', p)[1]
        secoes, n = [], 0
        for cl, par in re.findall(r"<p\b([^>]*)>(.*?)</p>", p_, re.S):
            if re.search(r'class="c(20|13)"', cl):
                continue
            par = limpar(par)
            if not par:
                continue
            m = re.match(r"(\d+)\s*\.\s*", par)
            if not secoes or (m and int(m[1]) == n + 1):
                n = int(m[1]) if m else 1
                secoes.append([n, par[m.end():] if m else par])
            else:
                secoes[-1][1] += "\n\n" + par
        yield t, titulo, TRECHOS.get(t, trecho), secoes


def principal():
    kjv = json.loads(KJV.read_text(encoding="utf-8"))
    velho_ = json.loads(SAIDA.read_text(encoding="utf-8")) if SAIDA.exists() else {"livros": [{"caps": []}]}
    antes = {(c["n"], s["n"]): s for c in velho_["livros"][0]["caps"] for s in c["secoes"]}
    todos = [(c + 1, v + 1) for c, cap in enumerate(kjv) for v in range(len(cap))]
    # peso de cada palavra e de cada par: raro vale mais
    saida, rel = [], []
    for t, titulo, trecho, secoes in sermoes():
        vs = [cv for cv in todos if any(a <= cv <= b for a, b in trecho)]
        if not vs:
            raise SystemExit(f"sermão {t}: sem trecho de João ({titulo})")
        toks = [palavras(kjv[c - 1][v - 1]) for c, v in vs]
        tri = [{tuple(k[i:i + 3]) for i in range(len(k) - 2)} for k in toks]
        nota_ = []
        for n, en in secoes:
            linha = [0.0] * len(vs)
            for q in re.findall(r"“([^”]+)”", en):
                w = palavras(q)
                g = {tuple(w[i:i + 3]) for i in range(len(w) - 2)}
                s = [len(g & x) for x in tri]
                m = max(s) if s else 0
                if m:
                    for i, z in enumerate(s):
                        if z == m:
                            linha[i] += min(m, 8)
            nota_.append(linha)
        # programação dinâmica: a sequência não volta atrás; pequena preferência por ficar onde está
        N, V = len(secoes), len(vs)
        melhor = [[0.0] * V for _ in range(N)]
        de = [[0] * V for _ in range(N)]
        for i in range(N):
            topo, arg = float("-inf"), 0
            for j in range(V):
                if i == 0:
                    topo, arg = -0.4 * j, j
                    melhor[i][j] = nota_[i][j] - 0.4 * j
                    continue
                if melhor[i - 1][j] >= topo:
                    topo, arg = melhor[i - 1][j], j
                melhor[i][j], de[i][j] = topo + nota_[i][j] - (0.01 * (j - arg)), arg
        j = max(range(V), key=lambda k: melhor[-1][k])
        cam = [j]
        for i in range(N - 1, 0, -1):
            j = de[i][j]
            cam.append(j)
        cam.reverse()
        for (n, en), j, linha in zip(secoes, cam, nota_):
            v = AJUSTES.get((t, n)) or "%d:%d" % vs[j]
            velho = antes.get((t, n), {})
            saida.append({"t": t, "n": n, "v": v, "q": round(linha[j]), "en": en, "pt": velho.get("pt", "") if velho.get("en") == en else ""})
            rel.append((t, n, v, round(linha[j], 1), len(en), en[:90]))
        faltam = [n for n in range(1, secoes[-1][0] + 1) if n not in [s[0] for s in secoes]]
        if faltam:
            print(f"sermão {t}: seções fora da contagem {faltam}")
    SAIDA.parent.mkdir(exist_ok=True)
    caps = {}
    for x in saida:
        caps.setdefault(x["t"], []).append({k: x[k] for k in ("n", "v", "q", "en", "pt")})
    SAIDA.write_text(json.dumps({"id": "agostinho-joao", "usfm": "JHN", "livros": [{"n": 1, "caps": [
        {"n": t, "titulo_en": f"Tractate {t}", "titulo": f"Sermão {t}", "secoes": ss} for t, ss in caps.items()]}]},
        ensure_ascii=False, indent=1), encoding="utf-8")
    cob = {s["v"] for s in saida}
    print(f"{max(s['t'] for s in saida)} sermões, {len(saida)} seções, {sum(len(s['en']) for s in saida)} letras; "
          f"{len(cob)} de {len(todos)} versículos com começo de seção; maior {max(len(s['en']) for s in saida)}; "
          f"sem citação do versículo escolhido: {sum(1 for r in rel if r[3] == 0)}")
    if "--relatorio" in sys.argv:
        for r in rel:
            print(*r, sep=" | ")


if __name__ == "__main__":
    principal()
