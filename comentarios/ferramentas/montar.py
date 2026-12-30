"""Monta os arquivos dos comentários que o Sola lê do Cloudflare (sola-comentarios.pages.dev).

De comentarios/dados/<obra>.json saem site/<autor>/{pt,en}/<LIVRO>/<cap>.json:
  {"14": {"k": 0, "s": [["Sermão 2, 15", "texto"], …]}}   k = a seção que mais cita o versículo, a que o site abre primeiro
O português de um capítulo só sai quando todas as seções dele estão traduzidas. Escreve também indice.json, com os
capítulos prontos de cada autor e o hash de cada livro: copie-o para data/commentaries/autores.json do logos-biblia.
As correções conferidas ficam em comentarios/correcoes.json (k = "sermão|seção", ou "*" para trocar em toda a obra;
palavra: true = todas as vezes em que a palavra inteira aparece na seção) e entram
aqui, na montagem: assim a tradução do dia seguinte pode ser copiada por cima de dados/ sem apagá-las.

uso: python3 comentarios/ferramentas/montar.py [pasta de saída] [--parcial]   (--parcial: prévia, com o que já está traduzido)"""
import hashlib, json, re, sys
from pathlib import Path

DADOS = Path(__file__).resolve().parents[1] / "dados"
# id do autor no site: (arquivo de dados, nome da parte em português e em inglês)
# (sem nome da parte: obra que comenta versículo a versículo; só a introdução, n = 0, leva rótulo)
AUTORES = {"agostinho": [("agostinho-joao", "Sermão", "Tractate")], "spurgeon": [("spurgeon-salmos", "", "")]}
INTRODUCAO = {"pt": "Introdução ao salmo", "en": "Introduction to the psalm"}


def corrigir(obra, arq):
    lista = json.loads((DADOS.parent / "correcoes.json").read_text(encoding="utf-8")).get(arq, [])
    secoes = {f"{c['n']}|{s['n']}": s for c in obra["livros"][0]["caps"] for s in c["secoes"]}
    for x in lista:
        for s in secoes.values() if x["k"] == "*" else [secoes[x["k"]]]:
            if not s["pt"]:
                continue
            if x.get("palavra"):
                s["pt"] = re.sub(rf"\b{x['de']}\b", x["para"], s["pt"])
                continue
            if x["k"] != "*" and s["pt"].count(x["de"]) != 1:
                sys.exit(f"{arq} {x['k']}: a correção não acha (uma vez só) \"{x['de']}\"")
            s["pt"] = s["pt"].replace(x["de"], x["para"])


def separar(obra):
    """Versículo marcado de outro jeito na edição ("3.—", "Verse 4.—") ficou no fim da seção de cima: vira uma seção dele."""
    marca = re.compile(r"(?m)^(?:Verse |Versículo )?(\d+)(?:, \d+)*\. ?— ?")
    for c in obra["livros"][0]["caps"]:
        novas = []
        for s in c["secoes"]:
            partes = {k: marca.split(s[k] or "") for k in ("en", "pt")}
            nums = partes["en"][1::2]
            if s["pt"] and partes["pt"][1::2] != nums:
                sys.exit(f"{obra['id']} {c['n']}|{s['n']}: os versículos marcados no português não são os do inglês")
            for i, n in enumerate([s["n"], *nums]):
                en, pt = (partes[k][2 * i].strip() if s[k] else s[k] for k in ("en", "pt"))
                if en:
                    novas.append({**s, "n": int(n), "v": f"{s['v'].split(':')[0]}:{max(1, int(n))}", "en": en, "pt": pt})
        c["secoes"] = novas


def principal():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    saida, parcial = Path(args[0] if args else "site"), "--parcial" in sys.argv
    indice = {}
    for autor, obras in AUTORES.items():
        livros = {}
        for arq, parte_pt, parte_en in obras:
            obra = json.loads((DADOS / f"{arq}.json").read_text(encoding="utf-8"))
            corrigir(obra, arq)
            if not parte_pt:
                separar(obra)
            usfm = obra["usfm"]
            caps = {}
            for c in obra["livros"][0]["caps"]:
                for s in c["secoes"]:
                    cap, v = s["v"].split(":")
                    caps.setdefault(cap, {}).setdefault(v, []).append((c["n"], s))
            prontos, h = [], hashlib.sha1()
            for lingua, parte, campo in (("en", parte_en, "en"), ("pt", parte_pt, "pt")):
                for cap, versos in sorted(caps.items(), key=lambda x: int(x[0])):
                    completo = all(s["pt"] for ss in versos.values() for _, s in ss)
                    if lingua == "pt" and not completo and not parcial:
                        continue
                    doc = {}
                    for v, ss in sorted(versos.items(), key=lambda x: int(x[0])):
                        ss = [(n, s) for n, s in ss if s[campo]]
                        if ss:
                            k = max(range(len(ss)), key=lambda i: (ss[i][1]["q"], -i))
                            doc[v] = {"k": k, "s": [[f"{parte} {n}, {s['n']}" if parte else "" if s["n"] else INTRODUCAO[lingua], s[campo]] for n, s in ss]}
                    if not doc:
                        continue
                    txt = json.dumps(doc, ensure_ascii=False, separators=(",", ":"))
                    h.update(txt.encode())
                    destino = saida / autor / lingua / usfm / f"{cap}.json"
                    destino.parent.mkdir(parents=True, exist_ok=True)
                    destino.write_text(txt, encoding="utf-8")
                    if lingua == "pt":
                        prontos.append(int(cap))
            livros[usfm] = {"pt": prontos, "en": sorted(map(int, caps)), "v": h.hexdigest()[:8]}
            print(f"{autor} {usfm}: {len(prontos)} de {len(caps)} capítulos em português")
        indice[autor] = livros
    saida.mkdir(parents=True, exist_ok=True)
    (saida / "indice.json").write_text(json.dumps(indice, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    principal()
