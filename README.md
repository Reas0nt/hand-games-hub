# Hub de Juegos

Lanzador de juegos controlado con la mano. Muestra en pantalla los juegos
descubiertos automáticamente en `games/`. Mover la mano a la izquierda o a la
derecha para elegir un juego y mantener la pinza (pulgar con índice) durante
unos 0,8 s para iniciarlo. Al salir del juego, el hub vuelve a aparecer.

El hub y todos los juegos comparten un mismo entorno virtual de Python (`.venv`).

## Acerca del proyecto

Proyecto para ferias y exposiciones, desarrollado por estudiantes de Ingeniería
en Informática del Instituto Profesional Santo Tomás, sede Chillán, Chile.

| Juego | Carpeta | Repositorio original |
|-------|---------|----------------------|
| Space Invaders: Hand Control Edition | `games/space-invaders` | [Reas0nt/SpaceInvaderHandControl](https://github.com/Reas0nt/SpaceInvaderHandControl) |
| Flappy Hand | `games/flappy` | [Maikol2305/Flappy-Bird](https://github.com/Maikol2305/Flappy-Bird) |
| Escape Drive (EEG) | `games/escape-drive` | Desarrollado en este repositorio |

Los juegos están copiados dentro de este repositorio. Space Invaders se migró de
la API antigua `mp.solutions` a la API Tasks de MediaPipe, para que ambos juegos
compartan `mediapipe==1.2.3`.

## Estructura de carpetas

```text
.
├── handkit/                  # cámara y gestos compartidos (env, gestures, tracker, axis, worker)
├── eegkit/                   # sensor EEG compartido (thinkgear, signal, source)
├── hub_app/                  # hub (config.py, launcher.py, selection.py, ui.py, app.py)
├── games/
│   ├── _template/            # plantilla; no se muestra en el hub
│   ├── space-invaders/       # game.json, código y recursos
│   ├── flappy/               # game.json y código
│   └── escape-drive/         # game.json, lógica, render y main
├── models/
│   └── hand_landmarker.task  # única copia del modelo
├── tests/
├── .claude/skills/           # add-game, port-game, handkit, eegkit, hub-testing
├── hub.py
├── run.bat / run.sh
└── requirements.txt
```

El hub detecta los juegos leyendo `game.json` en cada carpeta de `games/`; no
existe un `games.json` central.

## Requisitos

- Python 3.12
- Una cámara web
- `models/hand_landmarker.task` (incluido en el repositorio)

Las dependencias están fijadas en `requirements.txt`:

```text
mediapipe==1.2.3
pygame-ce==2.5.8
pyserial==3.5
pytest==9.2.0
```

`pyserial` solo se usa para leer el sensor EEG de Escape Drive.

`mediapipe` instala también `opencv-contrib-python` y `numpy`. No instalar
`opencv-python` ni `pygame` por separado, porque entran en conflicto.

## Instalación

### 1. Clonar el repositorio

```sh
git clone https://github.com/Reas0nt/hand-games-hub.git
cd hand-games-hub
```

### 2. Crear el entorno e instalar dependencias

**Windows** (PowerShell o CMD):

```bat
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

**Linux**:

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Si se usa [uv](https://docs.astral.sh/uv/), también sirve:

```sh
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements.txt
```

### 3. Ejecutar

- **Windows**: doble clic en `run.bat`, o ejecutar `run.bat` en la terminal.
- **Linux**: `./run.sh` (el archivo ya tiene permiso de ejecución en el
  repositorio; si no, usar `chmod +x run.sh`).

## Controles

| Acción | Gesto | Teclado |
| --- | --- | --- |
| Cambiar selección | Mover la mano a izquierda/derecha | Flechas izquierda / derecha |
| Iniciar el juego seleccionado | Pinza mantenida (unos 0,8 s) | Enter o Espacio |
| Reintentar la cámara | - | F5 |
| Salir del hub | - | Esc |

Al volver de un juego, los gestos se ignoran durante 2 segundos para que una
pinza hecha dentro del juego no inicie otro.

## Variables de entorno

- `HUB_CAMERA_INDEX`: índice de la cámara (por defecto `0`). El hub lo usa y lo
  pasa a los juegos; Flappy también toma `0` por defecto.
- `HANDKIT_MODEL_PATH`: ruta al modelo `hand_landmarker.task` (por defecto
  `models/hand_landmarker.task`). El hub la pasa a los juegos.
- `HUB_WINDOWED=1`: ejecuta el hub en una ventana de 1280x720 en lugar de
  pantalla completa.
- `EEG_PORT`: puerto serie del sensor EEG para Escape Drive (por ejemplo
  `COM5` o `/dev/rfcomm0`). Sin esta variable, el juego usa EEG simulado.
- `EEG_SIM=1`: fuerza el EEG simulado aunque `EEG_PORT` esté definida.

## Escape Drive y el sensor EEG

Escape Drive es un juego de conducción en primera persona: la mano controla la
dirección y la concentración medida por EEG controla la velocidad. Si la
concentración se mantiene muy baja durante 2 segundos, el auto frena. Una
tormenta persigue al jugador; la partida termina si alcanza al auto o si se
pierden las 3 vidas al chocar.

El sensor MindLink (chip TGAM de NeuroSky) se comunica por Bluetooth clásico con
el protocolo ThinkGear a 57600 baudios:

1. Emparejar el sensor desde la configuración Bluetooth del sistema (el PIN
   suele ser `0000` o `1234`).
2. En Windows, buscar el puerto COM saliente asignado al sensor (Configuración de
   Bluetooth > Más opciones > Puertos COM).
3. Definir `EEG_PORT` con ese puerto antes de iniciar el hub.

Dentro del juego, el menú permite calibrar la posición de la mano, calibrar el
EEG (15 segundos de lectura) y activar o desactivar el modo simulado. En modo
simulado, las flechas arriba/abajo fijan la concentración y `0` vuelve al modo
automático. Las flechas izquierda/derecha también controlan la dirección.

La concentración ("attention") es una estimación del propio sensor, se actualiza
aproximadamente una vez por segundo y es sensible al ruido y a los parpadeos. El
juego la trata como una señal de control experimental, no como una medición
precisa del esfuerzo mental.

## Agregar un juego

Copiar `games/_template/` a `games/<id>/` y editar el `game.json` de la nueva
carpeta:

```json
{
  "id": "my-game",
  "title": "My Game",
  "description": "Short hint shown under the card.",
  "entry": "main.py",
  "thumbnail": null,
  "python": null,
  "order": 100
}
```

- `id` debe ser igual al nombre de la carpeta.
- `entry` es relativo a la carpeta del juego y debe existir como archivo.
- `thumbnail` es relativo a la carpeta del juego. Usar `null` u omitirlo para
  mostrar una tarjeta de color; si el archivo no existe, tampoco se muestra.
- `python` es opcional y se resuelve desde la carpeta del hub. Con `null`, el
  juego se ejecuta con el Python del hub (`.venv`).
- `order` es un entero (por defecto `100`). Los juegos se ordenan por
  `(order, id)`.

Las carpetas cuyo nombre empieza con `_` o `.` se ignoran, al igual que las
carpetas sin `game.json`. Un manifiesto inválido impide que el hub arranque.

Para implementar el juego, usar `handkit` (cámara, gestos y variables de
entorno). Los archivos de datos deben ser relativos a la carpeta del juego,
porque el hub inicia cada juego con esa carpeta como directorio de trabajo. Una
salida con código `0` se considera normal; cualquier otro código muestra en el
hub la última línea de error del juego.

La guía para agentes de código está en [AGENTS.md](AGENTS.md). Los skills del
proyecto están en [`.claude/skills/`](.claude/skills/):

- [`add-game`](.claude/skills/add-game/SKILL.md): agregar un juego desde la plantilla.
- [`port-game`](.claude/skills/port-game/SKILL.md): incorporar un juego externo.
- [`handkit`](.claude/skills/handkit/SKILL.md): API e invariantes del kit compartido.
- [`hub-testing`](.claude/skills/hub-testing/SKILL.md): ejecutar y ampliar los tests.

## Ejecutar los tests

```sh
.venv/bin/python -m pytest -q
```

En Windows: `.venv\Scripts\python -m pytest -q`.

## Solución de problemas

- **"Camera not available - use keyboard"**: otra aplicación puede estar usando
  la cámara. Cerrarla y presionar F5, o definir `HUB_CAMERA_INDEX` con otro
  índice.
- **"Hand model missing: models/hand_landmarker.task"**: falta la copia
  compartida del modelo en `models/hand_landmarker.task`. Recuperarla del
  repositorio; no es necesario copiarla en la carpeta de cada juego.
- **Flappy no abre la cámara**: por defecto usa la cámara `0`. Definir
  `HUB_CAMERA_INDEX` para elegir otra; si el índice elegido falla, el juego
  intenta con la cámara `0`.
- **`module 'mediapipe' has no attribute 'solutions'`**: código antiguo. Todo el
  proyecto usa la API Tasks de MediaPipe (`mediapipe==1.2.3`). Actualizar el
  archivo y reinstalar con `requirements.txt`.
- **Un juego falla justo al iniciar**: el mensaje de error en el hub muestra la
  última línea de la salida de error del juego.
