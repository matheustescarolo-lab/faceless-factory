# Biblia de Estilo — facelessfactory

Guía operativa y creativa oficial del canal **facelessfactory** (Shorts / Reels verticales 9:16, 50–60 s, multi-tema en español latino). Contenido 100 % original: sin copiar personajes, logos, guiones, frases ni marcas de agua de terceros.

---

## 1. Identidad visual (3D editorial realista-estilizado, vivo y enfocado)
- **Estética principal:** **3D editorial semi-realista con toque low-poly limpio** (Blender Cycles: proporciones físicamente realistas y creíbles, materiales táctiles como metal cepillado, pintura mate, caucho y vidrio; **nunca** mezclas surrealistas ni objetos imposibles pegados entre sí).
- **Foco en un solo sujeto real:** mostrar únicamente el objeto o pieza exacta de la que habla la escena (p. ej., si habla del motor o del combustible, mostrar **solo el motor/sistema mecánico realista**, no un auto entero fusionado con un motor encima).
- **Color y fondo:**
  - **Protagonista primero:** colores vivos y contrastados concentrados en el sujeto principal para que se entienda en 1 segundo.
  - **Fondo calmo y limpio:** estudio iluminado suave o entorno real despejado — **nunca** vacío negro frío ni fondo arcoíris/pastel tipo "mundo de golosinas".
  - **Iluminación:** luz principal cálida de estudio + *rim lighting* nítido y sombras realistas suaves.
- **Regla estricta sobre texto en imágenes:** **PROHIBIDO** incluir texto del guion, frases habladas, subtítulos, leyendas o letras inventadas dentro de la imagen generada. El único texto de lectura son los títulos y subtítulos de Remotion (solo se toleran detalles diminutos naturales si son parte física real de un escenario, nunca frases ni palabras del guion).
- **Acentos semánticos (1–2 por video):**
  - **Esmeralda (`#10B981` / `#2EE59D`):** crecimiento, ganador, progreso, ciencia positiva.
  - **Carmesí / Coral (`#EF4444` / `#FF5A6E`):** alerta, crisis, caída, sesgo o error.
  - **Oro / Ámbar (`#F59E0B` / `#FDE047`):** valor, historia, patrimonio, hallazgo clave.
  - **Turquesa / Violeta (`#06B6D4` / `#8B5CF6`):** ciencia, tecnología, psicología, datos, curiosidades.
- **Composición y zonas seguras (9:16 — 1080×1920):**
  - Escena o diorama low-poly expresivo centrado en la franja media, con profundidad de campo suave y detalles narrativos divertidos.
  - Tercio superior despejado para titular (`top >= 210 px`).
  - Zona inferior despejada para subtítulos y UI de YouTube/Instagram (`bottom <= 1500 px`).
  - Columna derecha despejada (`right >= 150 px`).
  - **Prohibido:** texto, letras, números, logos o marcas de agua dentro de las imágenes generadas.
- **Coherencia de biblioteca y generación:** las 14 imágenes iniciales están etiquetadas `style: "pixar"` y las nuevas `style: "low_poly"` (prompt base oficial en `renderer/public/library/_refs/style.txt`, aplicado también automáticamente en `pipeline/2_5_generate_visuals.py` para Cloudflare Workers AI / Gemini / Pollinations). **Nunca mezclar estilos dentro de un mismo video** y nunca repetir una imagen de biblioteca usada en los últimos 30 videos (`data/used_media.json`).

---

## 2. Paletas y asignación temática
Se conservan las 12 paletas base y se incorporan 4 paletas editoriales principales en `config/palettes.json`:
| Paleta | Fondo (`bg`) | Superficie (`surface`) | Primario | Acento | Texto | Atenuado (`muted`) | Temas afines |
|---|---|---|---|---|---|---|---|
| `dark_tech_emerald` | `#0B0F19` | `#131B2E` | `#10B981` | `#3B82F6` | `#FFFFFF` | `#94A3B8` | Crecimiento, interés compuesto, dividendos, tecnología, negocios |
| `crisis_crimson_slate` | `#0D1117` | `#161B22` | `#EF4444` | `#F59E0B` | `#FFFFFF` | `#9CA3AF` | Crisis históricas, errores/sesgos, psicología, alertas, tasas |
| `gold_horizon_obsidian` | `#0F0E13` | `#1C1924` | `#F59E0B` | `#FDE047` | `#FFFFFF` | `#A1A1AA` | Oro, historia, comparativas de décadas, economía |
| `neon_midnight_cyan` | `#090D16` | `#111827` | `#06B6D4` | `#8B5CF6` | `#FFFFFF` | `#94A3B8` | Ciencia, tecnología, salud divulgativa, curiosidades |

