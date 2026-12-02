# Guiones formato v2 (desde 2-dic-2026)

Basado en la investigación de Shorts 3D (Zack D. Films y similares). Ejemplo de estilo: `work/scripts/rayo01.json` + `work/shots/rayo01.json` (ese piloto dura 30 s; los nuevos deben durar 60–85 s).

## Reglas
- `"format": "v2"`, `"script_type": "factual_verified"`, de 12 a 20 escenas y de 170 a 240 palabras: **60–85 s** (decisión de Matheus, 1-dic). Nunca pasar de 88 s, porque Facebook Reels por API acepta máximo 90 s.
- **Estructura para sostener más de un minuto:**
  1. Gancho con la pregunta.
  2. Respuesta corta.
  3. Dos o tres "giros": un dato nuevo que abre otra pregunta ("pero eso no es lo peor…").
  4. El dato más fuerte, al final.
  5. Cierre en bucle.
- **Tema = una pregunta concreta con algo en juego, en segunda persona.** Por ejemplo:
  - "Qué te pasa si te cae un rayo"
  - "Qué le pasa a tu cuerpo si no duermes 3 días"
  - "Cómo funciona un cajero por dentro"
  - "Qué pasaría si la Luna desapareciera"
  - Historias reales con giro.
- **Primera frase = la pregunta o la acción directa** ("Si te cae un rayo…"). Nada de contexto ni presentación.
- Cada frase revela algo nuevo; nada de relleno. Frases cortas (8–16 palabras).
- **Final en bucle:** la última frase queda abierta y empata con la primera ("Así que ya sabes lo que pasa" → "Si te cae un rayo…"). Sin "suscríbete".
- **Título:** la pregunta + 1 emoji, máximo 60 caracteres. Caption: 1 frase + 1 pregunta.
- **Cifras:** todas deben estar en `facts` con `source_url` oficial (gobierno, universidad, NASA, NOAA, OMS…). Prohibido inventar.
- `sfx` por escena: `impact` (golpe), `zap`, `whoosh`, `ding`, `boom`, `thunder`.
- Cada guion lleva su `work/shots/<id>.json`, con un personaje al que **le pasa algo** siempre que se pueda. Ver `docs/SHOTS.md` y las plantillas del catálogo.

## Prompt para agy
> Lee `docs/GUIONES_V2.md`, `docs/SHOTS.md`, `work/scripts/rayo01.json` y `work/shots/rayo01.json`.
>
> Escribe 30 guiones nuevos en formato v2 (`work/scripts/<id>.json`, ids `v2_001`… en adelante) con temas variados:
> - cuerpo humano (qué te pasa si…)
> - cómo funciona algo cotidiano
> - qué pasaría si…
> - fenómenos naturales
> - historias reales con giro
> - dinero explicado en segunda persona
>
> Cada cifra va en `facts` con fuente oficial verificable (abre la página). Por cada guion:
> - Escribe su `work/shots/<id>.json` usando solo plantillas y objetos de `pipeline/data/render_catalog.json`.
> - Agrégalo a `work/topics_queue.json` como `pending` (sin `priority`).
>
> Al terminar, corre `python scripts/validate_shots.py` hasta tener 0 errores y haz commit + push (`git pull --rebase` antes, nunca `--force`).
