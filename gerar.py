"""Gera o áudio da Bíblia Livre (texto do repositório logos-biblia) para o "Ouvir" do Sola (https://solabiblia.com.br), com a voz faber do Piper.

Cada versículo é sintetizado à parte, com 5 ms de suavização nas pontas e 300 ms de silêncio entre eles; o capítulo
inteiro é codificado uma vez só em Opus 24 kbps (.ogg). Para cada livro sai um tempos.json com o início de cada
versículo (o site usa para destacar o versículo e pular de um a outro).

uso:
  python3 gerar.py plano <escopo> <partes>      imprime a divisão dos livros em <partes> grupos (JSON para a matrix)
  python3 gerar.py livros MAT,MRK [--saida site/audio]
escopo: nt, at, salmos, tudo ou códigos separados por vírgula (MAT,PSA)"""
import hashlib, json, os, re, subprocess, sys, time, wave
from pathlib import Path

TEXTOS = Path(os.environ.get("TEXTOS", "textos/data/bibles/blivre"))
VOZ = Path(os.environ.get("VOZ", "vozes/pt_BR-faber-medium.onnx"))
SR, SILENCIO, FADE = 22050, 0.30, 0.005

AT = ("GEN EXO LEV NUM DEU JOS JDG RUT 1SA 2SA 1KI 2KI 1CH 2CH EZR NEH EST JOB PSA PRO ECC SNG ISA JER LAM EZK "
      "DAN HOS JOL AMO OBA JON MIC NAM HAB ZEP HAG ZEC MAL").split()
NT = ("MAT MRK LUK JHN ACT ROM 1CO 2CO GAL EPH PHP COL 1TH 2TH 1TI 2TI TIT PHM HEB JAS 1PE 2PE 1JN 2JN 3JN "
      "JUD REV").split()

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


def escopo(e):
    if e == "tudo":
        return AT + NT
    if e == "nt":
        return NT
    if e == "at":
        return AT
    livros = []
    for x in e.split(","):
        livros += {"nt": NT, "at": AT, "salmos": ["PSA"]}.get(x.strip().lower(), [x.strip().upper()])
    return list(dict.fromkeys(livros))


def tamanho(livro):
    return sum(len(v) for c in json.load(open(TEXTOS / f"{livro}.json")) for v in c)


def plano(e, partes):
    """divide os livros em grupos de tamanho parecido (o maior primeiro no grupo mais leve)"""
    grupos = [[0, []] for _ in range(partes)]
    for livro in sorted(escopo(e), key=tamanho, reverse=True):
        g = min(grupos, key=lambda x: x[0])
        g[0] += tamanho(livro); g[1].append(livro)
    print(json.dumps({"parte": [",".join(g[1]) for g in grupos if g[1]]}))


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


def indice(saida):
    """audio/indice.json: livros e capítulos com áudio, para o site saber o que tocar"""
    livros = {}
    for p in sorted(Path(saida).glob("*/tempos.json")):
        livros[p.parent.name] = len(json.loads(p.read_text()))
    (Path(saida) / "indice.json").write_text(json.dumps(
        {"voz": "faber", "formato": "ogg-opus-24k", "gerado": time.strftime("%Y%m%d%H%M"), "livros": livros},
        separators=(",", ":")))
    print(f"{len(livros)} livros no índice")


if __name__ == "__main__":
    cmd, args = sys.argv[1], sys.argv[2:]
    saida = args[args.index("--saida") + 1] if "--saida" in args else "site/audio"
    if cmd == "plano":
        plano(args[0], int(args[1]))
    elif cmd == "livros":
        gerar(escopo(args[0]), saida)
    elif cmd == "indice":
        indice(saida)
