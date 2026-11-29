# HANDOFF para el próximo chat de Claude — faceless-factory (29 nov 2026)

## Quién y cómo
- **Matheus** (Zapopan, MX; zona America/Mexico_City). No programa: Claude implementa todo. Responder en español, conciso y con bloques copy-paste.
- **Reparto de roles:** el **mantenimiento diario lo hace Gemini en Antigravity CLI** (`agy`, plan Google AI Pro, laptop Windows en `C:\proyectos\faceless-factory`). **Claude solo para conectar canales, diagnosticar fallos y revisar.** Cuidar los créditos de Claude: no hacer trabajo que pueda hacer `agy`; en ese caso, darle a Matheus el prompt para `agy`.
- Abrir agy: `cd C:\proyectos\faceless-factory; git pull; agy` (o `agy -c --dangerously-skip-permissions` para retomar sin confirmaciones).
- **Reglas fijas:**
  - Nunca hardcodear ni pedir secretos en el chat; Matheus los pega él mismo en GitHub Secrets o en `.env`.
  - **No publicar nada sin preguntarle antes.** Ya hubo un video duplicado por publicar sin preguntar.
  - Nada de datos inventados: las cifras salen de los datasets o de `facts` con fuente.
  - Nunca `git push --force`.
  - No tocar `chartLayout.ts`, `LineChart.tsx`, `types.ts` ni `pipeline/data/market_*.json`.

## Repo y nube
- GitHub privado: **matheustescarolo-lab/faceless-factory**, rama `main`. Clon de trabajo de Claude en `/home/claude/ff`.
- El acceso de Claude es por `gh` REST; GraphQL está bloqueado, así que `gh repo clone` no sirve: usar `git clone https://github.com/...`.
- No se pueden descargar artifacts (blob storage bloqueado) ni leer las variables de Actions desde aquí.
- **Workflow `daily_video.yml` (daily-video):**
  - Sin `schedule`. Lo dispara **cron-job.org** a las **10:07 y 18:07 CDMX** con un POST a `/actions/workflows/daily_video.yml/dispatches` y body `{"ref":"main"}`. El token fine-grained (Actions R/W) lo tiene Matheus en cron-job.org.
  - Corre `python pipeline/run_batch.py --limit 1 --auto-refill 10 --refill-below 6` y luego hace push de `data/history.json` y `work/topics_queue.json`.
  - Input `dry_run=1` para no publicar. Variable de repo `DRY_RUN=0`.
- **Workflow `ig_repost.yml`:** inputs `run_id` (corrida de daily-video con el artifact mp4) y `caption`. Sube a Instagram un video ya producido.
- **Workflow `diag_publish.yml`:** diagnóstico del token de Google.
- **Secrets:** `GEMINI_API_KEY`, `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`, `IG_USER_ID`, `IG_ACCESS_TOKEN`. Opcionales: `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID`. Si existen los de ElevenLabs, se usa ElevenLabs en lugar de Edge.
- **Minutos de Actions:** cada corrida dura ~5–16 min, ~900 min/mes, dentro de los 2,000 gratis.
- **Gemini API gratis:** cuota chica. Ya no se depende de ella porque hay guiones pre-escritos; `VISION_QA=0`.
  - Hay billing en Google Cloud (prepago mínimo MX$600, no reembolsable).
  - **Matheus decidió NO pagar.**
  - Los créditos de AI Pro no aparecieron (MX$0).

## Pipeline (Python + Remotion)
- **`2_ideate_script.py`:** si existe `work/scripts/<id>.json` lo usa; si no, llama a la API (solo temas de finanzas).
  - **Tipos de guion:**
    - `finance_dataset`: placeholders `{d1.metric}` con datos de Shiller/Damodaran, gráficas `full_chart`.
    - `factual_verified`: campo `facts` con `claim`, `value` y `source_url`; todo número dicho debe estar en `facts`.
  - **`validate()` exige:** 128–162 palabras, 12–15 escenas y estructura de 4 bloques.
- **120 guiones** en `work/scripts/` (60 de finanzas `f*`/`v*`/`cr*` + 60 no financieros `nf01–nf60`), intercalados en la cola.
- **Cola:** `work/topics_queue.json`, con más de 200 temas pending.
- **`2_5_generate_visuals.py`:**
  - Biblioteca en `renderer/public/library/` (`index.json`, webp) con catálogo de 200 en `config/library_catalog.json`.
  - Estilo **low poly 3D** según `renderer/public/library/_refs/style.txt`. Hay 14 imágenes Pixar etiquetadas `style:"pixar"`; nunca se mezclan estilos en un mismo video.
  - No repite una imagen en 30 videos (`data/used_media.json`).
  - **Las imágenes las genera Gemini en agy con su `image-generator`** (gratis, ~14 cada 5 h), por tandas con `/schedule`. Al 27/11 iban 14/200.
