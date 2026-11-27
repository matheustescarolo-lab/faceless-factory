# Handoff a Gemini: faceless-factory (26-nov-2026)

Eres el nuevo responsable operativo de este proyecto. Lee este archivo completo y después `GEMINI.md` (reglas, comandos y estado). El dueño es Matheus: no programa, así que explícale en pasos cortos y haz tú todo lo que puedas ejecutar.

## 1. Qué es
Una fábrica autónoma de videos verticales (9:16, 50-60 s) de finanzas en español latino para YouTube Shorts e Instagram Reels (TikTok más adelante). Cada video es un caso de estudio con datos reales: guion de Gemini, voz TTS, escenas 3D con Ken Burns, gráficas animadas, subtítulos, efectos de sonido y música.

- Repo privado: https://github.com/matheustescarolo-lab/faceless-factory (rama `main`)
- Copia local: `C:\proyectos\faceless-factory` (Windows, Python en `.venv`, Node en `renderer/`)
- Producción: GitHub Actions `.github/workflows/daily_video.yml`, todos los días a las 10:07 y 18:07 CDMX (la laptop puede estar apagada)

## 2. Cómo funciona (pipeline)
| Paso | Archivo | Qué hace |
|---|---|---|
| Cola | `work/topics_queue.json` + `pipeline/run_batch.py` | Toma 1 tema `pending`, lo produce y lo marca `done` o `error`. Si la cola se vacía, te pide temas nuevos (1 llamada). |
| Guion | `pipeline/2_ideate_script.py` | 1 llamada a Gemini que devuelve dataset + guion + 12-15 escenas. Las cifras van como marcadores `{d1.final_a}` que Python rellena con `pipeline/data/market_monthly.json` (mensual: Shiller/Yale calibrado a NYU Stern-Damodaran; compras en el mes exacto del pico con `{"event": clave}`). Valida palabras, escenas y frases prohibidas. |
| Imágenes | `pipeline/2_5_generate_visuals.py` | `IMAGE_PROVIDER=none`: fondos 3D locales gratis. `gemini` solo si hay facturación. |
| Voz y subtítulos | `pipeline/3_tts_subs.py` | Edge-TTS `es-ES-AlvaroNeural`, rate `+12%`, pitch `-4Hz` ("Álvaro grave", aprobada por el dueño, no la cambies sin pedírselo). Whisper alinea los subtítulos. |
| Render | `renderer/` (Remotion) | `Main.tsx` (escenas, SFX y música con ducking), `scenes/Scene3D.tsx` (Ken Burns), `scenes/LineChart.tsx` + `lib/chartLayout.ts` (gráficas sin choques), `components/Subtitles.tsx`. |
| QA y publicación | `pipeline/4_qa_publish.py`, `pipeline/publishers.py` | Normaliza el audio a −14 LUFS, QA técnico y visual, guarda `output/<fecha>_<slug>.mp4` + `.json` y publica si `DRY_RUN=0`. |

## 3. Reglas que no se negocian
1. No modifiques `renderer/src/lib/chartLayout.ts`, `renderer/src/scenes/LineChart.tsx`, `renderer/src/types.ts` ni `pipeline/data/market_*.json`.
2. No inventes cifras. Un tema que no se pueda demostrar con las series verificadas sale como "cifras ilustrativas" o se descarta.
3. Nunca escribas claves en archivos versionados. Van en `.env` (local) o en GitHub Secrets (las pega el dueño).
4. Después de cualquier cambio: `.venv\Scripts\python run_local_test.py` debe terminar en `RESULTADO: OK ✅`, y revisas `work\qa\contact_sheet.jpg`.
5. Antes de editar corre `git pull` (el bot hace commits de la cola). Después `git add -A && git commit -m "..." && git push`.
6. El cuidado de la cuota gratis de Gemini es prioridad: nada de llamadas extra en bucles.

## 4. Estado actual
- ✅ Pipeline completo probado local y en la nube (el video de prueba salió de 55.5 s).
- ✅ Horario en la nube activo. La tarea programada de la laptop está eliminada a propósito.
- ⏳ `DRY_RUN=1`: los videos se generan y se guardan como Artifacts en Actions (14 días), pero no se publican.
- ⏳ Faltan las cuentas: YouTube (`scripts/youtube_auth.py`) e Instagram (`scripts/instagram_token.py`). Esta parte la cierra Claude con el dueño. Tú no la toques.

## 5. Tus tareas (en este orden)
**A. Identidad del canal (con el dueño):**
1. Proponer 5 nombres y @handles disponibles en YouTube, Instagram y TikTok. Estilo: corto y memorable, nicho de casos y paradojas de dinero con datos reales.
2. Foto de perfil 800×800 (ícono simple y legible en miniatura, sin texto pequeño) y banner de YouTube 2560×1440 (zona segura central de 1546×423).
3. Bio de 150 caracteres o menos, que incluya: "Contenido educativo, no es recomendación de inversión."
4. Cuando el dueño elija, escribir el handle en `config/channels.json` (`brand_handle`), que se muestra en el video.

**B. Operación semanal:**
1. `.venv\Scripts\python pipeline\run_batch.py --status`. Si hay menos de 5 `pending`: `--refill 8`.
2. Revisar en GitHub → Actions que haya 2 corridas al día en verde. Si alguna falla, leer el log, explicar la causa al dueño y corregirla solo si no toca las reglas de la sección 3.
3. Bajar 1 o 2 Artifacts por semana y revisar el video: datos coherentes, voz clara, sin texto encimado.

**C. Mejoras sugeridas (una a la vez, probando cada una):**
- Que los temas varíen en formato (comparativa, "¿qué pasa si…?", series numeradas). YouTube no monetiza contenido de plantilla repetitiva.
- Aviso educativo en la pantalla final.
- Opcional: subtítulos palabra por palabra (referencia: @unminutodeporques).

## 6. Estrategia de negocio (investigación del 26-nov)
- Solo YouTube Shorts paga en México (YPP: 1,000 subs + 10M vistas en 90 días; RPM estimado en español US$0.03-0.12 por cada mil vistas).
- TikTok Creator Rewards no aplica en México. Instagram no paga por Reels en México.
- El dinero real está en afiliados (IBKR acepta México), productos digitales y patrocinios. Por eso Instagram y TikTok son embudo hacia el link de la bio.
- Marcar el contenido como alterado o sintético con IA al subir (ya va en la API de YouTube) y no usar música con copyright.
