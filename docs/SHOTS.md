# Shots 3D (work/shots/<id>.json)

Cada guion `work/scripts/<id>.json` puede tener un archivo de shots con el mismo id. Si existe, el motor 3D lo usa
escena por escena. Si no existe, la plantilla se elige automáticamente por `visual_tags`; funciona, pero queda menos
fino. Las escenas son **1 a 1** con las del guion, en el mismo orden. Puedes poner `null` para que una escena sea
automática.

```json
{"id": "nf05", "scenes": [
  {"template": "versus", "params": {"left": "glass", "right": "diamond"},
   "overlay": {"type": "pill", "text": "LA PARADOJA", "color": "gold"}},
  null,
  {"template": "object_showcase", "params": {"prop": "diamond", "glow": "true"},
   "overlay": {"type": "card", "label": "ADAM SMITH", "big": "1776", "small": "La riqueza de las naciones", "color": "gold", "at": 0.4}}
]}
```

- Plantillas, parámetros, objetos y regiones válidos: `pipeline/data/render_catalog.json`.
- Overlays: `pill {text,color}`, `card {label,big,small,color}`, `stamp {text}`, `label {text,x,y,color}`, o `[]`
  para ninguno. Se puede pasar una lista de varios. `at` = segundo en que aparece. Colores: gold, cyan, red, green, white.
- **Cifras:** todo número en un overlay o en `values` debe estar en `facts` o en la narración del guion. Si no, se descarta.
- En escenas `full_chart` del guion (stat, bar_chart, line_chart) no hace falta poner nada: la fábrica arma sola la
  gráfica 3D y la tarjeta con los datos verificados. Solo pon shot si quieres otra plantilla.
- Validar: `python scripts/validate_shots.py` (o con ids: `python scripts/validate_shots.py nf05 cr13`).
- Si falta un objeto: agrégalo en faceless-render (Actions → add-asset) o usa uno parecido del catálogo.

Ejemplos completos: `work/shots/cr13.json` y `work/shots/nf05.json`.

## Prompt para agy (escribir shots de todos los guiones)

> En el repo faceless-factory lee `docs/SHOTS.md` y `pipeline/data/render_catalog.json` (plantillas, params, objetos,
> regiones). Para CADA archivo de `work/scripts/*.json` que todavía no tenga `work/shots/<id>.json`, y cuyo id esté
> en `work/topics_queue.json` con status `pending`, escribe `work/shots/<id>.json` con exactamente el mismo número de
> escenas que el guion y en el mismo orden. Por escena elige la plantilla que mejor ilustre la narración (variedad: no
> repitas la misma plantilla en dos escenas seguidas salvo que sea a propósito). Usa solo objetos y regiones del
> catálogo. Overlay corto (máximo 5 palabras) que refuerce la idea. Usa `card` solo para la cifra clave, que debe
> salir textual de `facts` o de la narración: prohibido inventar números. En escenas `full_chart` pon `null` (la
> fábrica arma la gráfica con datos verificados). Sigue el estilo de `work/shots/cr13.json` y `work/shots/nf05.json`.
> Al terminar corre `python scripts/validate_shots.py` y corrige hasta que salga 0 errores. Luego haz commit y push
> (`git pull --rebase` antes; nunca `--force`). No toques `chartLayout.ts`, `LineChart.tsx`, `types.ts` ni
> `pipeline/data/market_*.json`.
