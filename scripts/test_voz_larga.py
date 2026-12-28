"""Prueba barata de la voz de los largos: solo los primeros bloques de un guion ya publicado (1-2 llamadas). No publica."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
import long_video as L
m = json.load(open(f"work/long/{sys.argv[1]}.json")); n = int(sys.argv[2])
sc = [{"narration": x, "chapter_n": i // 14} for i, x in enumerate(m["scenes"][:n])]
L.JOB.mkdir(parents=True, exist_ok=True)
t = L.voice(sc); w = json.load(open(L.JOB / "words.json"))
assert all(a["start"] <= b["start"] + .01 for a, b in zip(w, w[1:])), "palabras desordenadas"
assert all(s["duration"] > .5 for s in sc)
json.dump(dict(total=t, scenes=sc, words=w), open(L.JOB / "prueba.json", "w"), ensure_ascii=False)
print("TOTAL", round(t, 1), "escenas", len(sc), "s/escena", round(t / len(sc), 2), "palabras/min", round(len(w) / t * 60))
