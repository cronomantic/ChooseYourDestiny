# Diseño: target ZX-V

> Documento de trabajo (6 dic 2026). Target de CYD para ZX-V
> ([github.com/cronomantic/ZX-V](https://github.com/cronomantic/ZX-V), su SDK
> en el submodulo `external/ZX-V`, version 1.0.1). Requisito previo:
> [ARCHITECTURE.md](ARCHITECTURE.md), [VM.md](VM.md) y
> [MULTITARGET_DESIGN.md](MULTITARGET_DESIGN.md). Fases 1 a 6 hechas (§10 a
> §12).

---

## 1. Lo que cambia todo: no hay Z80

ZX-V es una maquina RISC-V de 32 bits a 144 MHz (Hazard3 del RP2350), con
240 KB de RAM de usuario, pantalla de 4 bpp lineal (256 x 192 o 512 x 384, sin
atributos ni tercios), dos AY, doce canales de muestras, beeper, tarjeta SD y
60 Hz logicos. Su BASIC carga `.tap`, pero **no ejecuta codigo Z80**
(spec §11, `machine.md`): un `.tap` de CYD no arranca en ZX-V.

Consecuencia: todo el lado `.asm` de CYD (interprete, `text_manager`,
`screen_manager*`, reproductores, cargadores) **no sirve**. El target ZX-V no
encaja en el mecanismo de ARCHITECTURE §4 (modulos `.asm` + `DEFINE` +
sjasmplus): necesita **otro runtime**.

Lo que si se reaprovecha entero es la mitad Python: preprocesado, lexer, parser,
codegen y bytecode, compresion de texto, fuentes y el pipeline de recursos
(con conversores nuevos).

## 2. Opciones para el runtime

| Opcion | Idea | Veredicto |
|---|---|---|
| **A. VM de CYD en C** | Reescribir el interprete de bytecode en C con el SDK de ZX-V; programa nativo `.zxv` | **Recomendada** |
| B. Emular un Z80 | Un `.zxv` que emule un Spectrum y ejecute el `.tap` de siempre | Descartada: es escribir un emulador de Spectrum, no aprovecha nada de la maquina |
| C. Traducir a otro lenguaje | Generar BASIC compilado o C por aventura | Descartada (ZX Basic descartado por Sergio); generar C obligaria al autor a tener la toolchain RISC-V |

### 2.1 La opcion A en detalle

- **El runtime se compila una vez, por nosotros**, con la toolchain RISC-V del
  SDK, y se distribuye ya hecho (`dist/cydc/zxv/cyd_runtime.zxv` o su imagen).
  El autor de aventuras **no necesita GCC ni sjasmplus** para este target.
- **El compilador empaqueta en Python puro**: toma la imagen del runtime y le
  añade la aventura como **bancos** (`ZXVBANK1`, spec §9.2 y referencia del
  SDK): bytecode, texto comprimido, imagenes, musica, efectos. Escribe la
  cabecera de 72 bytes (`ZXV1`), el CRC-32 de la imagen (zlib) y, si la hay,
  la pantalla de carga. Es lo mismo que hace `sdk/tools/elf2zxv.py --bank`
  (MIT): se puede replicar o vendorizar sin dependencias nuevas.
- El runtime lee los bancos con `zxv_bank_load` (o mapea el fichero con la API
  de ficheros): un juego sigue siendo **un solo fichero**, que funciona desde
  `SD:`, `ROM:`, `EXT:` y la web (`mkweb.py`).
- Encaja con la norma de minimizar tooling externo: cero binarios nuevos para el usuario.

## 3. ¿Target del mismo CYD o version aparte?

**Target del mismo CYD** (`model = zxv`), no un fork:

- El lenguaje, el compilador y los formatos de recursos son los mismos; un fork
  duplicaria el front-end y divergiria en cada cambio de lenguaje (las tres
  superficies: resaltador, manual, tutorial).
- Lo que cambia es **el backend**: en vez de `get_asm_*` + `do_asm_*` hay un
  `build_zxv()` que empaqueta. En `cydc.py` es una rama mas de `model`, sin
  sjasmplus, sin `spectrum_banks`, sin medir el interprete.
- Las capacidades avanzadas entran por el **front-end consciente del target**
  ya diseñado en MULTITARGET §9 (gramatica superconjunto + filtrado por target
  + opcodes libres por target). ZX-V seria el primer target que lo usa de
  verdad.

> **Tension con una decision previa.** MULTITARGET §4 fija el CPC como listón
> del HAL `.asm` y deja el Next para despues por facil. ZX-V no valida ese HAL
> (su runtime es C, no `.asm`); si valida el front-end consciente del target
> (§9), que el CPC tambien necesita. No compite con el CPC: comparte esa pieza.

## 4. Mapa de esfuerzo

| Pieza | Trabajo | Comentario |
|---|---|---|
| Lexer/parser/codegen | Reutilizado | + filtrado por target (MULTITARGET §9) para lo nuevo |
| Interprete (VM) | **Nuevo en C** | Port de `interpreter.asm` (~3.500 lineas Z80) siguiendo VM.md: semantica de saturacion, `FLAGS[0..255]`, pila, `POP_SET_DI`... En C sale mucho mas corto. El limite de 128 opcodes no existe (la tabla de salto alineada a pagina es cosa del Z80): los opcodes nuevos de ZX-V pueden usar `0x80-0xFF` |
| Texto proporcional | Nuevo en C, sencillo | Blitter 1 bpp -> 4 bpp; sin tercios ni rotaciones |
| Imagenes | Conversor Python nuevo + descompresor | `.scr` -> pantalla 4 bpp exacta (mismo aspecto); compresion ZX0 portada a C o `zxv_inflate` |
| Musica PT3 | **Gratis** | `zxv_music` del SDK reproduce PT3 a 50 pasos/s, como el Spectrum |
| Musica WyzTracker | **Nuevo en C** | El SDK no lo trae: port de `wyz_player.asm` dentro del runtime (§5.4) |
| Efectos BeepFx | Port | Reproductor BeepFx en C sobre la cola del beeper con marca de tiempo (`zxv_beeper_event_at`), o renderizado a muestras en Python |
| Teclado/joystick | Sencillo | Cola de teclas y mandos; `KEMPSTON()`/`MENUJOY` sobre el mando 1 |
| `SAVE`/`LOAD` | Sencillo | Ficheros en la tarjeta (`zxv_file_*`); `RAMSAVE`/`RAMLOAD` en memoria |
| Tiempo | Cuidado | `WAIT`/`PAUSE` en cincuentavos (manual): contar con `zxv_time_us`, no con los 60 Hz |
| Empaquetador `.zxv` | Python, acotado | Cabecera, CRC, bancos, pantalla de carga |
| Pruebas | Arnés nuevo | `zxv-cli` (emulador sin ventana, capturas por frame) en lugar de ZEsarUX |

## 5. Migrar proyectos del Spectrum

Requisito de Sergio: un `.cyd` hecho para Spectrum debe compilar para ZX-V.

### 5.1 Lo que migra tal cual

Control de flujo, expresiones, variables, arrays, `DATA`, opciones y menus,
texto, `INK`/`PAPER`/`BORDER` 0-7, `BRIGHT`, `PICTURE`/`DISPLAY`/`BLIT` (en
unidades de caracter), `TRACK`/`PLAY`/`LOOP` con PT3, `SFX`, `SAVE`/`LOAD`,
`WAIT`/`PAUSE`, `CHARSET`, `RANDOM`.

### 5.2 El color: una sola superficie, transparente (propuesta)

La familia de atributos (`FILLATTR`, `PUTATTR`, `GETATTR`, `FADEOUT`, `FLASH`)
depende de un plano de color por celdas independiente de los pixeles
(MULTITARGET §6). ZX-V no lo tiene. Requisito de Sergio: **que sea
transparente para el usuario**, sin modos que elegir.

Propuesta: **una sola superficie con sombra**, siempre activa.

- **Lo que se ve** es la VRAM de 4 bpp: cada pixel con su color (0-15, o lo
  que diga la paleta).
- **La sombra** guarda, por cada pixel, si es de tinta o de papel (bitmap de
  1 bpp: 6 KB en modo 0, 24 KB en modo 1) y, por cada celda de 8 x 8, su
  atributo generalizado (tinta 0-15, papel 0-15, `FLASH`).
- **El texto** pinta solo los pixeles de su glifo, con la tinta y el papel
  actuales, y marca la sombra; actualiza el atributo de las celdas que toca.
  `BRIGHT 1` con `INK`/`PAPER` 0-7 da los colores 8-15.
- **Los comandos de atributos** trabajan sobre la sombra: `FILLATTR`/`PUTATTR`
  recolorean la celda (tinta donde el bit es 1, papel donde es 0), sin tocar
  los pixeles, que es lo que promete el manual; `GETATTR` lee el atributo
  guardado; `FADEOUT` baja la rampa celda a celda; `FLASH` intercambia tinta y
  papel cada 16 cincuentavos.
- **Las imagenes `.scr`** se convierten en compilacion con su sombra exacta:
  se ven igual que en el Spectrum y los atributos funcionan sobre ellas.

Resultado: un guion Spectrum se ve y se comporta igual, y un guion nuevo puede
usar `INK 12`, `PALETTE` o PNG sin declarar nada.

Diferencias asumidas:

- **El texto no tiene *color clash*:** en el Spectrum, escribir en una celda
  cambia el color de todo lo que hay en ella; aqui solo el del glifo. Es una
  mejora, y lo que dependa del clash se consigue con `PUTATTR`/`FILLATTR`.
- **Las imagenes PNG** no tienen tinta ni papel: sus celdas se marcan como
  nativas y los comandos de atributos no las tocan (comportamiento
  documentado, sin error).

Lo que **no** migra:

- **Codigo Z80 del autor:** `IMPORT`/`CALL` y `ASM ... ENDASM`. Error de
  compilacion claro en el target `zxv`.

Las librerias de `lib/` si migran, sin cambiar sus ficheros (§5.3).

### 5.3 Las librerias de `lib/`: nucleos nativos en el runtime (hecho, §10.1d)

`math16_32`, `strings`, `sprites` y `sprites_px` llaman a rutinas Z80 de un
bloque `ASM ... EXPORTS` con `CALL nat_xxx`. La ABI de `OP_EXTERN`
(EXTERN_DESIGN) es minima: entrada con `DE = FLAGS`, y toda la E/S por el
array de variables. Eso se traduce a C tal cual:

```c
void nat_sprdraw(uint8_t *flags);   /* lee y escribe FLAGS[n], como la Z80 */
```

- El runtime trae una **tabla de rutinas nativas por nombre** con las de las
  cuatro librerias, reescritas en C (los sprites, sobre la superficie y la
  sombra de §5.2).
- En el target `zxv`, el compilador **no ensambla** los bloques `ASM`: si
  todos los nombres de `EXPORTS` estan en la tabla del runtime, cada `CALL`
  apunta a la rutina nativa; si falta alguno, error claro (codigo Z80 sin
  equivalente en ZX-V).
- Resultado: las librerias y los guiones que las usan **no cambian**, y el
  usuario no necesita toolchain. El precio es mantener dos versiones de cada
  nucleo (Z80 y C), comprobadas con las mismas pruebas.
- El codigo Z80 propio del autor (`IMPORT` de un `.bin`, `ASM` con nombres
  que no estan en la tabla) sigue sin migrar. Rutinas RISC-V del usuario,
  quiza mas adelante; exigirian la toolchain.

### 5.4 WyzTracker: reproductor en C (decidido)

Sergio: **es imperativo un reproductor**. El SDK no reproduce WyzTracker, asi
que va en el runtime de CYD: port a C de `wyz_player.asm` (~1.200 lineas Z80),
que escribe los registros del AY por la cola del AY (`zxv_ay_write` /
`zxv_ay_event`) a 50 pasos por segundo desde el gancho de frame, como hace
`zxv_music` con el PT3. Los modulos y los instrumentos se empaquetan como
hoy (comprimidos, en bancos). Sin el limite del banco 1 del Spectrum.

### 5.5 Modo nativo: lo que ZX-V añade

Con el filtrado por target, solo en `zxv`:

- **Color por pixel**: `INK`/`PAPER` 0-15 sin clash; `PALETTE n, rgb` (65.536
  colores, 16 por linea) y fundidos por paleta (`FADEOUT`/`FADEIN` globales,
  como en el diseño CPC).
- **Modo 1, 512 x 384**: 64 x 48 caracteres de 8 x 8; con la fuente
  proporcional, el doble de texto por pantalla. Muy util para librojuegos.
- **Imagenes en PNG** de 16 colores (o el `.gfx` del SDK), tamaños libres.
- **Doble pagina** para cambios de escena sin parpadeo.
- **Muestras** (`.wav`) y **AYFX** (`.afb`) ademas del beeper; segundo AY.
- **Memoria**: 240 KB de RAM y los bancos del `.zxv` sin limite practico:
  desaparecen los limites de 16 KB del interprete y de los efectos.

Estas cosas se activan con keywords propias del target (gramatica
superconjunto); un guion que no las usa es un guion Spectrum y compila igual.

## 6. Aventuras largas: el sistema de bancos

Requisito de Sergio: usar los bancos del `.zxv` para aventuras muy largas.

- **El bytecode se parte en bloques de 16 KB direccionados desde 0**, como en
  MLD (`set_bank_offset_list([0, 0])`): una etiqueta es `[bloque, direccion]`
  y el bloque no depende de donde se cargue. Cada bloque es un banco de datos
  del `.zxv` (`c0`, `c1`...), comprimido con deflate si ocupa menos.
- **El runtime tiene una cache de bloques** en la RAM de usuario. Si la
  aventura cabe entera, la carga al arrancar y no vuelve a leer; si no, carga
  cada bloque al saltar a el (`zxv_bank_load`, milisegundos desde la tarjeta)
  y saca el usado hace mas tiempo. El byte de bloque admite 255 bloques: unos
  4 MB de guion.
- **Los arrays de `DIM` se sacan del bytecode** a una zona residente, como en
  MLD de 48K (`relocate_arrays_resident`, operando `[0xFE, desplazamiento]`):
  si su bloque sale de la cache, sus escrituras no se pierden. El
  empaquetador guarda la zona inicial en su propio banco.
- **Imagenes, musica y `DATA`**, un banco cada una (`i003`, `t005`, `data`);
  las imagenes y las pistas se cargan al pedirlas (`PICTURE`, `TRACK`).
- Desde `EXT:` (unos 80 KB/s) un bloque tarda bastante mas: por eso conviene
  la carga entera al arrancar cuando cabe.

## 7. Modo 1 y graficos sin *color clash*

### 7.1 El modo de pantalla

- **Modo 0** (256 x 192, 32 x 24 caracteres): el de siempre, y el que usan
  los proyectos que vienen del Spectrum.
- **Modo 1** (512 x 384, 64 x 48 caracteres): el doble de texto con la misma
  fuente. Propuesta: elegirlo en compilacion (opcion del compilador o del
  fichero de proyecto), porque cambia la geometria entera: margenes, ventanas,
  `AT`, `BLIT` y el tamaño de las imagenes. Cambiarlo en marcha seria un
  comando nuevo, si hiciera falta.
- En modo 1 las coordenadas de caracter llegan a 63 x 47: siguen cabiendo en
  un byte, asi que el bytecode no cambia. El runtime trabaja en 16 bits por
  dentro (los 512 pixeles no caben en un byte).
- **Una imagen `.scr` en modo 1** ocupa su tamaño real (256 x 192) arriba a
  la izquierda, en las celdas 0-31 x 0-23 de la rejilla de 64 x 48: `BLIT` la
  coloca donde se quiera. (Se penso en doblar cada pixel, pero las
  coordenadas de caracter dejarian de coincidir con las del texto.)

### 7.2 Imagenes sin *color clash*

- **Imagenes PNG** indexadas de hasta 16 colores, de 256 x 192 (modo 0) o
  512 x 384 (modo 1), o mas pequeñas (como el `-il` de hoy). Se guardan a
  4 bpp, comprimidas, cada una en su banco.
- Conviven con las `.scr`: el compilador acepta `003.scr` o `003.png` para la
  misma imagen.
- **`PICTURE`/`DISPLAY`/`BLIT` no cambian**: `BLIT` sigue en unidades de
  caracter y copia pixeles de 4 bpp; sin atributos que arrastrar.
- **Paleta propia:** un PNG que no use los 16 colores de siempre lleva su
  paleta, que `DISPLAY` aplica (como el diseño CPC: nunca automatica en
  `BLIT`, porque la paleta es de toda la pantalla).
- **Atributos sobre una PNG:** sus celdas quedan marcadas como nativas en la
  sombra (§5.2) y los comandos de atributos no las tocan.

## 8. Plan por fases (propuesta)

1. **VM en C + empaquetador**, modo compatible, solo texto: el bytecode actual
   corre en ZX-V. Pruebas con `zxv-cli` y capturas.
2. **Imagenes** (`.scr` -> pantalla ZX-V), `BLIT`, atributos, `FLASH`,
   pantalla de carga.
3. **Sonido**: PT3 por `zxv_music`, WyzTracker en C, BeepFx, `SAVE`/`LOAD` en la tarjeta,
   teclado/joystick. Con esto, migracion completa de proyectos sin Z80.
4. **Librerias** de `lib/` con nucleo nativo ZX-V.
5. **Modo nativo**: front-end consciente del target (MULTITARGET §9),
   `PALETTE`, modo 1, PNG, muestras. Resaltador + manual + tutorial.

## 9. Decisiones

- [x] **Donde vive el runtime en C**: en este repositorio, en una **rama
      nueva** (Sergio, 6 dic 2026).
- [x] **Modelo de color**: transparente para el usuario; una sola superficie
      con sombra (§5.2). Aprobado por Sergio.
- [x] **WyzTracker**: reproductor obligatorio (Sergio). Port a C en el runtime
      (§5.4).
- [x] **Aventuras largas**: bancos del `.zxv` y cache de bloques (Sergio; §6).
- [~] **Modo 1 y graficos sin clash** (Sergio pide estudiarlo): propuesta en
      §7, modo elegido en compilacion.
- [x] **Libreria `lib/`**: propuesta, nucleos nativos en C dentro del runtime,
      resueltos por nombre de `EXPORTS`, sin tocar las librerias (§5.3).
      Aprobado por Sergio.
- [x] **Fase 6** (Sergio, 6 dic 2026): `SAMPLE n[, vol, pan]` con las `.wav`
      de `-smp`; `AYFX n` con un `.afb` en el segundo AY; `TRACK` con
      TurboSound y `.zxm`; doble pagina fuera (§12).
- [x] **Fase 5** (Sergio, 6 dic 2026): opcodes propios de ZX-V en los bytes
      impares (§11.1); `INK`/`PAPER` 0-15 con el mismo comando (§11.2);
      `PALETTE n, r, g, b` y `FADEOUT n`/`FADEIN n` por paleta (§11.3).

## 10. Estado de la implementacion

### 10.1 Fase 1 (hecha, 6 dic 2026)

- **Runtime en C** en `src/zxv/`: `vm.c` (los 128 opcodes), `text.c` (texto
  proporcional, ventanas, margenes, menus, viñetas), `screen.c` (superficie
  con sombra, §5.2), `input.c` (la matriz del Spectrum: el `KEY_SCAN`,
  `K_TEST` y `K_DECODE` de la ROM; mando como Kempston), `main.c` (bancos,
  cache de bloques, el reloj de 50 Hz). `make` lo compila con el SDK
  (`ZXV_SDK=`) y `make install` lo deja en `src/cydc/cydc/zxv/cyd_zxv.zxv`.
- **Empaquetador** `src/cydc/cydc/cydc_zxv.py` y target `zxv` en `cydc.py`
  (`cydc zxv juego.cyd SJASMPLUS SALIDA`: el ensamblador no se usa, pero el
  argumento sigue siendo obligatorio). `--zxv-mode 1` elige el modo 1.
- **Arnes para el PC**: `make host` compila el mismo runtime con un SDK
  simulado (`src/zxv/host/`): `build/cyd_host.exe juego.zxv salida.ppm
  "w500 ENTER"`. Tiempo simulado, teclas por guion, pantalla en PPM.
- **Pendiente** entonces: WyzTracker (fase 3) y rutinas nativas (fase 4).

### 10.1b Fase 2 (hecha, 6 dic 2026)

- **Imagenes**: `PICTURE`, `DISPLAY` y `BLIT` (las tres formas). El `.csc`
  que el compilador ya hace para el Spectrum (con las lineas y el espejo de
  `images.json`) va tal cual en el banco `sN`, y `PICTURE` hace lo que
  `IMG_LOAD`: borra el almacen, descomprime con el ZX0 del runtime (`zx0.c`)
  y reconstruye la mitad derecha si la imagen es espejo. Mismo formato y
  misma logica que el Spectrum.
- **PNG sin color clash** (`NNN.png` cuando no hay `.scr`): lector propio en
  Python puro (`cydc_png.py`, sin Pillow). Colores de siempre (acepta las
  paletas habituales del Spectrum) o hasta 16 propios: entonces la imagen
  lleva su paleta, que `DISPLAY`/`BLIT` aplican a la tabla 0 (global: afecta
  tambien al texto y al borde) y que una imagen sin paleta devuelve a la de
  siempre. Las celdas que pinta una PNG quedan marcadas como nativas.
- **Pantalla de carga** (`-scr`): va en la cabecera del `.zxv`; la ROM la
  enseña al cargar y se queda durante `-pause` hasta el primer `CLEAR`.
- **Memoria**: un fondo comun de 120 KB en la RAM de usuario (meta, `DATA`,
  arrays y bloques) y, en modo 0, la pagina 1 de la VRAM (nunca visible)
  para el almacen de imagenes y 4 ranuras de la cache. Pila: 64 KB.
- **Pruebas**: `tests/test_zxv.py` (empaquetado, PNG, y de punta a punta con
  el runtime en el PC: aventura de 12 bloques, colores, `.csc` normal y con
  espejo, PNG).

### 10.1c Fase 3 (hecha, 6 dic 2026)

- **`SAVE`/`LOAD`/`RAMSAVE`/`RAMLOAD`** (`save.c`): port de
  `savegame_esxdos.asm`, el mismo registro de 277 bytes, el mismo CRC16 y el
  mismo nombre (`NNN.SAV` en la carpeta actual de la tarjeta). Una partida
  del target esxdos y una de ZX-V son el mismo fichero (comprobado byte a
  byte con ZEsarUX).
- **Musica PT3** (`sound.c`): el modulo tal cual (banco `tN`), tocado por la
  biblioteca de musica del SDK (solo PT3, 50 pasos por segundo) desde el
  gancho de frame. El estado del motor (`VTR_STAT`: cargada, sonando, sin
  bucle) se lleva igual: `TRACK` carga y deja parado, `PLAY 0/1` pausa y
  sigue, `PLAY`/`LOOP` sin pista dan el error 5, y `LOOP` puede cambiar con
  la musica sonando (la biblioteca se compila con `MUS_STATE_EXTERN`, su
  modo documentado para la ROM, para poder tocar su estado). Sin `-trk`,
  `TRACK`/`PLAY`/`LOOP` no hacen nada, como en el Spectrum.
- **Efectos BeepFx** (`sound.c`): el fichero de BeepFx se ensambla tal cual
  con sjasmplus (banco `sfx`) y el reproductor esta reescrito en C con los
  tiempos de sus bucles en ciclos del Z80 (3,5 MHz): los cambios del beeper
  van a la cola con hora. Bloquea hasta que acaba, como el original, y los
  efectos seguidos suenan sin hueco. Diferencias: el ruido lee una tabla
  pseudoaleatoria en vez de la ROM del Spectrum, y la musica sigue sonando
  durante el efecto (en el Spectrum, con las interrupciones quitadas, se
  para).
- **WyzTracker** (`wyz.c`): port a C de `wyz_player.asm` (ZX PSG proPLAYER
  0.47c). Los datos son el mismo banco que el motor ensambla en `$C000`
  (instrumentos, canciones comprimidas con ZX0, buferes de canal y
  variables) con sus simbolos (banco `wyz`): el C trabaja sobre esa imagen
  con las mismas direcciones de 16 bits, asi que las tablas, el orden fijo
  de las variables y hasta los desbordes de los buferes de canal se portan
  igual; donde el Z80 depende del acarreo de la instruccion anterior, el C
  tambien. 50 pasos por segundo desde el gancho de frame, a la cola con hora
  del AY. `TRACK`/`PLAY`/`LOOP`/`END` hacen lo que el `WYZ_CALL` del motor
  (`PLAY 0` es `PLAYER_OFF`, como alli).
- **Verificacion de WyzTracker**: un interprete Z80 minimo en Python (solo
  herramienta de prueba, fuera del repositorio) ejecuta el binario original
  del reproductor; sus escrituras al AY en cada interrupcion coinciden con
  las del port en C registro a registro: tres canciones reales, 9.000 pasos
  (3 minutos) cada una, sin una diferencia. ZEsarUX no sirvio para esto: parar en cada
  interrupcion por ZRCP cuesta unos 30 s por paso.

### 10.1d Fase 4 (hecha, 6 dic 2026)

- **Nucleos de `lib/` en C** (`src/zxv/natives.c`): las 15 rutinas de
  `math16_32`, las 5 de `strings` y las 4 de `sprites` y de `sprites_px`,
  cada una paso a paso como su Z80, sobre `FLAGS` y con los mismos efectos
  secundarios (lo que `mul32`/`mul1632`/`div32` dejan en A, B y C, la
  division entre 0, el buffer de digitos de `print`, el bit alto que pierde
  el resto de `div32`). Una cadena que pasaria de `FLAGS+255` se corta ahi
  (en el Z80 seguiria por la memoria del motor).
- **Sprites sobre la sombra** (§5.2): cada byte nuevo se escribe con los
  colores de su celda y deja intactos los pixeles que el sprite no toca;
  `sprAttr` cambia el atributo de la celda y la recolorea entera, como la
  ULA (el *color clash* es el mismo que en el Spectrum). `sprSave` guarda de
  cada celda las palabras de 4 bpp que se ven, su sombra, su atributo y la
  marca de celda nativa, asi que `sprRestore` devuelve tambien el fondo de
  una PNG. Mismos huecos y limites (4 huecos de 8 o 12 caracteres, `sprErr`).
  En modo 1 se recorta a 64 x 48 caracteres.
- **Como se resuelve un `CALL`**: cada bloque `ASM` de las librerias lleva
  la marca `; zxv-native: <libreria>` (un comentario: el Spectrum no cambia).
  En el target `zxv` el compilador no ensambla nada: busca la marca del
  bloque que exporta el nombre y apunta el `CALL` a `NATIVE_BANK` (`0xFD`)
  con un indice en el banco `nat`, la lista de nombres `libreria:rutina` que
  usa la aventura. El runtime la resuelve contra su tabla al arrancar.
  Distinto de la propuesta (resolver solo por el nombre de `EXPORTS`): asi
  un bloque `ASM` del autor que exporte por casualidad `nat_add16` da error
  en vez de recibir en silencio la version en C. Un bloque sin la marca
  (codigo Z80 del autor, `IMPORT`) es un error de compilacion claro. Si el
  autor copia y modifica una libreria conservando la marca, ZX-V usa la
  version en C de siempre, no la suya.
- **Verificado contra el Spectrum** (ZEsarUX, 48k; las 256 variables y la
  pantalla): programas aleatorios de `math16_32` (3, unas 60 operaciones
  cada uno, con division entre 0 y valores limite), de `strings` (3) y de
  `sprites` y `sprites_px` (3 de cada, 70 operaciones sobre el escenario de
  los ejemplos: recortes por la derecha y por abajo, `sprPY`/`sprPX` al
  pixel, `sprAttr`, huecos que no existen o no caben). Variables identicas
  en todos; pantalla identica salvo la viñeta animada de `WAITKEY`. En el
  emulador de ZX-V, los ejemplos `sprites_px` y `math_library`.
- **Pruebas**: `tests/test_zxv.py` (`test_math16_32`, `test_strings`,
  `test_sprites`, `test_sprites_px`, contra Python y contra el dibujo
  esperado, sin ZEsarUX). Las de sprites compilan una vez por libreria: el
  ZX0 en Python de dos `.scr` cuesta unos 45 s.

### 10.2 Verificado

- En el emulador (`zxv-cli`, modo estricto, sin avisos): guiones propios y los
  ejemplos `guess_the_number`, `windows`, `multicolumn_menu`, `input_test` y
  `test` (texto, colores, ventanas, menus en columnas, acentos).
- **Contra el Spectrum real** (ZEsarUX, 48k, mismo guion): `guess_the_number`
  da la pantalla identica pixel a pixel; `windows` y `multicolumn_menu`
  difieren en una sola celda, la viñeta animada (otra fase de su animacion).
- **Aventura larga**: 200 secciones de 700 caracteres, 146 KB de bytecode en
  10 bloques (mas que las 8 ranuras de la cache): 250 GOSUB/RETURN entre
  bloques, contador y array correctos, en el PC y en el emulador.
- **Modo 1**: los mismos ejemplos con `--zxv-mode 1` (64 x 48 caracteres),
  y un PNG de 512 de ancho con texto y una `.scr` colocada con `BLIT`.
- **Imagenes contra el Spectrum** (ZEsarUX, 48k): `blit` y `blit_island`
  (hasta su ultima pantalla) identicos salvo la viñeta animada; `DISPLAY` de
  imagen de 84 lineas (fila de atributos a medias), de 80 lineas y con espejo
  forzado, identicos salvo la viñeta.
- **En el emulador de ZX-V**: PNG con texto, `FILLATTR` y `BLIT`; PNG con
  paleta propia; `blit_island`; la pantalla de carga identica pixel a pixel a
  `LOAD.SCR`.

### 10.3 Observaciones abiertas

- **Texto amarillo en vez de blanco (no reproducible)**: en las primeras
  ejecuciones, un texto con `INK 7` tras un texto largo salio amarillo (el
  bit 0 del indice de color perdido) en el emulador, aunque el atributo de la
  celda decia 15 y el arnes del PC lo pintaba blanco. Con el mismo bytecode y
  el runtime recompilado ya no ocurre (seis ejecuciones seguidas). Si vuelve,
  sospechar de la transferencia de la pagina (§4.8 de la especificacion).
- **`zxv-cli --turbo`** no sirve para estas pruebas: ni el BASIC llega a
  arrancar en 400 fotogramas. Usar tiempo real.
- **`UPDATE_OPTIONS_POS`** comparaba la fila de cada opcion con `MIN_X` (en
  pixeles) en vez de con `MIN_Y`: error confirmado y corregido para la 1.7.1
  (rama `claude/fix-options-min-y-3c6d90`); el runtime C ya lleva el arreglo.
  Otros errores del motor encontrados al portar (OPTION sin viñeta,
  `DISPLAY` sin `PICTURE`, `FADEOUT` sin recorte, `COMPARE_GAME_ID`, `SFX`
  con expresion...): se arreglan en esa misma rama. El runtime C ya hace lo
  que hara la 1.7.1 (`FADEOUT` recortado, `WINDOW`/`CHARSET` recalculan el
  margen del retroceso, `COMPARE_GAME_ID` de 16 bytes, `OPTION` sin viñeta
  en la posicion del cursor, `DISPLAY` sin `PICTURE` no hace nada, `BACKSPACE` no baja
  de 0 las lineas impresas y `CHOOSE IF WAIT` empieza con la viñeta de
  seleccion).
- **Arnes de ZEsarUX y sesiones en paralelo**: usa el puerto 10000 fijo; dos
  sesiones a la vez se pisan (se lee el programa de la otra). El script de
  comparacion de este trabajo usa el 10077.

## 11. Fase 5: modo nativo (hecho, 6 dic 2026)

Lo que el guion puede pedir solo en ZX-V (§5.5), con el front-end
consciente del target de MULTITARGET §9 (una gramatica, validacion por
target).

### 11.1 Opcodes: los bytes impares

Los 128 opcodes estan ocupados, pero el bytecode guarda cada uno
multiplicado por 2 (el Z80 indexa asi su tabla de saltos): el bit 0 del byte
siempre es 0. En ZX-V los bytes impares son una **segunda tabla de 128
opcodes, solo de este target**. El Spectrum no cambia en nada; el codegen
solo emite un byte impar si el target es `zxv`, y la validacion rechaza
esos comandos en los demas targets con un error claro.

### 11.2 Color por pixel: `INK`/`PAPER` 0-15

- En `zxv`, `INK` y `PAPER` aceptan 0-15: 8-15 son los colores brillantes
  (o los que diga la paleta), y cada pixel lleva el suyo: tinta y papel de
  brillo distinto en la misma celda, sin *color clash*. 0-7 hacen lo de
  siempre, con `BRIGHT` y `FLASH`.
- Mismo opcode que hoy: el Spectrum se queda en 0-7 (el manual no documenta
  mas). Hoy `INK 8` no hace nada en el motor (resto de la transparencia);
  en `zxv` pasaria a ser el negro brillante.
- Por dentro, el atributo de la sombra pasa a 16 bits (tinta, papel, flash);
  `GETATTR` sigue dando el byte del Spectrum (tinta y papel AND 7, brillo si
  alguno es 8-15).

### 11.3 Paleta y fundidos

- **`PALETTE n, r, g, b`**: el color n (0-15) de la tabla 0, componentes
  0-255 (se guardan en RGB565, 65.536 colores). Afecta a toda la pantalla al
  momento, texto incluido.
- **`FADEOUT frames`** (un operando, la forma CPC de MULTITARGET §9.2): toda
  la pantalla a negro por la paleta en `frames` frames; espera a acabar. La
  forma de 4 operandos sigue siendo el fundido por atributos del Spectrum.
- **`FADEIN frames`**: de negro a la paleta actual. Con la biblioteca
  `zxv_fade` del SDK.

### 11.4 Lo que se queda para despues

- **Modo 1** sigue eligiendose al compilar (`--zxv-mode 1`, y una clave del
  fichero de proyecto); un comando para cambiarlo en marcha, si hiciera falta.
- **Muestras** (`.wav`), **AYFX**, segundo AY y **doble pagina**: fase 6
  (§12).
- **Proyecto con target `zxv`**: hecho (§12).
- **`BORDER` 8-15**: hecho el 13 dic 2026 (`BORDER` 0-15; por encima, nada).

### 11.5 Como quedo

- **Compilador**: `PALETTE` y `FADEIN` son palabras nuevas del lexer;
  `FADEOUT varexpression` convive con la forma de cuatro constantes. Las tres
  emiten `POP_PALETTE`, `POP_FADEOUT_PAL` y `POP_FADEIN`, que estan en
  `CydcCodegen.ZXV_OPCODES` (bytes `0x01`, `0x03`, `0x05`). Para otro target,
  error justo despues del analisis (tambien con `--check`), con el fichero y
  la linea; el codegen lo vuelve a comprobar.
- **Runtime**: `zxv_op()` en `vm.c` despacha los bytes impares. El atributo
  pasa a `attr_t` de 16 bits: el byte del Spectrum mas `ATTR_INK_HI` y
  `ATTR_PAPER_HI` (tinta o papel 8-15). Asi los comandos de atributos del
  Spectrum siguen igual: `PUTATTR` con mascara quita el 8-15 de lo que cambia,
  el `FADEOUT` de cuatro valores baja los 3 bits bajos y `GETATTR` da el byte
  del Spectrum (8-15 cuentan como brillo).
- **Paleta** (`screen.c`): `s_user` (la de la aventura: la de siempre mas sus
  `PALETTE`), `s_pal` (la que debe verse: la de la aventura o la de la ultima
  PNG con paleta) y `s_faded`. Tras `FADEOUT n` la tabla se queda en negro
  aunque cambie `s_pal`, y `FADEIN` funde hacia `s_pal`. Un paso por tick de
  50 Hz, mezclando cada componente RGB565. No se usa `zxv_fade` del SDK: el
  arnes del PC no tiene sus registros.
- **Verificado**: en el arnes (pruebas `test_ink_paper_0_15`,
  `test_palette_and_fades`, `test_zxv_commands_elsewhere`) y en el emulador de
  ZX-V (rojo brillante y normal en la misma fila, el naranja de `PALETTE`, el
  fundido paso a paso: azul 119 -> 16 -> 0 y negro hasta `FADEIN`).
- **Documentado**: manual (seccion *Target ZX-V* y los tres comandos, en los
  dos idiomas), tutorial (capitulo *Tu aventura en ZX-V*), `VM.md` §13.1 y el
  resaltador.

## 12. Fase 6: sonido de ZX-V (hecho, 6 dic 2026)

- **`SAMPLE n`** y **`SAMPLE n, vol, pan`** (opcodes `0x07`, `0x09`): las
  `NNN.wav` de `-smp` (`cydc_zxv.read_wav`: PCM de 8 a 32 bits, a mono). Todas
  en PCM de 8 bits si caben en los 96 KB de la memoria de sonido; si no, todas
  en IMA ADPCM (bloques de 64 muestras en 36 bytes, spec §5.6, codificador
  propio en Python); si tampoco, error. Banco `smp` (indice: formato, ranuras,
  y por ranura desplazamiento, muestras y frecuencia) y `sm0`.. con los datos
  en trozos de 16 KB. El runtime los sube al arrancar con un bufer de 16 KB del
  fondo que devuelve despues (`pool_mark`/`pool_release`), define las
  ranuras y deja las muestras de un `.zxm` detras (`zxv_music_samples`).
  `SAMPLE` va por `zxv_music_smp_fx` en un canal que la cancion no use, de
  arriba abajo y por turno, a su altura (`zxv_smp_step`) y sin esperar. Una
  muestra que no existe se ignora, como `SFX` sin efectos.
- **`AYFX n`** (`0x0B`): el `.afb` de `-afb` tal cual (banco `afb`), con
  `zxv_music_sfx_bank` y los canales 3-5 (`zxv_music_sfx_channels(0x38)`): el
  segundo AY, sin quitar canales a la musica. Con WyzTracker, que no es de la
  biblioteca, los dos van a la misma cola con hora, cada uno en orden: un
  efecto puede sonar hasta un frame tarde.
- **`TRACK`**: la biblioteca se compila con PT3, TurboSound y `.zxm`
  (`ZXV_MUSIC_FORMATS=0x86`, `zxm.c`); el compilador toma `NNN.zxm` si no hay
  `NNN.pt3`.
- **Doble pagina**: fuera (decision de Sergio). La pagina 1 guarda el almacen
  de imagenes y parte de la cache, y `FADEOUT`/`FADEIN` ya cambian de escena
  sin que se vea el dibujo.
- **Verificado**: arnes (`test_sample_and_ayfx`, `TestSamples`: PCM, ADPCM y
  su error, WAV de 8 bits en estereo) y emulador de ZX-V: la muestra suena
  1 s a 440 Hz, el AYFX despues; con musica PT3, el audio es identico con y
  sin `AYFX` salvo mientras suena cada efecto.
- **TurboSound y `.zxm`, oidos** (13 dic 2026, en el emulador de ZX-V, sin
  modulos de esos formatos a mano): un TurboSound hecho con dos PT3 del SDK
  (los dos modulos seguidos y el pie `PT3!`/`PT3!`/`02TS`) da un audio que es
  exactamente la suma de sus dos modulos tocados por separado (correlacion
  1,000): suenan los dos AY. Un `.zxm` hecho con `zxv-music` de un MOD propio
  (una onda de 32 puntos en bucle y un ruido) toca su escala de C-2 a C-3
  (259-518 Hz) a su tempo, y un `SAMPLE` de 1000 Hz a la vez suena su segundo
  sin pisar las muestras del `.zxm` (estas van detras de las de `SAMPLE`,
  `zxv_music_samples`). Con TurboSound, un `AYFX` tapa un canal del segundo AY
  mientras suena (`overlay` de la biblioteca). En el PC (`test_zxv`) solo se
  comprueba el empaquetado (`test_zxm_and_turbosound_tracks`).
- **Proyecto con target `zxv`** (hecho, 6 dic 2026): `cyd_project.TARGETS`
  incluye `zxv`; claves `samples` (`SAMPLES`), `ayfx` (`AYFX.afb`) y
  `zxv_mode` (0 o 1), que `compiler_args` solo pasa con el target `zxv` (el
  compilador las rechaza en los demas); `--new` con `zxv` crea tambien
  `SAMPLES/`. `make_adventure.py` acepta `-smp`, `-afb` y `--zxv-mode`, que
  pisan las del proyecto. Los scripts `make_adv` conocen `zxv` (`.zxv`) y, con
  `RUN_EMULATOR=internal`, avisan de que ZEsarUX no lo ejecuta, como con MLD.
  La GUI tiene el target (tercera fila), las dos rutas y la casilla del modo
  1, activa solo con `zxv`; "Ejecutar" con el emulador interno avisa igual.
- **Lanzar el emulador de ZX-V** (13 dic 2026, ya publico): con "Interno"
  en la GUI y `RUN_EMULATOR=internal` en `make_adv`, el target `zxv` se abre
  en `zxv` (`zxv.exe` en Windows) con `--sd CARPETA_DE_SALIDA juego.zxv`: la
  carpeta de salida es la tarjeta, asi que lo carga con `LOAD` y las partidas
  se guardan alli. Se busca en `tools/zxv/`, en una carpeta `tools/ZX-V*/` o
  `tools/zxv*/` (el zip de la *release*, con o sin carpeta propia dentro),
  en Linux en el `tools/ZX-V-*.AppImage` mas reciente y en el `PATH`; en
  `make_adv`, tambien `ZXV_PATH`.

## 13. Sprites con hoja PNG (hecho, 13 dic 2026)

`sprites` y `sprites_px` con una hoja PNG (almacen nativo): el sprite copia
los pixeles de 4 bpp de la hoja (`img_pix_get`). Tapa todo pixel de la mascara
que no sea el color 0 y todo pixel del sprite que no sea 0 (como la tinta del
Spectrum, `(pantalla AND NOT mascara) OR sprite`); los tapados toman el del
sprite y el resto conserva el fondo. `sprXor` hace XOR de los indices de color;
`sprAttr` no hace nada. `sprites_px` desplaza las palabras de 4 bpp 4 bits por
pixel con acarreo a la siguiente columna (`spr_wrow`). Las celdas pintadas
quedan marcadas como nativas (`scr_word_set`). `sprSave`/`sprRestore` ya
guardaban las palabras de la VRAM y la marca nativa. Verificado en el arnes
(`test_sprites_from_a_png_sheet`) y en el emulador de ZX-V.

## 14. `BORDER` 0-15 y la ruta del emulador (hecho, 13 dic 2026)

- **`BORDER` 0-15**: el registro de borde de ZX-V es un indice de la paleta, asi
  que `border()` acepta 0-15 (por encima, nada, como por encima de 7 en el
  Spectrum). Los fundidos de paleta tambien lo funden. El arnes deja el borde en
  `OUT.ppm.border` (`test_border_0_15`).
- **Ruta del emulador en la GUI**: "Emulador de ZX-V" en "Este ordenador" (clave
  global `zxv_emulator`). Si se da, se usa ese; si no existe, la GUI lo dice y no
  lanza nada; vacio, se busca como antes (`tools/`, `PATH`).

## 15. Sprites en modo 1 (verificado, 13 dic 2026)

Las rutinas de `natives.c` usan la geometria del modo (`SCR_COLS`, `SCR_ROWS`,
`SCR_W`, `SCR_H`), asi que en modo 1 cubren los 64x48 caracteres y recortan en
sus bordes. Verificado:

- **Oraculo contra el modo 0** (ya comprobado contra el Spectrum): 6 programas
  aleatorios de 70 operaciones (3 de `sprites`, 3 de `sprites_px`) que caben
  enteros en 256x192 dan en modo 1 la misma esquina de 256x192, pixel a pixel, y
  las mismas variables.
- **Lo propio del modo 1** (`test_sprites_in_mode_1`): un sprite en la celda
  (50, 40) con sus colores, otro desplazado 3 pixeles en la ultima columna y las
  ultimas 4 lineas (recortado), y `sprSave`/`sprDraw`/`sprRestore` en esa esquina.
- **En el emulador de ZX-V**: personajes al pixel por toda la pantalla y una
  pelota recortada en la esquina inferior derecha.

Observacion de paso (no es de los sprites), ya arreglada: en modo 1, `DISPLAY`
de una `.scr` (o de una PNG mas estrecha que la pantalla) copiaba el ancho entero
del almacen, asi que las columnas que la imagen no ocupa quedaban en negro. Ahora
`DISPLAY` pinta solo las columnas de la imagen (`s_img_cols`): 32 en una `.scr` y,
en una PNG, su ancho en celdas, que el compilador pone en el byte 7 de su
cabecera (antes reservado: un 0, como en los `.zxv` de antes, es el ancho entero).
En modo 0 una `.scr` ocupa todo el ancho: el Spectrum no cambia
(`test_display_covers_only_the_picture`).
