# Diseño: target web

> Documento de trabajo (13 dic 2026). Target de CYD que genera una pagina web:
> un solo `.html` con el interprete de CYD escrito en JavaScript y la aventura
> dentro. Requisito previo: [VM.md](VM.md) y
> [ZXV_TARGET_DESIGN.md](ZXV_TARGET_DESIGN.md), del que sale casi todo.
> Fases 1 a 3 hechas (§9).

---

## 1. Decisiones

Acordadas con Sergio:

- **Interprete propio en JavaScript.** Ni emular una maquina (el kit web de
  ZX-V o un emulador de Spectrum) ni compilar el runtime C a WASM: la VM de CYD
  reescrita en JS, sin herramientas nuevas para nadie.
- **Las capacidades de ZX-V**: color 0-15 y paleta (`PALETTE`, `FADEOUT n`,
  `FADEIN`), imagenes PNG sin colour clash, modo 1 (512 x 384), `SAMPLE`,
  `AYFX`, TurboSound y `.zxm`. Un proyecto de Spectrum migra a web igual que a
  zxv.
- **Un solo `.html`**: el interprete y los datos van dentro. Funciona abierto
  desde el disco (`file://`) y se sube tal cual a itch.io (en un `.zip`) o a
  cualquier servidor.
- **`lib/` en JS, `IMPORT` de codigo propio da error**: las rutinas nativas de
  `math16_32`, `strings`, `sprites` y `sprites_px` se reescriben en el
  interprete, como en zxv se hicieron en C.

## 2. El modelo: el runtime de ZX-V

El runtime C de ZX-V (`src/zxv`) ya resolvio lo dificil: una VM sin Z80, que
lee el mismo bytecode, con la semantica del interprete Z80 y una pantalla de
4 bpp con sombra de bits y atributos. El interprete JS es **un port de ese
runtime, fichero a fichero**, con las mismas estructuras (VRAM de 4 bpp en
palabras de 32 bits, sombra de 1 bpp, atributo de 16 bits, almacen de la
imagen). Asi el mismo programa da, pixel a pixel, la misma pantalla en
`cyd_host` (C) y en el runner de Node (JS): esa es la prueba (§7).

Lo que cambia respecto a ZX-V:

| ZX-V (C) | Web (JS) |
|---|---|
| Bancos al final del `.zxv`, cargados bajo demanda en una cache | Bancos en el `.html` (base64), todos en memoria desde el arranque: sin cache; los arrays que se quedan en su bloque siempre se pueden escribir |
| Esperas activas sobre `zxv_time_us()` | Funciones `async`: cada espera es un `await` (§4) |
| `vram_guard`, pagina 1 de VRAM | No hacen falta |
| La ROM de ZX-V muestra la pantalla de carga | La muestra el interprete (banco `load`) |
| `NNN.SAV` en la SD | `localStorage`, con el mismo registro y CRC (§6) |
| Musica y efectos por el SDK y el sintetizador de ZX-V | Port a JS de la libreria de musica del SDK y de su sintetizador AY/muestras, en un AudioWorklet (§5) |

## 3. El compilador

`model = web` (extension `.html`). Es el target zxv con otra salida:

- `cydc_zxv.build_zxv` se parte en `zxv_items(...)` (los bancos, igual que
  ahora) y la escritura del `.zxv`. `cydc_web.build_web` toma los mismos
  bancos, mas `load` (el `.scr` de la pantalla de carga), los empaqueta con
  `pack_banks` (ZXVBANK1, deflate) y los mete en la plantilla.
- Los comandos de ZX-V (`ZXV_OPCODES`) valen en `zxv` y en `web`.
- Opciones: las de zxv (`--zxv-mode`, `-smp`, `-afb`) valen tambien para web.
- El interprete esta en `src/cydc/cydc/web/*.js`: JavaScript plano, sin
  `import` ni `export`, ficheros que comparten un ambito. El compilador los
  concatena en orden dentro de una funcion y los pone en la plantilla
  (`web/page.html`). No hay paso de build: el paquete lleva las fuentes.

