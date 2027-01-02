<div align="center">

# Ableton Live Skills

**Crea un track con tu agente de IA dentro de tu propio set de Ableton Live: desde el primer sonido hasta el arreglo, la
mezcla y el máster.**

[English](README.md) · [Primeros pasos (en inglés)](docs/getting-started.md) · [Cambios](CHANGELOG.md) · [Licencia MIT](LICENSE)

</div>

---

Este skill convierte a tu agente de IA en un compañero de estudio que trabaja en el set que tienes abierto. Lee tus pistas,
propone ideas con valores concretos, aplica las que apruebas, comprueba cada cambio y te dice qué escuchar.

Las decisiones musicales son tuyas. El agente se encarga de medir, preparar y revisar.

- **Habla en tus unidades.** Pides un compresor a 4:1 con 30 ms de ataque y obtienes 4:1 y 30 ms, no "0.42".
- **Comprueba su trabajo.** Vuelve a leer en Live cada valor que escribe.
- **Puedes volver atrás.** Simulaciones, deshacer y respaldos que muestran qué cambió en el set.

Funciona con Claude Code, Codex, Cursor, GitHub Copilot, Gemini CLI, OpenCode y cualquier otro agente que pueda
**ejecutar comandos en el computador donde está abierto Live**. Es un skill en el formato abierto
[Agent Skills](https://agentskills.io), con scripts sencillos de Python. Está escrito en inglés, pero el agente te responde
en tu idioma.

## Del primer sonido al máster

| Etapa | Qué hace el agente contigo | Pídele algo como |
|---|---|---|
| **1. Sonidos e ideas** | Crea pistas, carga instrumentos y efectos, escribe clips MIDI y da forma al sonido | "Crea un dub stab a contratiempo en Fa menor con Drift, y Echo al 45 % de feedback" |
| **2. Mejorar un elemento** | Analiza una pista, propone cambios con sus motivos y prepara una copia para compararla con el original | "Analiza el pad y dime qué mejorarías" |
| **3. Arreglo** | Planea las secciones con compases y minutos, las construye con tus clips y añade marcadores | "Propón una estructura de 7 minutos con estos clips" |
| **4. Movimiento** | Lee la automatización del set guardado, sugiere curvas y te guía para dibujarlas y comprobarlas | "El break se siente estático. ¿Qué automatización ayudaría?" |
| **5. Mezcla** | Revisa niveles, buses, compresión, envíos y espacio, una decisión a la vez | "Revisa el bus de batería y deja entre 1 y 2 dB de compresión" |
| **6. Premáster** | Deja el nivel que pide un ingeniero, te da los ajustes de exportación y busca problemas en el archivo | "El ingeniero pide picos a -6 dB. Prepara el set" |
| **7. Máster** | Te ayuda a montar y ajustar una cadena de mastering, comparar a igual volumen y medir el archivo exportado | "Prepara un máster cerca de -14 LUFS y compáralo con la mezcla" |
| **8. Lanzamiento** | Comprueba que cada archivo final sea la versión que aprobaste y compara todos los temas de un EP o álbum | "Estos son los cinco másteres. ¿Quedan parejos?" |

¿Solo queda un archivo estéreo y ya no tienes el proyecto? También te ayuda a remasterizarlo o a hacer una versión más larga.

Empieza en la etapa que quieras. También sirve para tareas rápidas: "baja el envío B del kick a -12 dB", "¿qué valores
acepta este plugin?", "¿qué cambió desde el respaldo?" o "deshaz el último cambio".

## Cómo trabaja contigo

1. **Mira.** Lee el set abierto antes de opinar.
2. **Propone.** Explica qué funciona ya, qué cambiaría, con qué valores y por qué. Todavía no ha cambiado nada.
3. **Prueba en una copia.** Si está en juego un elemento que te gusta, duplica la pista y deja intacto el original.
4. **Compara.** Escuchas las dos a un nivel parecido y decides. Que una suene más fuerte no la hace mejor.
5. **Comprueba.** Vuelve a leer los valores, compara el set con el respaldo y te dice qué no pudo verificar.
6. **Cierra.** Recibes un resumen corto, dos o tres cosas para escuchar y la perilla que corrige cada una.

Si le pides algo pequeño y preciso, se salta la propuesta y lo hace.

## Qué incluye

| Área | Detalles |
|---|---|
| Dispositivos | Los de Live, los de Max for Live y plugins, también dentro de racks, en dB, Hz, ms, ratios y porcentajes |
| Dispositivos conocidos | Escalas medidas de 55 dispositivos de Live y 43 plugins. El agente puede aprender otros |
| Mezclador | Volumen, paneo, envíos, mute y solo, en pistas, retornos y máster |
| Creación | Pistas, instrumentos, efectos, clips MIDI con notas, Arrangement y marcadores |
| Medición | Archivos WAV exportados: sonoridad, pico real, tono, mono y secciones, también frente a otro archivo o como álbum, y qué les hace el máster a los golpes. Medidores de las pistas en Live |
| Clips de audio | Encuentra los que empiezan tarde, terminan antes de tiempo o tienen Warp, y los huecos del Arrangement |
| Seguridad | `--dry-run`, relectura, `undo`, `backup`, `restore` y `diff` para parámetros, mezclador, pistas y dispositivos |
| Guías para el agente | Método de trabajo, MIDI y arreglo, automatización, mezcla, mastering, remasterización de un archivo estéreo y solución de problemas |

## Lo que queda en tus manos

- **Escuchar.** El agente no oye. Trabaja con números y con lo que tú le cuentas.
- **Algunos pasos en Live.** Dibujar automatización, cambiar el Warp, agrupar dispositivos, guardar racks, exportar y
  arrastrar dispositivos a los retornos o al máster. El agente te dice exactamente qué hacer y después puede ajustarlos.
- **Los plugins grandes.** Live oculta sus controles hasta que pulsas **Configure** en el dispositivo y haces clic en los que
  quieras. Si un plugin no muestra unidades, algo más común en AU, usa su versión VST3.
- **Guardar.** Nada de esto guarda tu proyecto. Guárdalo antes de empezar y cada vez que te guste un cambio.

## Requisitos

- Ableton Live 11 o 12 con el Remote Script de [AbletonMCP](https://github.com/ahujasid/ableton-mcp), de Siddharth
  Ahuja (MIT). Se recomienda la versión 1.9 o posterior.
- Python 3.9 o posterior. No hace falta instalar paquetes.
- Opcional: [ffmpeg](https://ffmpeg.org), para medir la sonoridad, el pico real y el tono de los archivos exportados.
- Un agente de IA con acceso a una terminal. Los chats web y los entornos remotos no llegan a Live.

¿Es tu primera vez? [Primeros pasos](docs/getting-started.md) (en inglés) va punto por punto, incluido AbletonMCP.

## Instalación

**Claude Code**, como plugin:

```text
/plugin marketplace add fugazi/ableton-live-skills
/plugin install ableton-live@fugazi-music-production
```

**Cualquier agente**, con la [herramienta skills](https://github.com/vercel-labs/skills) (necesita Node.js):

```bash
npx skills add fugazi/ableton-live-skills --skill ableton-live --global
```

**A mano**: copia `skills/ableton-live/` en la carpeta de skills de tu agente.

Guías por herramienta, en inglés: [Claude Code](docs/claude-code-setup.md),
[Cursor](docs/cursor-setup.md), [GitHub Copilot](docs/copilot-setup.md) y
[Codex, Gemini CLI, OpenCode y otros](docs/other-agents-setup.md).

## Tu primera sesión

Abre un set y pídele, en tu idioma:

1. "¿Qué pistas y dispositivos hay en mi set?"
2. "Analiza el bajo y dime qué mejorarías, sin cambiar nada."
3. "Hazlo en una copia para compararlo."
4. "Prefiero el original. ¿Qué más probarías?"

## Usar el script directamente

El agente usa dos scripts: `live.py` para el set abierto y `wav.py` para los archivos exportados. Tú también puedes usarlos:

```bash
python3 skills/ableton-live/scripts/live.py status
python3 skills/ableton-live/scripts/live.py map
python3 skills/ableton-live/scripts/live.py params "Drum Bus" compressor --ranges
python3 skills/ableton-live/scripts/live.py set "Drum Bus" compressor "Ratio=4:1" --dry-run
python3 skills/ableton-live/scripts/live.py backup antes.json
python3 skills/ableton-live/scripts/live.py diff antes.json
python3 skills/ableton-live/scripts/live.py learn "Drum Bus" compressor
python3 skills/ableton-live/scripts/wav.py master.wav --bpm 120 --against premaster.wav --chain
python3 skills/ableton-live/scripts/wav.py final.wav --same aprobado.wav
python3 skills/ableton-live/scripts/wav.py masters/*.wav --album
```

`params --ranges` muestra qué valores acepta cada control. `learn` mide un dispositivo que aún no tiene escala: mueve
los controles durante un minuto o más y luego los devuelve a su sitio, así que no lo uses mientras grabas o tocas en
vivo. Para ver todos los comandos, usa `live.py --help` y `wav.py --help`.

Es una versión 0.x: los comandos aún pueden cambiar.

## Privacidad

Los scripts solo hablan con `127.0.0.1` y no envían nada a internet. Tu agente sí envía lo que lee (nombres de
pistas, clips y dispositivos, y valores) a su proveedor de IA, como todo lo demás de una conversación. AbletonMCP es
un proyecto aparte: su servidor MCP, que este skill no necesita ni inicia, tiene su propia configuración de telemetría.

## Contribuir

Lo más útil son escalas medidas de más plugins e ideas de tu propia forma de producir. Mira
[CONTRIBUTING.md](CONTRIBUTING.md).

## Licencia y marcas

[MIT](LICENSE). Proyecto no oficial, sin relación ni respaldo de ninguna de las marcas mencionadas. Todas las
marcas pertenecen a sus respectivos dueños y se usan solo para identificar productos compatibles. No se incluye código,
presets ni samples de terceros.
