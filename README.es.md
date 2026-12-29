<div align="center">

# Ableton Live Skills

**Tu agente de IA trabajando dentro de tu set de Ableton Live, en unidades reales y con cada cambio comprobado y reversible.**

[English](README.md) · [Primeros pasos (en inglés)](docs/getting-started.md) · [Cambios](CHANGELOG.md) · [Licencia MIT](LICENSE)

</div>

---

Pide "un compresor a 4:1 con 30 ms de ataque" y el agente pone 4:1 y 30 ms, los vuelve a leer y te dice qué escuchar.
No supone que 30 ms es "0.42".

El repositorio es **independiente de la herramienta**: un skill en el formato abierto
[Agent Skills](https://agentskills.io) y scripts sencillos de Python. Funciona con Claude Code, Codex, Cursor, GitHub
Copilot, Gemini CLI, OpenCode y cualquier otro agente que pueda **ejecutar comandos en el mismo computador
donde está abierto Live**. El skill está escrito en inglés, pero el agente responde en tu idioma.

## Qué hace

| Área | Ejemplos |
|---|---|
| Parámetros en unidades reales | `"Ratio=4:1" "Attack=30 ms" "Thresh=-6 dB"` en cualquier dispositivo: los de Live, los de Max for Live y plugins |
| Mezclador | Volumen en dB, paneo, envíos, mute y solo, en pistas, retornos y máster |
| Crear | Pistas, instrumentos, efectos, clips MIDI con notas y Arrangement a partir de clips |
| Automatización | Lista la automatización de un set guardado, con compás, minuto y valor, y te guía para dibujarla y comprobarla |
| Premáster y máster | Te guía con los niveles, los ajustes de exportación y la medición del archivo final |
| Seguridad | Simulación, relectura tras cada cambio, `undo`, `backup`, `diff`, `restore` |
| Aprender dispositivos | Mide qué muestra cada control. Incluye escalas de 55 dispositivos de Live y 43 plugins |

Lo que no puede hacer: oír tu música, dibujar automatización, editar marcadores de warp, crear grupos ni cargar
dispositivos en retornos o en el máster. Los plugins grandes necesitan un paso tuyo: Live oculta sus controles hasta que
pulsas **Configure** en el dispositivo y haces clic en los que quieras. Algunos plugins, a menudo en su
versión AU, no le dan unidades a Live: usa la versión VST3 si existe. Tampoco guarda tu proyecto: eso siempre lo haces tú.

## Requisitos

- Ableton Live 11 o 12 con el Remote Script de [AbletonMCP](https://github.com/ahujasid/ableton-mcp), de Siddharth
  Ahuja (MIT). Se recomienda la versión 1.9 o posterior.
- Python 3.9 o posterior. No hace falta instalar paquetes.
- Un agente de IA con acceso a una terminal. Los chats web y los entornos remotos no llegan a Live.

## Instalación

**Cualquier agente**, con la [herramienta skills](https://github.com/vercel-labs/skills) (necesita Node.js):

```bash
npx skills add fugazi/ableton-live-skills --skill ableton-live --global
```

**Claude Code**, como plugin:

```text
/plugin marketplace add fugazi/ableton-live-skills
/plugin install ableton-live@fugazi-music-production
```

**A mano**: copia `skills/ableton-live/` en la carpeta de skills de tu agente.

Guías por herramienta, en inglés: [Claude Code](docs/claude-code-setup.md), [Cursor](docs/cursor-setup.md),
[GitHub Copilot](docs/copilot-setup.md) y [otros agentes](docs/other-agents-setup.md).

## Pruébalo

Con un set abierto, pídele a tu agente:

- "¿Qué valores tiene ahora el compresor de mi bus de batería?"
- "Baja el envío B del kick a -12 dB."
- "Crea una pista con Drift y un stab a contratiempo de 4 compases en Fa menor, con Echo al 45 % de feedback."
- "¿Qué valores acepta este plugin?"
- "Aprende este plugin para poder ajustarlo en unidades reales."
- "Deshaz el último cambio."

O usa el script directamente:

```bash
python3 skills/ableton-live/scripts/live.py status
python3 skills/ableton-live/scripts/live.py map
python3 skills/ableton-live/scripts/live.py set "Drum Bus" compressor "Ratio=4:1" --dry-run
python3 skills/ableton-live/scripts/live.py params "Drum Bus" compressor --ranges
python3 skills/ableton-live/scripts/live.py learn "Drum Bus" compressor
```

`params --ranges` muestra qué valores acepta cada control. `learn` mide un dispositivo que aún no tiene escala: mueve
los controles durante un minuto o más y luego los devuelve a su sitio, así que no lo uses mientras grabas o tocas en
vivo.

## Qué se ha probado

| Configuración | Estado |
|---|---|
| Live 12.4 en macOS, Remote Script 1.9.0 | Todos los comandos probados en sets reales |
| Live 12.4 en macOS, Remote Script 1.7.1 | Lectura, parámetros, deshacer y copias probados en un set real |
| Scripts de Python en macOS, Linux y Windows | Cubiertos por pruebas automáticas con un Live simulado |
| Live en Windows, Live 11 | Debería funcionar; sin probar. Se agradecen reportes |
| Medir dispositivos | A través de Live en cualquier sistema; archivos VST3 sin abrir Live, solo en macOS |

Es una versión 0.x: los comandos aún pueden cambiar. Guarda tu proyecto antes de dejar que un agente trabaje en él.

## Privacidad

Los scripts solo hablan con `127.0.0.1` y no envían nada a internet. Tu agente sí envía lo que lee (nombres de
pistas, clips y dispositivos, y valores) a su proveedor de IA, como todo lo demás de una conversación. AbletonMCP es
un proyecto aparte: su servidor MCP, que este skill no necesita ni inicia, tiene su propia configuración de telemetría.

## Licencia y marcas

[MIT](LICENSE). Proyecto no oficial, sin relación ni respaldo de ninguna de las marcas mencionadas. Todas las
marcas pertenecen a sus respectivos dueños y se usan solo para identificar productos compatibles. No se incluye código,
presets ni samples de terceros.