La pagina: `<script id="cyd-game" type="application/octet-stream">` con los
bancos en base64, y el interprete en otro `<script>`. Los bancos se
descomprimen con `DecompressionStream('deflate-raw')` (todos los navegadores
actuales y Node 18+): no hace falta portar inflate.

## 4. Esperas: `async`/`await`

El runtime C espera mirando el reloj (`while (inkey_menu());`, `halt()`,
`busy_wait_us`). En el navegador eso colgaria la pagina. En JS:

- Las funciones que pueden esperar son `async` y se llaman con `await`: la
  cadena de impresion (`put_var_char` por `TYPERATE`, `crlf` por la pausa de
  pagina), los menus, `WAITKEY`, `PAUSE`, `WAIT`, `INKEY`, `FADEOUT`, `SFX`...
  y la propia VM. El resto (pantalla, atributos, aritmetica) sigue sincrono.
- La plataforma da el reloj y la espera: `now_us()` y `sleep_until(t)`. En el
  navegador, `performance.now()` y `setTimeout`; en Node, un **reloj virtual**
  que avanza al esperar (como el de `cyd_host`): las pruebas son rapidas y
  deterministas.
- Un bucle de sondeo cede en cada vuelta (`await idle()`, unos ms).
- La VM cede cada cierto numero de opcodes, para que un bucle de calculo sin
  esperas no congele la pagina.
- Los errores (`SYSTEM ERROR`) son excepciones: suben hasta la VM, que pinta
  el mensaje y espera BREAK como en el C. El fin del programa (`END`) tambien.

## 5. Sonido

Igual que en ZX-V: la musica se adelanta unos 35 ms y deja **eventos con su
tiempo** (escrituras de registros de los dos AY, el beeper, ordenes a los
canales de muestras) en una cola; un sintetizador los consume.

- Sintetizador: port de `sdk/sound` (aysynth, smpsynth, sndsynth) a un
  AudioWorklet cargado desde un Blob (funciona desde `file://`).
- Musica: port de `sdk/music` (core, music, pt3, pt3tab, zxm, afx): PT3,
  TurboSound, `.zxm` y AYFX. WyzTracker: port de `src/zxv/wyz.c`. BeepFx:
  port de `sound.c`.
- El audio del navegador necesita un gesto del usuario: la pagina empieza con
  una portada ("pulsa una tecla"), que tambien da el foco al teclado.

## 6. Plataforma

- Pantalla: un `<canvas>` del tamaño del modo, escalado con
  `image-rendering: pixelated`; el borde es el fondo de su marco. Se pinta en
  cada `requestAnimationFrame` desde la VRAM, con la curva de color de ZX-V
  (spec 4.1), la misma que usa `cyd_host`.
- Teclado: la matriz del Spectrum (8 filas), como `ZXV_I_KEYROWS`, asi que
  `INKEY` es el mismo `KEY_SCAN`. Mayusculas = CAPS SHIFT, Control = SYMBOL
  SHIFT, cursores, Retroceso (CAPS + 0), Esc = BREAK.
- Joystick: la Gamepad API como Kempston.
- Guardado: `SAVE`/`LOAD` escriben el registro de `savegame_esxdos.asm` (el
  mismo de zxv) en `localStorage`, con clave el `GAME_ID` y el slot.

## 7. Pruebas

Un runner de Node (`tests/web_host.js`) hace lo mismo que `cyd_host`:

    node tests/web_host.js JUEGO.html OUT.ppm [TECLAS]

con el mismo guion de teclas y las mismas salidas (`OUT.ppm`, `.flags`,
`.border`, y para el sonido `.beeper`, `.ay`, `.snd`). Las pruebas compilan un
programa para `zxv` y para `web`, lo ejecutan en los dos runners y comparan
pantalla y variables. Lo que dependa del azar o del tiempo exacto se compara
aparte.

## 8. Fases

1. Compilador (`model = web`) y runtime JS sin sonido: VM, texto, pantalla,
   entrada, imagenes (`.csc` y PNG), paleta, guardado, nativas. Runner de Node
   y pruebas contra `cyd_host`.
