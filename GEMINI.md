# GEMINI.md: operación de faceless-factory

> Primero lee `HANDOFF_GEMINI.md` (contexto completo y tareas).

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
| Programar en la laptop (solo si se apaga la nube) | `powershell -ExecutionPolicy Bypass -File scripts\schedule_windows.ps1` | tarea `FacelessFactoryBatch` |

## Rutina semanal (lo que te toca hacer)
1. `run_batch.py --status`: si hay menos de 5 `pending`, corre `--refill 8`.
2. Si hay temas en `error`, lee su log en `output\logs\` y reporta la causa. Solo si es cuota de Gemini (429), corre `--retry-errors` al día siguiente.
3. Revisa los videos nuevos de `output\` con el checklist de abajo.
4. Si cambiaste algo: `git add -A && git commit -m "..." && git push` (nunca agregues `.env`).

## Cambios permitidos al template (y cómo validarlos)
- Textos del prompt en `pipeline/2_ideate_script.py` (`prompt_all`, `BANNED`), colores y tamaños en `renderer/src/theme.ts`,
  música en `renderer/public/assets/music/`, temas en `work/topics_queue.json`, horarios con `scripts\schedule_windows.ps1 -Times ...`.
- Después de CUALQUIER cambio: `.venv\Scripts\python run_local_test.py` debe terminar en `RESULTADO: OK ✅` y
  `work\qa\contact_sheet.jpg` debe verse limpio. Si no, revierte con `git checkout -- <archivo>`.
- Producción automática: GitHub Actions (`.github/workflows/daily_video.yml`, 10:07 y 18:07 CDMX). Revisa la pestaña Actions del repo. El bot hace commits de la cola y el historial: corre `git pull` antes de editar.
- Publicación: sigue en `DRY_RUN=1` hasta que el dueño agregue `UPLOAD_POST_API_KEY` y `UPLOAD_POST_USER` al `.env` y cambie a `DRY_RUN=0`.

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

## Estado actual (26-nov-2026)
| Área | Archivo(s) | Estado |
|---|---|---|
| Voz | `pipeline/voz.py` (la usan `3_tts_subs.py` y `long_video.py`) | OFICIAL desde el 28/12/2026: Gemini TTS **Fenrir**, una toma completa por guion, verificada con Whisper. No cambiarla ni partir frases sin OK de Matheus. Sin cuota: falla, no cambia de voz. |
| Guion | `pipeline/2_ideate_script.py` | 1 llamada a Gemini; cifras vía marcadores `{d1.*}` sobre `pipeline/data/market_annual.json`; valida 12-15 escenas, 135-155 palabras, frases prohibidas. |
| Imágenes | `pipeline/2_5_generate_visuals.py` | `IMAGE_PROVIDER=none` (fondos 3D locales gratis); `gemini` solo con facturación. |
| Render | `renderer/src/*` | Gráfica sin choques (≤5 etiquetas X, ≥135 px; callouts por carriles), Ken Burns, subtítulos en zona segura, música con ducking, −14 LUFS. NO tocar `lib/chartLayout.ts` ni `scenes/LineChart.tsx`. |
| Lote | `pipeline/run_batch.py`, `work/topics_queue.json` | Funciona; GitHub Actions 10:07 y 18:07 CDMX. |
| Publicación | `pipeline/publishers.py`, `pipeline/4_qa_publish.py` | Directa gratis a YouTube + Instagram; Upload-Post si hay clave. `DRY_RUN=1` (no publica aún). |

### Pendientes reales (en orden)
1. Confirmar que la corrida programada de las 18:07 aparece en Actions (`gh run list`). Si no aparece, avisar al dueño.
2. YouTube: el dueño pone `YT_CLIENT_ID`/`YT_CLIENT_SECRET` en `.env` → correr `.venv\Scripts\python scripts\youtube_auth.py` → el dueño copia `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN` a GitHub Secrets.
3. Instagram: el dueño pone `META_APP_ID`, `META_APP_SECRET`, `META_SHORT_TOKEN` en `.env` → correr `.venv\Scripts\python scripts\instagram_token.py` → el dueño copia `IG_USER_ID`, `IG_ACCESS_TOKEN` a GitHub Secrets.
4. Probar publicación con `YT_PRIVACY=private` en una corrida manual; si sale bien, crear la variable de repo `DRY_RUN=0`.
5. Opcional: correo de "video publicado" (Gmail + contraseña de aplicación) y aviso educativo en pantalla final.
6. Opcional: subtítulos palabra por palabra estilo @unminutodeporques.