La paleta se asigna de forma determinista por `topic_id` y categoría; **dos videos seguidos nunca comparten paleta**.

---

## 3. Edición, ritmo y movimiento
- **Duración total:** 50–60 s (rango técnico válido 45–60 s), **12–15 micro-escenas** de **3.5 a 4.5 s** cada una (128–162 palabras totales).
- **Cortes y transiciones:**
  - **Corte seco** en cada cambio de idea dentro del mismo bloque visual (p. ej., `ai_3d_scene → ai_3d_scene` o `full_chart → full_chart`).
  - **Transición suave** únicamente al cambiar de bloque (`ai_3d_scene ↔ full_chart` o salto de acto narrativo).
- **Movimiento de cámara (Ken Burns sutil):** escala **`1.0 → 1.07`** (o inverso `1.07 → 1.0`) alternando dirección entre escenas consecutivas (`zoom_in`, `pan_right`, `zoom_out`, `pan_left`, `pan_up`, `pan_down`).
- **Overlays HUD minimalistas:** etiquetas limpias (año, stat o texto breve) sincronizadas con la cifra que dice la voz; nunca tapar el objeto principal ni chocar con subtítulos.

---

## 4. Subtítulos
- **Tipografía:** Sans-serif bold/black (`Montserrat` local, equivalente editorial a Inter/Montserrat).
- **Agrupación:** bloques dinámicos de **2 a 4 palabras** en una línea limpia dentro de la zona segura (`CENTER_Y = 1390`, `left: 70`, `right: 150`).
- **Jerarquía de color:**
  - Palabras inactivas: `muted` (`#94A3B8` / `#9CA3AF` / `#A1A1AA`).
  - Palabra activa hablada: blanco puro (`#FFFFFF`).
  - Números, porcentajes, monedas y palabras clave: **píldora con fondo del color acento** de la paleta del video y texto de alto contraste.

---

## 5. Audio y diseño sonoro
- **Voz:** firme, clara y ágil (`es-ES-AlvaroNeural`, rate `+12%`, pitch `-4Hz`, cadena locutor `VOICE_FX`).
- **Pausa dramática:** **0.35–0.45 s** de respiro justo antes del dato sorpresa / giro (escenas 10–12 o escenas marcadas con `sfx: "impact"`).
- **Música atmosférica:** nivel objetivo **−20 a −24 dB** bajo la voz con *ducking* suave (rampas de 0.25 s) y mezcla final normalizada a **−14 LUFS**.
- **Efectos (SFX):**
  - `whoosh`: cambios de bloque / entrada de gráficas.
  - `pop`: aparición de cifras, barras y marcadores.
  - `impact`: golpe grave en el gancho o dato sorpresa.
  - `ding` / `riser`: revelación final y cierre.

---

## 6. Estructura narrativa (plantilla de 12–15 escenas)
1. **Escena 1 (0–3 s) — Gancho:** paradoja o afirmación contraintuitiva directa. **Sin saludos** ("hola", "sabías que", "imagina").
2. **Escenas 2–9 — Mecanismo y contraste:** explicación simple paso a paso, contrastes A vs B, evolución con hitos verificables.
3. **Escenas 10–12 — Giro / dato sorpresa:** el número o hallazgo que rompe la intuición inicial (precedido de pausa breve e impacto sonoro).
4. **Escenas 13–15 — Cierre:** lección seca en 1 frase + invitación concreta a guardar o comentar.

---

## 7. Temáticas y rigor factual
- **Enfoque editorial:** mitos desmontados con datos, sesgos cognitivos y errores clásicos, comparativas de largo plazo, ciencia/historia/tecnología/economía/salud/curiosidades explicadas simple con giro inesperado.
- **Tipo (a) Finanzas con dataset:** cifras **únicamente** vía marcadores `{d1.*}` calculados por Python desde `pipeline/data/market_annual.json` y `market_monthly.json`. Disclaimer educativo de inversión solo en temas financieros.
- **Tipo (b) Multi-tema sin dataset:** cada cifra y afirmación factual verificada en fuentes confiables y registrada en `"facts": [{"claim", "value", "source_url"}]`. Cero cifras inventadas. En **salud**, estrictamente divulgación general (nunca consejos médicos, diagnósticos ni dosis).