- **Paletas:** 16 (`config/palettes.json` + `pipeline/palettes.py`), asignadas por categoría sin repetir la del video anterior.
- **`docs/STYLE_GUIDE.md`:** biblia de estilo multi-tema (fondos oscuros, acentos semánticos, subtítulos en píldora, Ken Burns de 1.0 a 1.07, escenas de 3.5–4.5 s, duración total de 50–60 s).
- **`3_tts_subs.py`:**
  - Edge TTS `es-ES-AlvaroNeural`, pitch -4 Hz.
  - Mapa `PRONUNCIATION` para palabras en inglés (solo afecta al audio).
  - Cadena `voice_fx` y alineación con faster-whisper (`clamp_to_scenes`).
- **`4_qa_publish.py`:** loudnorm a -14 LUFS. Publica con `publish_direct` (YouTube + Instagram) y solo falla si fallan todas las plataformas.
- **`publishers.py`:**
  - YouTube: subida resumable con `containsSyntheticMedia`.
  - Instagram: Reels con subida resumable.
    - `_ig_check` muestra el error de Meta.
    - Si el contenedor ya tiene el video, espera a que termine de procesarse.
    - Espera hasta 20 min el procesamiento y reintenta `media_publish` cuando Meta devuelve el error 9007.
- **Disclaimer:** hoy `DISCLAIMER` dice "no es recomendación de inversión" para todo. Pendiente revisar que solo salga en temas de finanzas (Gemini dijo que lo hizo condicional; verificar).

## Canales
- **YouTube:** OK desde el 27/11. App de OAuth "In production".
- **Instagram @facelessfactorytv:** ligado a la Página de Facebook **Facelessfactory** (FB de Matheus "Mat Piloto") y a la app de Meta **FacelessFactoryTV**. Token de Página sin caducidad.
  - 28/11 18:07 (cerebro 10 %): publicó ✅.
  - 28/11 10:07 y 29/11 10:07: fallaron. Los arreglos están en los commits `89a5896`, `8d91310` y `142e1f2`.
  - El repost del video del avión (corrida daily-video `46282181908`, caption del guion `cr05`) quedó relanzado con `ig_repost` el 29/11 ~12:35. **Verificar si publicó.**
- **TikTok:** no conectado.

## Videos publicados (data/history.json)
- 27/11:
  - Inversionista que compró antes de cada crash (`5sZHJiQLg-4`)
  - Oro vs S&P desde 1985 (`6hX3WCo3rek`)
- 28/11:
  - Ahorrador en el banco desde 2000 (`Oaf0SxFUUy0`)
  - F1 boca abajo (`wF9qjmFHTGY`)
- 29/11:
  - Mito del 10 % del cerebro (`FO0JURv8F6A` + IG)
  - Ventanas de avión 1954 (`pr6GZdR_umA`)

## EN CURSO / PENDIENTE
1. **Voz estilo referencia (rama `voz-pausas`, commit `5572cc4`, SIN merge a main).**
   - Matheus quiere la entonación y las pausas del canal de un amigo (usa ElevenLabs).
   - Medición: la referencia tiene ~28 pausas/min de ~265 ms y ritmo pausado y parejo. El nuestro tenía ~33 pausas/min de ~140 ms, iba ~10 % más rápido y con más subidas de tono.
   - Cambios de la rama:
     - Rate +4 % (antes +12 %), también en el workflow.
     - `scene_rate` parejo: -2 en escenas con cifras y en el cierre, sin acelerar el gancho.
     - Pausas: `GAP` 0.28 y `TWIST_PAUSE` 0.45.
     - Aceleración máxima x1.10 (antes x1.3) y mínimo de pausa de 0.22 s.
   - **Falta:** que Gemini en agy lo pruebe localmente con el guion `cr05` (avión) y con el guion más largo. Debe asegurar menos de 60 s y mandar el mp4 a Matheus para comparar. Si lo aprueba, merge a main sin `--force`.
   - Si existe la variable de repo `EDGE_TTS_RATE`, Matheus debe cambiarla a `+4%`. Claude no puede leer las variables.
   - No se puede clonar la voz de la referencia: es de un actor de la biblioteca de ElevenLabs. Opción legítima: misma voz con su Voice ID en ElevenLabs (plan Creator ~22 USD/mes para 2 videos/día).
2. **Biblioteca de imágenes low poly:** que agy la complete hasta 200. Requiere la laptop prendida.
3. **Verificar que el disclaimer de inversión no salga en temas no financieros.**
4. Opcional: TikTok, notificación por correo de publicaciones exitosas.

## Prompt sugerido para agy (voz)
```
git fetch; git checkout voz-pausas. Prueba run_local_test.py (sin FORCE_SCRIPT) con el guion
work/scripts/cr05.json y con el guion más largo de work/scripts. Confirma que ambos queden en
50-60 s sin acelerar más de x1.10. Copia el mp4 de cr05 a mi Escritorio como voz_nueva_avion.mp4.
Si pasa, merge a main y push sin --force. No toques nada más.
```