2. Sonido: BeepFx, AY y PT3/TurboSound/`.zxm`, WyzTracker, samples, AYFX.
3. `make_adventure`, la GUI (abrir la pagina en el navegador), proyecto
   (`cyd_project.ini`), CI, ejemplo y documentacion (manual, tutorial).

## 9. Estado (13 dic 2026)

Hechas las tres fases. Como se comprobo:

- **VM, texto, pantalla, imagenes, paleta, guardado, nativas**: las pruebas de
  `test_zxv.py` pasan tambien contra la pagina (`tests/test_web.py`), y
  `TestSameAsZxv` compara pantalla, variables y borde con `cyd_host`, pixel a
  pixel.
- **Musica** (`music.js`, port de `sdk/music`): el registro de escrituras del C
  compilado en el PC y el del JS, identicos en PT3, TurboSound, `.zxm` (los de
  prueba del SDK y canciones reales de ZX-V convertidas a `ZXVMUS02`), AYFX,
  pausa, `LOOP 0` y modulos corrompidos.
- **Sintetizador** (`synth.js`, port de `sdk/sound`): muestra a muestra igual que
  `sndsynth` en C (AY, envolventes, beeper, PCM8, ADPCM, SMPKEY, saturacion). Los
  valores de arranque (estereo ABC, VOLUME 200, SMPVOL 255) son los que la spec
  dice que pone la ROM. El nivel 1 del beeper es media escala (el otro medio es
  el beeper directo), deducido de `aysynth.h`.
- **WyzTracker** (`wyz.js`): el `.ay` de `cyd_host` y el del JS, identicos; y
  `test_wyz_against_the_z80_player` pasa contra el reproductor Z80.
- **En el navegador**: el ejemplo `zxv_demo` como pagina arranca, se maneja con el
  teclado, muestra la PNG con su paleta y suenan `SAMPLE` y `AYFX` (comprobado con
  un analizador en la salida del AudioWorklet).

**Navegadores** (13 dic 2026): Firefox 162 y Edge 159, manejados desde Node
(WebDriver BiDi y CDP, sin herramientas nuevas), desde `file://` y desde
`http://`: arranque, teclado, PNG, `SAVE`/`LOAD` en `localStorage`, y suenan
`SAMPLE`, `AYFX`, PT3, BeepFx y WyzTracker (pico medido en la salida del
AudioWorklet, 48 kHz). Minimo por las APIs (`DecompressionStream("deflate-raw")`
es la mas nueva): Chrome/Edge 103, Firefox 113, Safari 16.4. Safari no se ha
probado (no hay en Windows). Su motor si, en parte: el WebKit 27.2 de Playwright
para Windows arranca la pagina, se maneja, muestra la PNG y guarda, desde
`file://` y desde `http://`, sin errores; pero no tiene Web Audio, asi que el
sonido en Safari sigue sin comprobar (y la pagina funciona, muda, en un navegador
sin audio). Para iOS la pagina pide `audioSession.type = "playback"`, para que
suene con el interruptor de silencio.

**Tactil** (13 dic 2026): la pagina da al interprete los toques (y los clics):
sobre un menu que espera, la opcion tocada (`touch_option`: la seleccion se
mueve como con las teclas, con la subrutina de `CHOOSE IF CHANGED`, y luego se
elige; `menu_state` dice donde estan las opciones); en otro momento, Intro.
Mientras `INKEY` espera una tecla (`g_wants_key`), en una pantalla tactil sale un
teclado del Spectrum en la pagina, con CAPS y SYMBOL para la tecla siguiente.
Botones de teclado y de pantalla completa en la esquina. En vertical el borde se
estrecha y la escala no se redondea por debajo de 2, para que el texto sea
legible. Probado en el panel del navegador emulando un movil (375x812, tactil):
menu, PNG, paleta y escribir un nombre; y en Node (`web_host.js`, `optN`).

Aviso: un `.zxm` del formato antiguo (`ZXVMUS01`) no lo toca el reproductor del
SDK, ni en ZX-V ni en la web; el compilador lo empaqueta igual.
