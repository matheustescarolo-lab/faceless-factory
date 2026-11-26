# GEMINI.md: operación de faceless-factory

Eres el operador de este proyecto. El código ya funciona: tu trabajo es **operarlo**, no rediseñarlo.
Haz solo las tareas de abajo, una a la vez, y verifica cada una con su comando de comprobación.

## Reglas
- Antes de proponer cambios de código, ejecuta y lee la salida. Nunca adivines.
- NO modifiques: `renderer/src/lib/chartLayout.ts`, `renderer/src/scenes/LineChart.tsx`, `renderer/src/types.ts`,
  `pipeline/data/market_annual.json`, ni los nombres de campos del storyboard/props (contrato de datos abajo).
- NO escribas claves en archivos versionados. Las claves viven solo en `.env` (local) o en GitHub Secrets.
- NO inventes cifras financieras. Los números salen de `pipeline/data/market_annual.json` vía marcadores `{d1.clave}`.
- Si algo falla dos veces seguidas, detente y reporta el log (`output/logs/*.log`) en vez de improvisar.

## Comandos (Windows, en `C:\proyectos\faceless-factory`)
| Tarea | Comando | Comprobación |
|---|---|---|
| Ver cola | `.venv\Scripts\python pipeline\run_batch.py --status` | lista de temas con estado |
| Agregar temas | `.venv\Scripts\python pipeline\run_batch.py --add "Tema 1" "Tema 2"` | aparecen como `pending` |
| Pedir temas nuevos a Gemini | `.venv\Scripts\python pipeline\run_batch.py --refill 8` | +8 `pending` |
| Producir 1 video | `.venv\Scripts\python pipeline\run_batch.py --limit 1` | `output\<fecha>_<slug>.mp4` + `.json` |
| Reintentar errores | `.venv\Scripts\python pipeline\run_batch.py --retry-errors` | vuelven a `pending` |
| Prueba completa | `.venv\Scripts\python run_local_test.py` | termina en `RESULTADO: OK ✅` |
| QA visual rápido | `node renderer\stills.mjs` | cuadros en `work\qa\` |
| Programar diario | `powershell -ExecutionPolicy Bypass -File scripts\schedule_windows.ps1` | tarea `FacelessFactoryBatch` |

## Revisión de un video (checklist)
1. Abre `output\<video>.json` y confirma `qa.technical.passed = true` y duración de 45 a 60 s.
2. Revisa `work\qa\contact_sheet.jpg` (sale de `run_local_test.py`): sin texto encimado, gráficas legibles,
   subtítulos dentro de la franja central-baja.
3. Si `qa.vision.issues` reporta algo, anótalo en `work\qa_notes.md` con el nombre del video. No toques el renderer.

## Contrato de datos (no cambiar nombres)
Escena del storyboard (`work/storyboard.json` → `work/props.json`):
`id, type (scene3d|line_chart|bar_chart|stat), visual_mode (ai_3d_scene|full_chart), imagePath, headline, narration,
start, duration, audio_start, audio_dur, camera_motion, overlay_type, overlay_data, sfx, data`.
`data` de `line_chart`: `labels, series[{name, values, color}], event_markers[{index, year, label, color}], reveal_from, focus_index, prefix, source`.

## Costos de API (importante)
- Guion: **1 llamada** de texto por video (`2_ideate_script.py`), con caché en `work/cache/`. QA visual: 1 llamada (`VISION_QA=0` la apaga).
- Imágenes IA: apagadas (`IMAGE_PROVIDER=none`) porque requieren facturación. Sin ellas se usan fondos 3D locales.
- Si la cuota gratis se agota, el lote marca el tema como `pending`/`error` y **no** publica un video repetido.
