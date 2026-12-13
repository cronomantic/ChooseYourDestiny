# Manual de Choose Your Destiny

![logo](assets/cydlogo_2_small.png)

El programa es un compilador e intérprete para ejecutar historias de tipo "Escoge tu propia aventura" o aventuras por opciones y librojuegos, para el Spectrum 48, 128, +2 y +3.

Consiste en una máquina virtual que va interpretando comandos que se encuentra durante el texto para realizar las distintas acciones interactivas y un compilador que se encarga de traducir la aventura desde un lenguaje similar a BASIC, con el que se escribe el guion de la aventura, a un fichero interpretable por el motor.

Además, también puede mostrar imágenes comprimidas y almacenadas en el mismo disco, así como efectos de sonido basados en BeepFx de Shiru, melodías tipo PT3 creadas con Vortex Tracker o melodías creadas con WyzTracker 2.0.

- [Manual de Choose Your Destiny](#manual-de-choose-your-destiny)
  - [Requerimientos e instalación](#requerimientos-e-instalación)
    - [Instalación en Windows](#instalación-en-windows)
    - [Instalación en Linux, BSDs y compatibles](#instalación-en-linux-bsds-y-compatibles)
  - [CYDC (compilador)](#cydc-compilador)
  - [CYD Character Set Converter](#cyd-character-set-converter)
  - [Sintaxis básica](#sintaxis-básica)
    - [Modo estricto de dos puntos](#modo-estricto-de-dos-puntos)
    - [Directiva INCLUDE (proyectos multifichero)](#directiva-include-proyectos-multifichero)
  - [Librerías incluidas](#librerías-incluidas)
    - [`math16_32.cyd` — aritmética de 16 y 32 bits](#math16_32cyd--aritmética-de-16-y-32-bits)
    - [`strings.cyd` — cadenas de texto](#stringscyd--cadenas-de-texto)
    - [`sprites.cyd` — sprites con máscara](#spritescyd--sprites-con-máscara)
    - [`sprites_px.cyd` — sprites con X al píxel](#sprites_pxcyd--sprites-con-x-al-píxel)
  - [Target ZX-V](#target-zx-v)
  - [Target web](#target-web)
  - [Rutinas nativas (IMPORT / CALL)](#rutinas-nativas-import--call)
    - [Cómo escribir la rutina](#cómo-escribir-la-rutina)
    - [Ejemplo](#ejemplo)
    - [Escribir la rutina en el propio guion (`ASM … ENDASM`)](#escribir-la-rutina-en-el-propio-guion-asm--endasm)
    - [Bloques con varias entradas (`EXPORTS`)](#bloques-con-varias-entradas-exports)
    - [Acceder a los datos del motor](#acceder-a-los-datos-del-motor)
      - [Arrays](#arrays)
    - [Llamar a otra rutina nativa (`USES` + `CYD_CALL`)](#llamar-a-otra-rutina-nativa-uses--cyd_call)
    - [Llamar a servicios del motor (`CYD_SYSCALL`)](#llamar-a-servicios-del-motor-cyd_syscall)
    - [Rutinas no usadas](#rutinas-no-usadas)
    - [Targets soportados](#targets-soportados)
  - [Variables y expresiones numéricas](#variables-y-expresiones-numéricas)
  - [Control de flujo y expresiones condicionales](#control-de-flujo-y-expresiones-condicionales)
  - [Asignaciones e indirección](#asignaciones-e-indirección)
  - [Constantes](#constantes)
  - [Arrays o "secuencias"](#arrays-o-secuencias)
  - [Datos inmutables (`DATA` / `READ` / `RESTORE` / `DATAEND()`)](#datos-inmutables-data--read--restore--dataend)
  - [Constantes anchas (`WORD` / `DWORD` / cadenas)](#constantes-anchas-word--dword--cadenas)
  - [Literales cómodos (carácter, rangos, repetición)](#literales-cómodos-carácter-rangos-repetición)
  - [Listado de comandos](#listado-de-comandos)
    - [INCLUDE "ruta/al/archivo.cyd"](#include-rutaalarchivocyd)
    - [LABEL ID](#label-id)
    - [#ID](#id)
    - [DECLARE expression AS ID](#declare-expression-as-id)
    - [CONST ID = expression](#const-id--expression)
    - [DIM ID(expression)](#dim-idexpression)
    - [DIM ID(expression) = {expression, expression...}](#dim-idexpression--expression-expression)
    - [DATA expression, expression...](#data-expression-expression)
    - [READ varID](#read-varid)
    - [READ \[varID\]](#read-varid-1)
    - [RESTORE](#restore)
    - [RESTORE ID](#restore-id)
    - [DATAEND()](#dataend)
    - [GOTO ID](#goto-id)
    - [GOSUB ID](#gosub-id)
    - [RETURN](#return)
    - [IF condexpression THEN ... ENDIF](#if-condexpression-then--endif)
    - [IF condexpression THEN ... ELSE ... ENDIF](#if-condexpression-then--else--endif)
    - [IF condexpression1 THEN ... ELSEIF condexpression2 THEN ... ELSE ... ENDIF](#if-condexpression1-then--elseif-condexpression2-then--else--endif)
    - [WHILE (condexpression) ... WEND](#while-condexpression--wend)
    - [DO ... UNTIL (condexpression)](#do--until-condexpression)
    - [SELECT varexpression ... CASE valor\[,valor...\] ... \[CASE ELSE ...\] ENDSELECT](#select-varexpression--case-valorvalor--case-else--endselect)
    - [ENUM \[nombre\] { A, B=valor, C, ... }](#enum-nombre--a-bvalor-c--)
    - [SWAP varID, varID](#swap-varid-varid)
    - [FOR varID = varexpression TO varexpression \[STEP expression\] ... NEXT \[varID\]](#for-varid--varexpression-to-varexpression-step-expression--next-varid)
    - [SET varID TO varexpression](#set-varid-to-varexpression)
    - [SET varID TO WORD expression / DWORD expression / "cadena"](#set-varid-to-word-expression--dword-expression--cadena)
    - [SET \[varID\] TO varexpression](#set-varid-to-varexpression-1)
    - [SET varID TO {varexpression1, varexpression2,...}](#set-varid-to-varexpression1-varexpression2)
    - [SET \[varID\] TO {varexpression1, varexpression2,...}](#set-varid-to-varexpression1-varexpression2-1)
    - [LET varID = varexpression](#let-varid--varexpression)
    - [LET \[varID\] = varexpression](#let-varid--varexpression-1)
    - [LET varID = {varexpression1, varexpression2,...}](#let-varid--varexpression1-varexpression2)
    - [LET \[varID\] = {varexpression1, varexpression2,...}](#let-varid--varexpression1-varexpression2-1)
    - [LET varID += varexpression](#let-varid--varexpression-2)
    - [LET \[varID\] += varexpression](#let-varid--varexpression-3)
    - [LET arrayID(varexpression) += varexpression](#let-arrayidvarexpression--varexpression)
    - [LET varID -= varexpression](#let-varid---varexpression)
    - [LET \[varID\] -= varexpression](#let-varid---varexpression-1)
    - [LET arrayID(varexpression) -= varexpression](#let-arrayidvarexpression---varexpression)
    - [END](#end)
    - [CLEAR](#clear)
    - [CENTER](#center)
    - [WAITKEY](#waitkey)
    - [OPTION GOTO ID](#option-goto-id)
    - [OPTION GOSUB ID](#option-gosub-id)
    - [OPTION VALUE(varexpression) GOTO ID](#option-valuevarexpression-goto-id)
    - [OPTION VALUE(varexpression) GOSUB ID](#option-valuevarexpression-gosub-id)
    - [CHOOSE](#choose)
    - [CHOOSE IF WAIT expression THEN GOTO ID](#choose-if-wait-expression-then-goto-id)
    - [CHOOSE IF WAIT expression THEN GOSUB ID](#choose-if-wait-expression-then-gosub-id)
    - [CHOOSE IF CHANGED THEN GOSUB ID](#choose-if-changed-then-gosub-id)
    - [OPTIONSEL()](#optionsel)
    - [NUMOPTIONS()](#numoptions)
    - [OPTIONVAL()](#optionval)
    - [CLEAROPTIONS](#clearoptions)
    - [MENUCONFIG varexpression, varexpression, varexpression, varexpression](#menuconfig-varexpression-varexpression-varexpression-varexpression)
    - [MENUCONFIG varexpression, varexpression, varexpression](#menuconfig-varexpression-varexpression-varexpression)
    - [MENUCONFIG varexpression, varexpression](#menuconfig-varexpression-varexpression)
    - [MENUKEY varexpression, varexpression](#menukey-varexpression-varexpression)
    - [MENUJOY varexpression](#menujoy-varexpression)
    - [CHAR varexpression](#char-varexpression)
    - [REPCHAR expression, expression](#repchar-expression-expression)
    - [TAB expression](#tab-expression)
    - [PRINT varexpression](#print-varexpression)
    - [PAGEPAUSE expression](#pagepause-expression)
    - [INK varexpression](#ink-varexpression)
    - [PAPER varexpression](#paper-varexpression)
    - [BORDER varexpression](#border-varexpression)
    - [BRIGHT varexpression](#bright-varexpression)
    - [FLASH varexpression](#flash-varexpression)
    - [NEWLINE expression](#newline-expression)
    - [NEWLINE](#newline)
    - [BACKSPACE expression](#backspace-expression)
    - [BACKSPACE](#backspace)
    - [SFX varexpression](#sfx-varexpression)
    - [SAMPLE varexpression](#sample-varexpression)
    - [SAMPLE varexpression, varexpression, varexpression](#sample-varexpression-varexpression-varexpression)
    - [AYFX varexpression](#ayfx-varexpression)
    - [PICTURE varexpression](#picture-varexpression)
    - [DISPLAY varexpression](#display-varexpression)
    - [BLIT varexpression, varexpression, varexpression, varexpression AT varexpression, varexpression](#blit-varexpression-varexpression-varexpression-varexpression-at-varexpression-varexpression)
    - [WAIT expression](#wait-expression)
    - [PAUSE expression](#pause-expression)
    - [TYPERATE expression](#typerate-expression)
    - [MARGINS expression, expression, expression, expression](#margins-expression-expression-expression-expression)
    - [FADEOUT expression, expression, expression, expression](#fadeout-expression-expression-expression-expression)
    - [FADEOUT varexpression](#fadeout-varexpression)
    - [FADEIN varexpression](#fadein-varexpression)
    - [PALETTE varexpression, varexpression, varexpression, varexpression](#palette-varexpression-varexpression-varexpression-varexpression)
    - [AT varexpression, varexpression](#at-varexpression-varexpression)
    - [FILLATTR varexpression, varexpression, varexpression, varexpression, varexpression](#fillattr-varexpression-varexpression-varexpression-varexpression-varexpression)
    - [PUTATTR varexpression, varexpression AT varexpression, varexpression](#putattr-varexpression-varexpression-at-varexpression-varexpression)
    - [PUTATTR varexpression AT varexpression, varexpression](#putattr-varexpression-at-varexpression-varexpression)
    - [GETATTR (varexpression, varexpression)](#getattr-varexpression-varexpression)
    - [ATTRVAL (expression COMMA expression COMMA expression COMMA expression)](#attrval-expression-comma-expression-comma-expression-comma-expression)
    - [ATTRMASK (expression COMMA expression COMMA expression COMMA expression)](#attrmask-expression-comma-expression-comma-expression-comma-expression)
    - [RANDOM(expression)](#randomexpression)
    - [RANDOM()](#random)
    - [RANDOM(expression, expression)](#randomexpression-expression)
    - [INKEY(expression)](#inkeyexpression)
    - [INKEY()](#inkey)
    - [KEMPSTON()](#kempston)
    - [MIN(varexpression,varexpression)](#minvarexpressionvarexpression)
    - [MAX(varexpression,varexpression)](#maxvarexpressionvarexpression)
    - [YPOS()](#ypos)
    - [XPOS()](#xpos)
    - [WINDOW expression](#window-expression)
    - [CHARSET expression](#charset-expression)
    - [RANDOMIZE expression](#randomize-expression)
    - [RANDOMIZE](#randomize)
    - [TRACK varexpression](#track-varexpression)
    - [PLAY varexpression](#play-varexpression)
    - [LOOP varexpression](#loop-varexpression)
    - [RAMSAVE varID, expression](#ramsave-varid-expression)
    - [RAMSAVE varID](#ramsave-varid)
    - [RAMSAVE](#ramsave)
    - [RAMLOAD varID, expression](#ramload-varid-expression)
    - [RAMLOAD varID](#ramload-varid)
    - [RAMLOAD](#ramload)
    - [SAVE varexpression, varId, expression](#save-varexpression-varid-expression)
    - [SAVE varexpression, varId](#save-varexpression-varid)
    - [SAVE varexpression](#save-varexpression)
    - [LOAD varexpression](#load-varexpression)
    - [SAVERESULT()](#saveresult)
    - [ISDISK()](#isdisk)
    - [LASTPOS(ID)](#lastposid)
  - [Imágenes](#imágenes)
  - [Efectos de sonido](#efectos-de-sonido)
  - [Melodías Vortex Tracker](#melodías-vortex-tracker)
  - [Melodías WyzTracker](#melodías-wyztracker)
  - [Cómo generar una aventura](#cómo-generar-una-aventura)
    - [Proyectos](#proyectos)
      - [`cyd_project.ini`](#cyd_projectini)
    - [make\_adventure.py (helper CLI)](#make_adventurepy-helper-cli)
    - [Windows](#windows)
    - [Compilador GUI (make\_adventure\_gui)](#compilador-gui-make_adventure_gui)
    - [Linux, BSDs](#linux-bsds)
    - [Migrar un juego de una versión anterior](#migrar-un-juego-de-una-versión-anterior)
  - [Ejemplos](#ejemplos)
    - [Ejemplos básicos](#ejemplos-básicos)
      - [`examples\test` - Introducción al motor](#examplestest---introducción-al-motor)
      - [`examples\multicolumn_menu` - Menús en múltiples columnas](#examplesmulticolumn_menu---menús-en-múltiples-columnas)
      - [`examples\guess_the_number` - Juego de adivinanzas](#examplesguess_the_number---juego-de-adivinanzas)
      - [`examples\input_test` - Entrada de teclado y arrays](#examplesinput_test---entrada-de-teclado-y-arrays)
      - [`examples\menu_keys` - Teclas y joystick de los menús](#examplesmenu_keys---teclas-y-joystick-de-los-menús)
      - [`examples\math_library` - Aritmética de 16/32 bits](#examplesmath_library---aritmética-de-1632-bits)
      - [`examples\strings_library` - Cadenas de texto](#examplesstrings_library---cadenas-de-texto)
      - [`examples\windows` - Ventanas múltiples](#exampleswindows---ventanas-múltiples)
    - [Ejemplos de nivel intermedio](#ejemplos-de-nivel-intermedio)
      - [`examples\ETPA_ejemplo` - Libro "Elige tu propia aventura"](#examplesetpa_ejemplo---libro-elige-tu-propia-aventura)
      - [`examples\include_demo` - Organización multifichero](#examplesinclude_demo---organización-multifichero)
      - [`examples\import_demo` - Rutinas nativas (IMPORT / CALL)](#examplesimport_demo---rutinas-nativas-import--call)
      - [`examples\inline_asm` - Ensamblador inline (ASM / EXPORTS / USES / CYD\_CALL)](#examplesinline_asm---ensamblador-inline-asm--exports--uses--cyd_call)
    - [Ejemplos avanzados de gráficos](#ejemplos-avanzados-de-gráficos)
      - [`examples\blit` - Introducción a BLIT](#examplesblit---introducción-a-blit)
      - [`examples\blit_island` - Gráficos avanzados](#examplesblit_island---gráficos-avanzados)
      - [`examples\sprites` - Sprites con máscara](#examplessprites---sprites-con-máscara)
      - [`examples\sprites_px` - Sprites con X al píxel](#examplessprites_px---sprites-con-x-al-píxel)
      - [`examples\Rocky_Horror_Show` - Animación de personajes](#examplesrocky_horror_show---animación-de-personajes)
      - [`examples\CYD_presents` - Efectos visuales complejos](#examplescyd_presents---efectos-visuales-complejos)
      - [`examples\Golden_Axe_select_character` - Selección dinámica con colores](#examplesgolden_axe_select_character---selección-dinámica-con-colores)
    - [Ejemplos de proyectos completos](#ejemplos-de-proyectos-completos)
      - [`examples\SCUMM_16` - Interfaz tipo SCUMM/LucasArts](#examplesscumm_16---interfaz-tipo-scummlucasarts)
      - [`examples\Delerict` - Aventura completa con motor propio](#examplesdelerict---aventura-completa-con-motor-propio)
    - [Ejemplo para ZX-V](#ejemplo-para-zx-v)
      - [`examples\zxv_demo` - Lo que añade ZX-V](#exampleszxv_demo---lo-que-añade-zx-v)
    - [Cómo usar los ejemplos](#cómo-usar-los-ejemplos)
  - [Juego de caracteres](#juego-de-caracteres)
  - [Códigos de error](#códigos-de-error)
  - [Herramientas externas](#herramientas-externas)
    - [CYD Studio](#cyd-studio)
    - [CYD Player](#cyd-player)
    - [ZX Story Flow](#zx-story-flow)
  - [Referencias y agradecimientos](#referencias-y-agradecimientos)
  - [Licencias](#licencias)

---

## Requerimientos e instalación

Estos son los requerimientos externos de la herramienta:

- [Python 3.11 o superior](https://www.python.org/)
- [SjASMPlus 1.20.3 o superior](http://z00m128.github.io/sjasmplus/documentation.html)
- Descompresor de ficheros ZIP

Si se actualiza una versión más antigua, es recomendable NO sobrescribirla: renombra el directorio de la versión antigua y descomprime la nueva. No hace falta copiar tus juegos, porque cada uno es un [proyecto](#proyectos) en su propia carpeta. Si tu juego se hizo con la versión 1.6.6 o anterior, en la carpeta de CYD, consulta [Migrar un juego de una versión anterior](#migrar-un-juego-de-una-versión-anterior).

Estas son las instrucciones más detalladas para cada sistema operativo:

### Instalación en Windows

La instalación es sencilla, simplemente descomprimir el fichero ZIP correspondiente descargado de la sección [Releases](https://github.com/cronomantic/ChooseYourDestiny/releases) del repositorio. En este caso, está todo incluido en el paquete. Se requiere Windows 10 o superior, versión de 64 bits (32 bits no soportados).

### Instalación en Linux, BSDs y compatibles

Para estos sistemas, los requerimientos son:

- GNU/Linux / Unix / macOS / BSD con shell compatible con BASH.
- Python 3.11 o superior
- Todos los programas comunes del sistema (grep, cat, etc.).
- Todos los programas requeridos para compilar programas C en el sistema (libc, libstdc++, g++, GNU make, etc.).
- Autotools (autoconf, automake, aclocals...).
- wget
- git

Estos requerimientos son necesarios para compilar `SjASMPlus`. No existe distribución en binario de esta herramienta para sistemas compatibles UNIX, con lo que se requiere compilarla directamente.

Debido a la heterodoxa naturaleza de las diferentes distribuciones, me resulta imposible dar instrucciones detalladas para instalar los requerimientos en cada caso en particular, con lo que se requieren conocimientos por parte del usuario para ello.

Lo primero que hay que hacer es clonar el repositorio del motor en cualquier lugar que creas conveniente y de forma recursiva para bajarse las dependencias:

```bash
git clone --recursive https://github.com/cronomantic/ChooseYourDestiny.git
cd ChooseYourDestiny
```

Ahora se puede proceder a compilar **SjASMPlus** con los siguientes comandos:

```bash
cd external/sjasmplus
make clean
make
cd ..
```

Y con esto ya tenemos preparadas las dependencias. Como último paso, debemos poner el script de compilación como ejecutable:

```bash
cd ../..
chmod a+x make_adv.sh
```

Y con esto ya podrías usar la herramienta en Linux.

## CYDC (compilador)

Este programa es el compilador que traduce el texto de la aventura a un fichero TAP o DSK. Además de compilar la aventura en un fichero interpretable por el motor, realiza una búsqueda de las mejores abreviaturas para reducir el tamaño del texto.

```batch
cydc_cli.py [-h] [-l MIN_LENGTH] [-L MAX_LENGTH] [-s SUPERSET_LIMIT]
              [-T EXPORT-TOKENS_FILE] [-t IMPORT-TOKENS-FILE] [-C EXPORT-CHARSET]
              [-c IMPORT-CHARSET] [-S] [-n NAME] [-img IMAGES_PATH] [-trk TRACKS_PATH]
              [-sfx SFX_ASM_FILE] [-scr LOAD_SCR_FILE] [-v] [-V] [-trim] [-dce] [-code]
              [--project-root FOLDER] [-I FOLDER] [--lib-path FOLDER] [--import-path FOLDER]
              [--no-strict-colons] [--max-errors MAX_ERRORS] [--check] [--no-warn-unused]
              [--no-warn-gosub] [--no-warn-shared-vars] [--debug-stack] [--debug-errors] [--keep-temp]
              [--token-format {auto,flat,nested}]
              [-pause PAUSE_AFTER_LOAD] [-wyz] [-il NUM_IMAGE_LINES] [-720] [-autoboot]
              [--zxv-mode {0,1}] [-smp SAMPLES_PATH] [-afb AFB_FILE]
              {48k,128k,plus3,mld,mld128,esxdos,zxv,web} input.cyd [SJASMPLUS_PATH] [OUTPUT_PATH]
```

- **\-h**: Muestra la ayuda
- **\-l MIN_LENGTH**: La longitud mínima de las abreviaturas a buscar (por defecto, 3).
- **\-L MAX_LENGTH**: La longitud máxima de las abreviaturas a buscar (por defecto, 30).
- **\-s SUPERSET_LIMIT**: Límite para el superconjunto de la heurística de la búsqueda (por defecto, 100).
- **\-T EXPORT-TOKENS_FILE**: Exportar al fichero JSON indicado por el parámetro las abreviaturas encontradas.
- **\-t IMPORT-TOKENS-FILE**: Importar abreviaturas desde el fichero indicado y obviar la búsqueda de las mismas.
- **\-\-token-format {auto,flat,nested}**: Formato de las abreviaturas. Con `nested` (anidadas) una abreviatura puede contener otras, lo que suele comprimir los textos entre un 5 y un 10 % más en aventuras con bastante texto; el intérprete se genera entonces con otro descompresor, que ocupa lo mismo que el habitual. Con `auto` (por defecto) el compilador prueba los dos formatos y se queda con el que ocupe menos, así que con poco texto sigue usando el formato simple (`flat`) y el resultado es idéntico al de antes. Un fichero exportado con `-T` conserva el formato con el que se generó, y al importarlo con `-t` se usa ese mismo formato.
- **\-C EXPORT-CHARSET**: Exporta el juego de caracteres 6x8 usado por defecto en formato JSON.
- **\-c IMPORT-CHARSET**: Importa en formato JSON el juego de caracteres a emplear.
- **\-S**: Si un fragmento de texto comprimido no cabe en un banco, se divide en dos entre el banco actual y el siguiente con esta opción activada. Si no, el fragmento pasa al banco siguiente.
- **\-n NAME**: Nombre a usar para el fichero de salida (nombre para el fichero TAP o DSK), si no se define será el mismo que el fichero de entrada.
- **\-scr LOAD_SCR_FILE**: Ruta hacia un fichero SCR con la pantalla de carga a usar.
- **\-img IMAGES_PATH**: Ruta al directorio con las imágenes de la aventura.
- **\-trk TRACKS_PATH**: Ruta al directorio con los ficheros PT3 de música AY o ficheros de WyzTracker.
- **\-sfx SFX_ASM_FILE**: Ruta a un fichero ensamblador generado por BeepFx.
- **\-\-project-root CARPETA**: Carpeta raíz del proyecto (por defecto, la del guion). Un `INCLUDE` que no está junto a su fichero se busca aquí (ver *Directiva INCLUDE*).
- **\-I CARPETA**, **\-\-include-path CARPETA**: Otra carpeta donde busca `INCLUDE`, después de la raíz del proyecto. Se puede repetir.
- **\-\-lib-path CARPETA**: Una carpeta donde busca `INCLUDE LIB`, antes de la `lib/` incluida. Se puede repetir.
- **\-\-import-path CARPETA**: Otra carpeta donde busca `IMPORT`, después de la del guion. Se puede repetir.
- **\-v**: Modo verboso, da más información del proceso.
- **\-V**: Indica la versión del programa.
- **\-trim**: Elimina el código de aquellos comandos que no se usen en la aventura para reducir el tamaño del intérprete.
- **\-dce**: Elimina el bytecode que nunca puede alcanzarse (por ejemplo, rutinas de una librería que incluyes pero no llamas). La alcanzabilidad sigue tanto los saltos como la ejecución secuencial (fall-through), así que no se quita nada que pudiera ejecutarse. Especialmente útil con las librerías incluidas.
- **\-code**: Muestra el bytecode generado.
- **\-\-no-strict-colons**: Permite sintaxis antigua sin separadores `:` entre sentencias en una misma línea.
- **\-\-max-errors MAX_ERRORS**: Máximo de errores de parser/preprocesador de los que se informa antes de detenerse (por defecto 20).
- **\-\-check**: Solo comprueba si el script tiene errores (de sintaxis, de símbolos y los del generador de código, como un `RESTORE` sin `DATA` detrás), sin ensamblarlo ni generar ficheros, así que no hacen falta `SJASMPLUS_PATH` ni `OUTPUT_PATH`. Es mucho más rápido que compilar, porque no busca abreviaturas. Termina con código 0 si no hay errores y 1 si los hay. No comprueba si la aventura cabe en memoria ni si existen las imágenes o la música.
- **\-\-no-warn-unused**: No avisa de las etiquetas, variables y arrays de datos declarados que no se usan nunca. Estos avisos (`WARNING [PARSER]`) no detienen la compilación. Solo se dan para los ficheros que están dentro de la carpeta del proyecto, y nunca para las carpetas de librerías (la `lib/` incluida y las de `--lib-path`), así que una librería no avisa de las rutinas que no llamas. De las constantes no se avisa, porque es normal no usarlas todas (por ejemplo, las de un `ENUM`).
- **\-\-no-warn-gosub**: No avisa de los problemas con `GOSUB` y `RETURN` que el compilador encuentra al analizar el flujo del programa (ver [GOSUB ID](#gosub-id)): un `RETURN` al que se puede llegar sin ningún `GOSUB` pendiente y una subrutina que puede terminar sin `RETURN`, siguiendo por el código principal. Estos avisos (`WARNING [CODEGEN]`) no detienen la compilación.
- **\-\-no-warn-shared-vars**: No avisa de las variables que un fichero declara y otro fichero usa con otro nombre, por su número (`SET 205 TO ...`) o desde otra variable (`SET v TO {...}` pasándose de `v`). Es la forma de pisar sin darse cuenta las variables de una librería, como las 200..211 de `sprites.cyd`. Reutilizar una variable con varios nombres dentro de un mismo fichero no avisa, ni usarla por su nombre desde cualquier fichero. Estos avisos (`WARNING [CODEGEN]`) no detienen la compilación.
- **\-\-debug-stack**: Para depurar. El intérprete comprueba la pila de `GOSUB` al ejecutarse: un `RETURN` sin `GOSUB` pendiente da el error de sistema 9, y un `GOSUB` que llenaría la pila, el 10, en lugar de colgar o reiniciar el Spectrum. Añade unos 30 bytes al intérprete y un poco de trabajo a cada `GOSUB` y `RETURN`, así que conviene quitarlo en la versión final.
- **\-\-keep-temp**: Conserva los ficheros intermedios de la compilación (`cyd.asm`, `cyd.sym`, el listado con `-v`, y el `DISK` y el `.BIN` de +3) en la carpeta `cyd_tmp` de la carpeta de salida. Sin ella, en la carpeta de salida solo queda lo que entrega la compilación (el `.tap`, el `.DSK`, el `.MLD` o los ficheros de la SD de esxDOS), y `cyd_tmp` se borra cuando la compilación termina bien; si falla, `cyd_tmp` se queda y el compilador dice dónde está.
- **\-\-debug-errors**: Para depurar. Cuando se produce un error de sistema, el mensaje dice también en qué instrucción, y el compilador escribe junto al juego un fichero `.map` que lo traduce a fichero y línea (ver [Códigos de error](#códigos-de-error)). Sin esta opción el intérprete no cambia; con ella, las instrucciones que no pueden fallar van igual de rápido, así que conviene quitarla solo por los bytes.
- **\-pause**: Número de segundos de pausa después de finalizar el proceso de carga, se puede cancelar con cualquier pulsación de tecla.
- **\-wyz**: Usar música de tipo WyzTracker, en lugar de Vortex Tracker.
- **\-il NUM_IMAGE_LINES**: Número de líneas que se emplearán en los ficheros de imagen (por defecto, 192).
- **\-720**: En caso de usar el formato +3, se usará una imagen de disco de 720 KB en lugar del tamaño estándar de 180 KB.
- **\-\-zxv-mode {0,1}**: [zxv, web] Modo de pantalla de ZX-V: 0, 256x192 con 32x24 caracteres (por defecto); 1, 512x384 con 64x48 caracteres (ver [Target ZX-V](#target-zx-v)).
- **\-smp SAMPLES_PATH**: [zxv, web] Carpeta con las muestras de `SAMPLE`: ficheros `NNN.wav` (de `000.wav` a `255.wav`).
- **\-afb AFB_FILE**: [zxv, web] Banco de efectos AYFX (`.afb`) de `AYFX`.
- **\-autoboot**, **\-\-autoboot**: [esxdos] Generar también `AUTOBOOT.BAS` + `ESXDOS.CFG` para que el juego arranque directamente desde la tarjeta SD (ver la nota sobre esxDOS más abajo).

-**{48k,128k,plus3,mld,mld128,esxdos,zxv,web}**: Modelo de Spectrum (o máquina) a emplear:
  -- **48k**: Versión para cinta en formato TAP, no incluye el reproductor de PT3 ni WyzTracker y se carga todo de una vez. Depende del tamaño de la memoria disponible.
  -- **128k**: Versión para cinta en formato TAP, se carga todo de una vez en los bancos de memoria y depende del tamaño de la memoria disponible.
  -- **plus3**: Esta versión generará un fichero DSK para ejecutarlo en Spectrum +3. Los recursos se cargan dinámicamente según se necesiten y depende del tamaño en disco.
  -- **mld** (EXPERIMENTAL): Genera un fichero `.MLD` para cartucho **Dandanator Mini** en modo 48K. El texto, las imágenes y el bytecode se leen directamente desde los slots del cartucho (no usa bancos de RAM ni reproduce música), y aprovecha varios slots Dandanator (hasta ~256 KB de contenido). Usa el sistema de guardado del cartucho.
  -- **mld128** (EXPERIMENTAL): Genera un fichero `.MLD` para **Dandanator Mini** orientado a Spectrum 128K. Como el resto (texto/imágenes/bytecode) se lee desde los slots del cartucho, los bancos de RAM se reservan para lo que debe estar en RAM: la **música** (PT3/WyzTracker, que se reproduce desde RAM) y los **arrays `DIM`** (que deben ser escribibles; se reparten en bancos RAM dedicados que nunca colisionan con la música). Aprovecha muchos slots Dandanator (hasta ~480 KB de contenido). Limitación conocida: si la música, los arrays y el contenido fuerzan a usar todos los bancos de RAM, la compilación aborta con un error claro.
  -- **esxdos**: Versión para interfaces **divMMC/divIDE con tarjeta SD** (esxDOS), orientada a Spectrum 128K. Funciona como el `plus3` (recursos cargados dinámicamente por demanda desde ficheros), pero accediendo a la SD mediante la API de esxDOS (`RST $08`) en lugar del disco +3. A diferencia del resto de targets, **no produce un único fichero**, sino varios ficheros que hay que copiar a la SD (ver la nota más abajo). Incluye la opción `-autoboot`.
  -- **zxv**: Genera un fichero `.zxv` para **ZX-V**, una máquina RISC-V con un motor reescrito en C que ejecuta el mismo guion. Ver [Target ZX-V](#target-zx-v).
  -- **web**: Genera una página web, un fichero `.html` con el motor reescrito en JavaScript: lo de ZX-V, en un navegador. Ver [Target web](#target-web).

- **input.cyd**: Fichero de entrada con el guion de la aventura.
- **SJASMPLUS_PATH**: Ruta al ejecutable de SjASMPlus.
- **OUTPUT_PATH**: Ruta donde se depositarán los ficheros de salida.

> **Nota sobre Dandanator (mld/mld128).** El compilador genera un fichero `.MLD`,
> que es el juego, pero **no es directamente cargable**: hay que empaquetarlo en una
> **ROM de cartucho Dandanator Mini de 512 KB**. Para ello se usa la utilidad
> `mld2rom.py` incluida (Python puro; el firmware y el menú van incorporados, no
> hace falta ninguna ROM base externa):
>
> ```bash
> python mld2rom.py -o mi_juego.rom -a mi_juego.MLD
> ```
>
> El parámetro `-a` activa el autoarranque (lanza el juego sin pasar por el menú).
> La ROM resultante se puede grabar en un Dandanator Mini real o cargar en un
> emulador que lo soporte (p. ej. **EsPectrum**, o **ZEsarUX** con
> `--enable-dandanator --dandanator-rom mi_juego.rom`). La ROM generada es byte a
> byte idéntica a la de la herramienta oficial
> [dandanator-mini](https://github.com/cronomantic/dandanator-mini).
>
> Como alternativa a la línea de comandos, la distribución incluye una utilidad
> gráfica independiente, **`mld2rom_gui.py`** (lanzadores `mld2rom_gui.cmd` /
> `mld2rom_gui.sh`), para crear la ROM con más opciones: nombre del juego, fuente
> del menú, gráfico de fondo, los textos del menú, autoarranque y efecto de borde.

> **Nota sobre esxDOS (ficheros de salida y su ubicación en la SD).** A diferencia
> del resto de targets, el target `esxdos` **no genera un único fichero**, sino un
> conjunto de ficheros en `OUTPUT_PATH` que hay que copiar a la tarjeta SD:
>
> - **`NOMBRE.tap`** — cargador de arranque (un programa BASIC). Es lo que se lanza.
> - **`NOMBRE.DAT`** — datos residentes del juego (intérprete + texto/bytecode + música
>   WyzTracker si la hay). El cargador lo abre por su nombre.
> - **`NNN.CSC`** — uno por cada imagen (streaming); **`NNN.BIN`** — uno por cada pista
>   de música Vortex (PT3, streaming). Solo se generan si la aventura usa imágenes/música.
>
> Como el cargador y el motor abren estos ficheros **por nombre relativo al directorio
> actual**, todos (`NOMBRE.tap`, `NOMBRE.DAT`, `NNN.CSC`, `NNN.BIN`) deben estar **en la
> misma carpeta de la SD**. Para jugar: pulsar NMI y seleccionar `NOMBRE.tap` en el
> navegador de esxDOS (que sitúa el directorio actual en esa carpeta). Los ficheros de
> partida guardada (`NNN.SAV`) se crean también en esa carpeta.
>
> **Con `-autoboot` (requiere esxDOS 0.8.7+).** Se generan además
> **`AUTOBOOT.BAS`** y **`ESXDOS.CFG`**. Para que el juego arranque solo al encender:
> copia `AUTOBOOT.BAS` a **`/SYS/`** de la SD, pon **`AutoBoot=1`** en
> **`/SYS/CONFIG/ESXDOS.CFG`** (puedes usar el `ESXDOS.CFG` generado, o editar el tuyo),
> y coloca `NOMBRE.DAT` y los medios en la raíz de la SD. Verificado en hardware real
> (divMMC, esxDOS 0.8.9); el arranque en frío de esxDOS no es emulable, así que no se
> puede probar en emulador.

El compilador es un programa escrito en Python, por lo que se requiere tener el entorno de Python instalado. Para mayor comodidad, se incluye en la distribución un Python embebido y un guion batch llamado `cydc.cmd` para lanzarlo desde la línea de comandos.

**El compilador depende de un programa externo para funcionar**, el ensamblador `SjASMPlus`, por lo que habrá que indicar en los parámetros de entrada la correspondiente ruta a este programa, el cual está incluido en la distribución en el directorio `tools`.

También hay que indicar un directorio de destino para dejar los ficheros resultantes de la compilación.

Opcionalmente, podemos indicar las rutas a directorios que contengan las imágenes comprimidas en formato `scr`, que se incluirán en la cinta o disco resultante. Lo mismo para los ficheros de tipo `PT3`. Ambos tipos de ficheros deben estar nombrados con números de 3 dígitos, del 0 al 255, de tal forma que sean `000.scr`, `001.scr`, `002.PT3`, y así. Se indicarán los directorios que contienen ambos ficheros con los parámetros `-img` y `-trk` respectivamente.

Las imágenes serán comprimidas en un fichero de formato `CSC`. Las pantallas pueden ser completas, o se puede limitar el número de líneas horizontales para ahorrar memoria. Además detecta imágenes espejadas (simétricas) por el eje vertical, con lo que solo almacena la mitad de la misma, pudiéndose incluso forzar este comportamiento y descartar el lado derecho de la imagen para ahorrar espacio. Más detalles de este funcionamiento en la sección [Imágenes](#imágenes).

Para la música, podemos usar módulos de Vortex Tracker (`PT3`), o música creada con WyzTracker v2.0 y superiores. El comportamiento está también descrito en sus secciones correspondientes: [Melodías Vortex Tracker](#melodías-vortex-tracker) y [Melodías WyzTracker](#melodías-wyztracker).

Se pueden añadir efectos de sonido generados con la aplicación BeepFx de Shiru. Para utilizarlos, hay que exportar usando la opción `File->Compile` del menú superior. En la ventana flotante que aparece, debemos asegurarnos de que tenemos seleccionado `Assembly` e `Include Player Code`, el resto de las opciones son indiferentes. Luego guardar el fichero en algún punto accesible para indicar la ruta desde la línea de comandos con la opción `-sfx`.

---

## CYD Character Set Converter

Esta utilidad permite convertir juegos de caracteres en formato `.chr`, `.ch8`, `.ch6` y `.ch4` en un fichero utilizable por el compilador en formato JSON. Estos formatos son editables con ZxPaintbrush.

```batch
cyd_chr_conv.py [-h] [-w WITDH_LOW] [-W WITDH_UP] [-v] [-V] charset.chr charset.json
```

Los parámetros que soporta:

- **\-w, --width_low**: Ancho de los caracteres (1-8) del juego de caracteres inferior.
- **\-W, --width_high**: Ancho de los caracteres (1-8) del juego de caracteres superior.
- **\-h, --help**: Muestra la ayuda.
- **\-v, --verbose**: Modo verboso.
- **\-V, --version**: Versión del programa.
- **charset.chr**: Juego de caracteres de entrada.
- **charset.json**: Fichero con el juego de caracteres para el compilador.

El ancho de los caracteres utilizado por defecto es 6 para el juego de caracteres inferior (del 0 al 126) y 4 para el superior (del 144 al 255), pero se pueden cambiar estos valores con los parámetros `-w` y `-W` respectivamente.
Indicar que los caracteres del 127 al 143 son especiales, ya que se usan para los cursores y siempre tendrán ancho 8, con lo que el tamaño de la fuente será ignorado en esos caracteres. Si se desea definir un ancho específico para cada carácter tendrás que editarlo en el fichero JSON de salida. Tienes más información en la sección [Juego de caracteres](#juego-de-caracteres).

---

## Sintaxis básica

Los comandos para el intérprete se delimitan dentro de dos pares de corchetes, abiertos y cerrados respectivamente. Todo texto que aparezca fuera de esto se considera "texto imprimible", incluidos los espacios y saltos de línea, y se presentará tal cual por el intérprete. Los comandos se separan entre sí con saltos de línea o dos puntos si están en la misma línea.

Los comentarios dentro del código se delimitan con `/*` y `*/`, todo lo que haya en medio se considera un comentario.

Este es un ejemplo resumido y autoexplicativo de la sintaxis:

```cyd
Esto es texto [[ INK 6 ]] Esto es texto de nuevo pero amarillo
    Sigue siendo texto [[
         /* Esto es un comentario y lo siguiente son comandos */
        WAITKEY
        INK 7: PAPER 0
    ]]
    Esto vuelve a ser texto pero blanco, y ¡ojo con el salto de línea que lo precede!
```

El intérprete recorre el texto desde el principio, imprimiéndolo en pantalla si es "texto imprimible". Cuando una palabra completa no cabe en lo que queda de la línea, la imprime en la línea siguiente. Y si no cabe en lo que queda de pantalla, se genera una espera y petición al usuario de que pulse la tecla de confirmación para borrar la sección de texto y seguir imprimiendo (este último comportamiento es opcional).
Una palabra, es decir, los caracteres seguidos hasta un espacio (los saltos de línea cuentan como uno más), puede tener como mucho 126 caracteres: el intérprete la prepara entera antes de imprimirla. Si un texto tiene una más larga, el compilador da error.

Cuando el intérprete detecta comandos, los ejecuta secuencialmente, a menos que encuentre saltos. Los comandos permiten introducir lógica programable dentro del texto para hacerlo dinámico y variado según ciertas condiciones. La más común y poderosa es la de solicitar escoger al jugador entre una serie de opciones (hasta un límite de 32 a la vez), y que puede elegir con las teclas `Q` y `A` o los cursores arriba y abajo (en horizontal, con `O` y `P` o los cursores izquierda y derecha, si se configura con [MENUCONFIG](#menuconfig-varexpression-varexpression-varexpression-varexpression)), y seleccionar con `SPACE` o `ENTER`. También soporta un joystick de tipo Kempston para desplazarse por el menú. El juego puede cambiar estas teclas y aceptar un joystick Sinclair o de cursor con [MENUKEY](#menukey-varexpression-varexpression) y [MENUJOY](#menujoy-varexpression).
De nuevo, este es un ejemplo autoexplicativo:

```cyd
[[ /* Comandos que ponen colores de pantalla y la borra */
   PAPER 0   /* Color de fondo a cero (negro)*/
   INK   7   /* Color de la tinta (blanco) */
   BORDER 0  /* Color del borde (negro) */
   CLEAR     /* Borrar el área de texto (pantalla completa) */
   LABEL Localidad1]]Estás en la localidad 1. ¿Dónde quieres ir?
[[OPTION GOTO Localidad2]]Ir a la localidad 2
[[OPTION GOTO Localidad3]]Ir a la localidad 3
[[CHOOSE]]
[[ LABEL Localidad2]]¡¡¡Lo lograste!!!
[[ GOTO Final]]
[[ LABEL Localidad3]]¡¡¡Estás muerto!!!
[[ GOTO Final]]
[[ LABEL Final : WAITKEY: END ]]
```

El comando `OPTION GOTO etiqueta` generará un punto de selección en el lugar en donde se haya llegado al comando.
Cuando llegue al comando `CHOOSE`, el intérprete permitirá elegir al usuario entre uno de los puntos de opción que haya acumulados en pantalla hasta el momento. Se permiten un máximo de 32.

Al escoger una opción, el intérprete saltará a la sección del texto donde se encuentre la etiqueta correspondiente indicada en la opción. Las etiquetas se declaran con el pseudocomando `LABEL identificador` dentro del código, y cuando se indica un salto a la misma, el intérprete comenzará a procesar a partir del punto en donde hemos declarado la etiqueta.
En el caso del ejemplo, si elegimos la opción 1, el intérprete saltará al punto indicado en `LABEL Localidad2`, con lo que imprimirá el texto _"¡¡¡Lo lograste!!!"_, y después pasa a `GOTO Final` que hará un salto incondicional a donde está definido `LABEL Final`, ignorando todo lo que haya entre medias.

Los identificadores de las etiquetas solo soportan caracteres alfanuméricos (cifras y letras) y el subrayado (`_`), deben empezar con una letra o un subrayado (no con una cifra) y son sensibles al caso (se distinguen mayúsculas y minúsculas), es decir, `LABEL Etiqueta` no es lo mismo que `LABEL etiqueta`. Los comandos, por el contrario, no son sensibles al caso, pero por claridad, es recomendable ponerlos en mayúsculas.

También se permite una versión acortada de las etiquetas precediendo el carácter `#` al identificador de la etiqueta, de tal manera que `#MiEtiqueta` es lo mismo que `LABEL MiEtiqueta`. Con esto, podríamos reescribir el anterior código así:

```cyd
[[ /* Comandos que ponen colores de pantalla y la borra */
   PAPER 0   /* Color de fondo a cero (negro)*/
   INK   7   /* Color de la tinta (blanco) */
   BORDER 0  /* Color del borde (negro) */
   CLEAR     /* Borrar el área de texto (pantalla completa) */
   LABEL Localidad1]]Estás en la localidad 1. ¿Dónde quieres ir?
[[OPTION GOTO Localidad2]]Ir a la localidad 2
[[OPTION GOTO Localidad3]]Ir a la localidad 3
[[CHOOSE]]
[[ #Localidad2 ]]¡¡¡Lo lograste!!!
[[ GOTO Final ]]
[[ #Localidad3 ]]¡¡¡Estás muerto!!!
[[ GOTO Final]]
[[ #Final : WAITKEY: END ]]
```

Los comandos disponibles están descritos en su [sección](#listado-de-comandos) correspondiente.

### Modo estricto de dos puntos

A partir de la versión 1.2.x, el compilador aplica **el modo estricto de dos puntos por defecto**. Esto significa que cuando hay múltiples declaraciones de código en la misma línea dentro de bloques `[[ ]]`, **deben** estar separadas por dos puntos (`:`)

**Sintaxis correcta** (modo estricto de dos puntos habilitado - POR DEFECTO):
```cyd
[[ PRINT 42 : INK 5 : GOTO Label1 ]]
[[ LABEL Label1 : DECLARE 0 AS mivar : SET mivar TO 10 : WAITKEY : END ]]
```

**Sintaxis incorrecta** (faltan dos puntos):
```cyd
[[ PRINT 42 INK 5 GOTO Label1 ]]  <-- ERROR: Las declaraciones deben estar separadas por dos puntos
```

**Si necesitas soportar código antiguo** sin separadores de dos puntos, pasa el parámetro `--no-strict-colons` al compilador:
```bash
cydc_cli.py --no-strict-colons 48k entrada.cyd sjasmplus salida
```

**Puntos clave:**
- Los saltos de línea separan automáticamente las declaraciones, así que los dos puntos solo son necesarios cuando hay múltiples comandos en la misma línea
- Los dos puntos son opcionales con el parámetro `--no-strict-colons` para compatibilidad retroactiva
- Este cambio mejora la legibilidad del código y previene ambigüedades en el análisis

### Directiva INCLUDE (proyectos multifichero)

El compilador permite dividir aventuras grandes en varios ficheros fuente usando `INCLUDE`.

**Sintaxis:**
```cyd
[[ INCLUDE "capitulos/capitulo1.cyd" ]]
```

**Reglas y comportamiento:**
- `INCLUDE` se procesa en tiempo de compilación por el preprocesador.
- La directiva debe estar dentro de bloques de código `[[ ]]`.
- `INCLUDE "ruta"` busca el fichero, por este orden: junto al fichero que contiene la directiva; en la carpeta raíz del proyecto (la del guion principal, o la indicada con `--project-root`); y en las carpetas indicadas con `-I`. Así, un fichero de cualquier subcarpeta puede escribir `INCLUDE "comun/vars.cyd"` desde la raíz.
- `INCLUDE LIB "ruta"` incluye una **librería**: solo busca en las carpetas de librerías, primero las indicadas con `--lib-path` y después la `lib/` incluida. Un fichero tuyo que se llame igual que una librería nunca la sustituye.
- Una ruta absoluta se usa tal cual.
- Se admiten inclusiones anidadas hasta 20 niveles.
- La misma librería incluida dos veces con `INCLUDE LIB` (por ejemplo, por tu programa y por otra librería) solo se incluye la primera vez. Cualquier otro fichero incluido dos veces es un error, que indica dónde se incluyó antes.
- Las inclusiones circulares se detectan y se reportan como error.
- Un fichero incluido puede incluir otros ficheros.

---

## Librerías incluidas

El proyecto trae en el directorio `lib/` un conjunto de **librerías escritas en el
propio lenguaje CYD**, con el núcleo en ensamblador Z80 nativo (bloques `ASM`, ver
[Rutinas nativas](#rutinas-nativas-import--call)); no modifican la máquina virtual ni añaden dependencias.
Son colecciones de subrutinas que se incorporan a tu programa con `INCLUDE LIB` y se
invocan con `GOSUB`. Cada librería se **autosalta** sus rutinas (un `GOTO`
interno al principio), así que puedes incluirla al comienzo de tu guion sin que el
flujo de ejecución caiga dentro de las subrutinas: solo se ejecutan cuando las
llamas con `GOSUB`.

```cyd
[[
    INCLUDE LIB "math16_32.cyd"
    INCLUDE LIB "strings.cyd"
    ... tu programa ...
]]
```

Cada librería reserva un bloque de variables como espacio de trabajo. Los bloques
**no se solapan**, de modo que puedes usar varias a la vez. Si tu programa usa
alguno de esos números con otro nombre o directamente por su número, el compilador
avisa (ver `--no-warn-shared-vars`):

| Librería | Variables reservadas |
|----------|----------------------|
| `math16_32.cyd` | 224..254 |
| `strings.cyd`   | 216..223 |
| `sprites.cyd`   | 200..211 |
| `sprites_px.cyd` | 200..212 (en lugar de `sprites.cyd`) |

### `math16_32.cyd` — aritmética de 16 y 32 bits

Da enteros anchos **sin signo** (16 bits: 0..65.535; 32 bits: 0..4.294.967.295)
con multiplicación y división, que con las variables de 8 bits de CYD no eran
viables por desbordar. Los operandos se cargan en unos «registros» (grupos de 2 o
4 variables consecutivas, byte bajo primero): `A` = `mlA0..mlA3`,
`B` = `mlB0..mlB3`, `C` = `mlC0..mlC3`. Las operaciones de 16 bits usan los 2
bytes bajos de cada uno.

Como los literales de CYD son de 8 bits, los valores anchos se cargan byte a byte
con la asignación múltiple: `SET mlA0 TO {226, 4}` carga 1250 (= 0x04E2, byte bajo
primero).

| Rutina | Efecto |
|--------|--------|
| `add16` / `add32` | `A = A + B` (envuelve al desbordar) |
| `sub16` / `sub32` | `A = A - B` (envuelve; usa `cmp` para comprobar antes) |
| `cmp16` / `cmp32` | `mlCmp = 0/1/2` → `A<B` / `A=B` / `A>B` |
| `shl16` / `shl32` | `A = A << 1` |
| `shr16` / `shr32` | `A = A >> 1` |
| `mul32` | `C = A * B` (trunca a 32 bits) |
| `mul1632` | `C(32) = A(16) * B(16)` — **nunca desborda** (recomendada para puntuaciones) |
| `div32` | `A = A / B` (cociente), `C = A mod B` (resto) |
| `print16` / `print32` | imprime `A` en decimal (destruye `A`, `B` y `C`) |

Para dividir entre un valor de 16 bits, cárgalo en `B` con `mlB2 = mlB3 = 0` y usa
`div32` (el cociente puede ser de 32 bits). Las rutinas de 16 bits son ~2–4× más
rápidas; evita `mul`/`div` dentro de bucles muy apretados. Hay un ejemplo completo
en `examples/math_library`.

**Ejemplo:** puntuación = enemigos × puntos + bonus = 1250 × 800 + 234567.

```cyd
[[
    INCLUDE LIB "math16_32.cyd"
    SET mlA0 TO {226, 4}       /* A = 1250 */
    SET mlB0 TO {32, 3}        /* B = 800  */
    GOSUB mul1632              /* C = 1000000 (sin desbordar) */
    SET mlA0 TO {@mlC0, @mlC1, @mlC2, @mlC3}   /* A = C */
    SET mlB0 TO {71, 148, 3, 0}   /* B = 234567 */
    GOSUB add32                /* A = 1234567 */
]]Puntuación: [[ GOSUB print32 ]]
```

### `strings.cyd` — cadenas de texto

Entrada por teclado, impresión y manejo de cadenas de caracteres guardadas en
variables consecutivas (usando la indirección `[@ptr]`), terminadas en `0`. Antes
de llamar, fija los registros: `stBase` (índice de la primera variable del
buffer), `stLen` (capacidad en caracteres) y, para copiar o comparar, `stB2`
(índice del segundo buffer).

| Rutina | Efecto |
|--------|--------|
| `strClear` | pone a 0 el buffer |
| `strLen`   | cuenta caracteres hasta el 0 o el final → `stRes` |
| `strPrint` | imprime el buffer (`CHAR`) hasta el 0 o el final |
| `strInput` | lee una cadena del teclado (cursor, `ENTER` termina, `DELETE` borra) |
| `strCopy`  | copia el buffer `stBase` → `stB2` (`stLen` bytes) |
| `strCmp`   | compara `stBase` con `stB2` → `stRes = 0/1/2` (menor/igual/mayor) |

**Ejemplo:** pedir un nombre y saludar.

```cyd
[[
    INCLUDE LIB "strings.cyd"
    SET stBase TO 0 : SET stLen TO 16
    GOSUB strInput
]]Hola, [[ GOSUB strPrint ]]!
```

Hay un ejemplo completo en `examples/strings_library`.

### `sprites.cyd` — sprites con máscara

Pinta trozos de la imagen cargada en el buffer (`PICTURE`) sobre la pantalla **sin
borrar el fondo**. Cada sprite lleva su máscara: la silueta de lo que tapa, dibujada
en tinta en la misma imagen. El núcleo es ensamblador Z80 nativo; si no llamas a
ninguna rutina, no se incluye nada.

El sprite y su posición horizontal se miden en caracteres (8x8), como en `BLIT`. La
posición vertical es `sprDY` caracteres más `sprPY` píxeles: con `sprPY` a 0 todo va
por caracteres; para mover un sprite píxel a píxel, deja `sprDY` a 0 y usa `sprPY`
como la Y en píxeles (0..191). Lo que sale de la pantalla por la derecha o por abajo
se recorta. Parámetros (variables 200..211):

| Variables | Significado |
|-----------|-------------|
| `sprX`, `sprY` | esquina del sprite en el buffer |
| `sprW`, `sprH` | ancho y alto |
| `sprMX`, `sprMY` | esquina de su máscara en el buffer |
| `sprDX`, `sprDY` | posición en pantalla, en caracteres |
| `sprPY` | píxeles que se suman a `sprDY` |
| `sprAttr` | 0: los colores de la pantalla no cambian; 1: el sprite pone sus colores en las celdas donde su máscara no está vacía (con `sprPY`, en la celda donde cae la mayor parte) |
| `sprSlot` | hueco de `sprSave` / `sprRestore` (0..3) |
| `sprErr` | 1: lo que `sprSave` tenía que guardar no cabe en el hueco; 2: no existe ese hueco |

| Rutina | Efecto |
|--------|--------|
| `sprDraw` | pantalla = (pantalla AND NOT máscara) OR sprite |
| `sprXor` | pantalla = pantalla XOR sprite (sin máscara; repetirlo lo borra) |
| `sprSave` | guarda en el hueco `sprSlot` lo que hay en pantalla donde iría el sprite |
| `sprRestore` | vuelve a poner lo guardado en el hueco `sprSlot`, donde estaba |

**Ejemplo:** un personaje de 2x3 caracteres sobre un escenario.

```cyd
[[
    INCLUDE LIB "sprites.cyd"
    PICTURE 1 : DISPLAY 1        /* el escenario, en pantalla */
    PICTURE 2                    /* la hoja de sprites, al buffer (no se ve) */
    SET sprX TO 0 : SET sprY TO 0 : SET sprW TO 2 : SET sprH TO 3
    SET sprMX TO 2 : SET sprMY TO 0      /* la máscara, a su derecha */
    SET sprDX TO 14 : SET sprDY TO 10
    GOSUB sprDraw
]]
```

**Sprites que se mueven.** En cada paso: `sprSave` guarda el fondo donde va a ir el
sprite, `sprDraw` lo pinta y, antes de moverlo, `sprRestore` repone el fondo (en su
sitio, aunque ya hayas cambiado `sprDX`/`sprDY`). Si se mueven varios, cada uno usa
su hueco (`sprSlot`) y se restauran **en el orden contrario al que se guardaron**
(el último guardado, el primero): así el fondo queda bien aunque se crucen. Para
animarlos, cambia en cada paso `sprX`/`sprY` al siguiente fotograma de la hoja.

Hay un ejemplo completo en `examples/sprites`: un personaje que camina por
caracteres y una pelota que bota píxel a píxel, cada uno en su hueco.

**En ZX-V y en la web, con una hoja PNG.** Si la imagen cargada con `PICTURE` es una PNG (ver
[Target ZX-V](#target-zx-v)), el sprite conserva sus colores, píxel a píxel. En la
máscara tapa todo píxel que no sea del color 0; también tapan los píxeles del
sprite que no son del color 0, como su tinta en el Spectrum. Los píxeles tapados
toman el del sprite (así, lo que la máscara tapa y el sprite no es su contorno, del
color 0), y los demás conservan el fondo. `sprXor` hace la operación XOR con los
índices de color (dos veces, nada) y `sprAttr` no hace nada, porque una PNG no tiene
atributos. Las celdas que pinta quedan como las de una PNG: los comandos de
atributos no las tocan. Funciona igual con `sprites_px.cyd`.

**En ZX-V y en la web, en modo 1** (`--zxv-mode 1`, 64x48 caracteres), las mismas rutinas
cubren toda la pantalla: `sprDX` llega a 63 y `sprDY` a 47, y lo que sale por la
derecha o por abajo se recorta en esos bordes. Como `sprPY` es un byte, para mover
un sprite píxel a píxel por debajo de la línea 255 combina `sprDY` (en caracteres)
con `sprPY`. Una hoja `.scr` ocupa sus 32x24 caracteres de siempre, arriba a la
izquierda del almacén de imágenes.

Hay 4 huecos de 8 caracteres (un sprite de 2x3 que no está alineado toca 2x4
celdas); las constantes `SPR_SLOTS` y `SPR_SLOT_CHARS` del fichero los cambian, a 9
bytes por carácter. En total ocupa unos 1030 bytes (730 de código y 300 de huecos),
solo si se usa; en 128K y +3 van en un banco paginado, fuera de la memoria
principal.

### `sprites_px.cyd` — sprites con X al píxel

El sprite y su posición horizontal se miden en caracteres; `sprites_px.cyd` es la
misma librería con una variable más, `sprPX` (212): los píxeles que se suman a
`sprDX`. Todo lo demás (rutinas, parámetros y huecos) funciona igual. Para mover un
sprite píxel a píxel en horizontal, deja `sprDX` a 0 y usa `sprPX` como la X en
píxeles (0..255). Con `sprAttr` a 1, los colores van a la columna donde cae la mayor
parte de cada celda.

Es una librería aparte porque la X al píxel cuesta. Cuando no cae en un borde de
carácter, cada fila del sprite y de su máscara se desplaza al pintarla, y un sprite
de 2x3 tarda casi medio frame en vez de 0,2. Además ocupa unos 490 bytes más: el
código, dos buffers de fila y huecos de 12 caracteres en vez de 8 (un 2x3 que no
está alineado ni en X ni en Y toca 3x4 celdas). Incluye solo una de las dos:
comparten variables y etiquetas.

```cyd
[[
    INCLUDE LIB "sprites_px.cyd"
    PICTURE 1 : DISPLAY 1
    PICTURE 2
    SET sprX TO 0 : SET sprY TO 0 : SET sprW TO 2 : SET sprH TO 3
    SET sprMX TO 2 : SET sprMY TO 0
    SET sprDX TO 0 : SET sprPX TO 117    /* X = 117 píxeles */
    SET sprDY TO 0 : SET sprPY TO 80     /* Y = 80 píxeles */
    GOSUB sprDraw
]]
```

Hay un ejemplo en `examples/sprites_px`: el de `examples/sprites` con el personaje
caminando píxel a píxel.

---

## Target ZX-V

ZX-V es una máquina de 32 bits (RISC-V) con la pantalla del Spectrum y mucho más
color. Su motor está reescrito en C, pero ejecuta el mismo bytecode, así que un
guion del Spectrum compila tal cual con el target `zxv`:

```
cydc zxv aventura.cyd SJASMPLUS_PATH OUTPUT_PATH
```

El resultado es un único fichero `.zxv`, que se carga desde la tarjeta con
`LOAD "aventura"`. SjASMPlus solo se usa para los efectos de BeepFx y la música
de WyzTracker; el argumento sigue siendo obligatorio.

**Lo que migra tal cual:** el texto, los menús, las ventanas, las variables, los
arrays, `DATA`, las imágenes `.scr` (con `-il` y `images.json`), `BLIT`, la
pantalla de carga, los efectos de BeepFx, la música PT3 y la de WyzTracker
(`-wyz`), `SAVE`/`LOAD` (el mismo `.SAV` que en esxDOS) y las librerías de `lib/`,
que en ZX-V tienen su propia versión nativa. Las aventuras largas no tienen el
límite de memoria del Spectrum: el bytecode se lee por bloques según se necesita.

**Lo que no migra:** las rutinas nativas propias (`IMPORT` y `ASM`), que son
código Z80. El compilador da un error claro.

**El texto no tiene *color clash*:** cada carácter se pinta con su tinta y su
papel, aunque comparta celda con otro de otro color. Los comandos de atributos
(`FILLATTR`, `PUTATTR`, `FLASH`, `FADEOUT` de cuatro valores) siguen trabajando
por celdas, como en el Spectrum.

**Imágenes PNG:** si en la carpeta de imágenes hay un `NNN.png` en vez de un
`NNN.scr`, la imagen se guarda con sus colores píxel a píxel (hasta 16), sin
*color clash*. Si usa colores propios, lleva su paleta, que `DISPLAY` aplica a toda
la pantalla.

**Modo 1:** con `--zxv-mode 1` la pantalla es de 512x384, 64x48 caracteres: el
doble de texto por pantalla. Las imágenes `.scr` ocupan su tamaño real
(32x24 caracteres) y `BLIT` las coloca donde se quiera. `DISPLAY` pinta solo las
columnas de la imagen (las de una `.scr`, o las que ocupa una PNG más estrecha que
la pantalla) y deja el resto como estaba.

**Lo que solo existe en ZX-V (y en la web):**

- `INK` y `PAPER` aceptan valores de 0 a 15. De 8 a 15 son los colores
  brillantes, y cada píxel lleva el suyo, así que en una misma celda puede haber
  tinta brillante y papel normal. De 0 a 7 funcionan como en el Spectrum, con
  `BRIGHT`. `BORDER` también acepta de 0 a 15.
- [`PALETTE`](#palette-varexpression-varexpression-varexpression-varexpression)
  cambia cualquiera de los 16 colores.
- [`FADEOUT`](#fadeout-varexpression) con un solo valor funde toda la pantalla a
  negro, y [`FADEIN`](#fadein-varexpression) la devuelve a sus colores.
- Las librerías de sprites aceptan una hoja PNG: el sprite conserva sus colores
  (ver [`sprites.cyd`](#spritescyd--sprites-con-máscara)).

- [`SAMPLE`](#sample-varexpression) toca una muestra digitalizada (un `.wav`) a la vez
  que la música, sin esperar a que acabe.
- [`AYFX`](#ayfx-varexpression) toca un efecto de un banco AYFX (`.afb`) en el
  segundo AY, sin quitarle canales a la música.
- `TRACK` acepta también módulos TurboSound (dos AY, con extensión `.pt3`) y el
  formato propio de ZX-V, `.zxm`, que lleva sus propias muestras: en la carpeta de
  música, `NNN.zxm` si no hay `NNN.pt3`. Tiene que ser del formato actual
  (`ZXVMUS02`): uno antiguo (`ZXVMUS01`) no suena, y el compilador avisa; basta con
  volver a guardarlo con `zxv-music`.

Usar `PALETTE`, `FADEIN`, `FADEOUT` con un solo valor, `SAMPLE` o `AYFX` en un
target del Spectrum es un error de compilación.

## Target web

El target `web` convierte la aventura en una página web: un único fichero
`.html` con el intérprete de CYD escrito en JavaScript y la aventura dentro.

```
cydc web aventura.cyd SJASMPLUS_PATH OUTPUT_PATH
```

La página se abre con cualquier navegador actual (Chrome o Edge 103, Firefox 113,
Safari 16.4 o posteriores), también desde el disco (con doble clic), y se publica
tal cual: en cualquier servidor, o en itch.io dentro de un `.zip`. No carga nada
de fuera.

**Hace lo mismo que el target ZX-V:** su intérprete es el mismo motor de ZX-V
reescrito en JavaScript, así que todo lo de la sección
[Target ZX-V](#target-zx-v) vale aquí: lo que migra y lo que no (`IMPORT` y `ASM`
dan error), el texto sin *color clash*, las imágenes PNG, el modo 1
(`--zxv-mode 1`), los colores de 0 a 15, `PALETTE`, `FADEIN`, `FADEOUT` de un
valor, `SAMPLE`, `AYFX`, TurboSound y `.zxm`. Las opciones `--zxv-mode`, `-smp`
y `-afb` también valen para `web`.

**Al abrirla**, la página muestra el título (y la pantalla de carga, si la hay) y
espera una tecla o un clic: el navegador no deja sonar una página hasta entonces.

**Teclado:** las letras, los números, Intro y el espacio son los del Spectrum;
Mayúsculas es CAPS SHIFT y Control, SYMBOL SHIFT; los cursores y Retroceso
funcionan como en el Spectrum, y Esc es BREAK. Los signos (`,`, `.`, `?`...) se
escriben con su tecla del PC. Un mando (gamepad) funciona como un joystick
Kempston.

**Pantalla táctil (móvil, tableta) y ratón:** tocar (o hacer clic en) una opción de
un menú la elige; tocar la pantalla en cualquier otro momento es Intro, así que
`WAITKEY`, `PAUSE` y la pausa de página siguen con un toque. Cuando el juego espera
una tecla con `INKEY`, en una pantalla táctil aparece solo un teclado del Spectrum
(con CAPS SHIFT y SYMBOL SHIFT para la tecla siguiente, los cursores y borrar); el
botón ⌨ de la esquina lo muestra u oculta cuando se quiera, y el de al lado pone
la página a pantalla completa.

**Partidas guardadas:** `SAVE` y `LOAD` guardan en el propio navegador
(`localStorage`), aparte para cada aventura (por su nombre, `-n`). Se conservan
al cerrar la página, pero no pasan de un navegador o de un ordenador a otro.

## Rutinas nativas (IMPORT / CALL)

Para tareas que la máquina virtual no puede hacer —leer o escribir un puerto
hardware, tocar una dirección de memoria arbitraria, o un cálculo que necesita ir
rápido— puedes escribir una pequeña rutina en **ensamblador Z80** y llamarla desde
tu guion.

> **Avanzado, bajo tu propia responsabilidad.** Esto ejecuta código nativo tuyo
> sin ninguna red de seguridad: un fallo en la rutina puede colgar o bloquear la
> máquina, igual que el código de BeepFx o WyzTracker en el que ya confías. Si no
> te manejas con ensamblador Z80, no necesitas esta función.

Intervienen dos palabras clave:

```cyd
[[
    IMPORT beeper FROM "rutinas/beeper.asm"   /* declara (en compilación) */
    ...
    CALL beeper                               /* la ejecuta (en tiempo de ejecución) */
]]
```

- **`IMPORT nombre FROM "fichero.asm"`** registra una rutina nativa bajo `nombre`.
  Es una declaración de compilación (como `DECLARE` o `CONST`, **no** como
  `INCLUDE`, que incluye fuente CYD). Una ruta relativa se busca junto al `.cyd`
  que contiene el `IMPORT`, después junto a tu guion `.cyd` principal y por último
  en las carpetas indicadas con `--import-path`.
- **`CALL nombre`** ejecuta la rutina. Piénsalo como el equivalente nativo de
  `GOSUB`: `GOSUB etiqueta` llama a una subrutina escrita en CYD, `CALL nombre`
  llama a una escrita en Z80.
- **`CALL nombre` como valor**: dentro de una expresión (`SET x TO CALL nombre`,
  `IF CALL nombre = 1 THEN ...`, `PRINT CALL nombre + 1`), la rutina se ejecuta y
  su resultado es el byte que deja en el registro **`A`** al hacer `RET`.

### Cómo escribir la rutina

Escribes **solo el cuerpo** de la rutina — sin `ORG`, sin directivas, sin
`SAVEBIN`. El compilador la enmarca, la ensambla **de forma aislada** (así un error
en tu fichero da un fallo limpio y atribuible a *tu* fichero, sin romper la
compilación del motor) y la coloca en memoria por ti, reensamblándola en su
dirección final para que las direcciones absolutas funcionen sin más.

El contrato (ABI) es deliberadamente pequeño:

- La rutina entra con **`DE = FLAGS`**, la dirección base del array de 256
  variables. Cada variable CYD `n` es el byte en `FLAGS + n`.
- **Las entradas y salidas viajan por variables.** El guion pone los argumentos en
  variables con `SET`, llama a la rutina y lee los resultados con `@var`. La rutina
  los lee y escribe en `FLAGS + n`. Si devuelve un solo byte, puede dejarlo en `A` y
  usarse como valor (`SET x TO CALL nombre`); con un `CALL` normal, `A` se ignora.
- Debe terminar con **`RET`** y no debe saltar por su cuenta a rutinas internas del
  motor. Puede usar libremente `AF`/`BC`/`DE`/`HL`/`IX`/`IY` (el motor guarda y
  restaura `IX`/`IY`, que usa internamente). Para lo que sí necesitas —acceder a los
  arrays entre bancos o llamar a otra rutina nativa— hay **servicios residentes**
  documentados más abajo (`CYD_PEEK`/`CYD_POKE`, `CYD_ARR_MAP`/`CYD_ARR_FLUSH`,
  `CYD_CALL`).
- **Debe caber en un banco de 16 KB** y no debe dejar el hardware en un estado que
  rompa el motor al volver (si cambia la paginación por `$7FFD`, debe restaurarla).

### Ejemplo

```cyd
[[
    IMPORT peek FROM "peek.asm"
    DECLARE 0 as addr_lo
    DECLARE 1 as addr_hi
    DECLARE 2 as result
    SET addr_lo TO 0 : SET addr_hi TO 0   /* dirección 0000h */
    CALL peek                             /* result <- byte en esa dirección */
]]
```

con `peek.asm` (escribes solo esto):

```asm
    ld a, (de)          ; DE = FLAGS -> A = FLAGS+0 = byte bajo de la dirección
    ld l, a
    inc de
    ld a, (de)          ; A = FLAGS+1 = byte alto de la dirección
    ld h, a             ; HL = la dirección a leer
    inc de              ; DE -> FLAGS+2
    ld a, (hl)          ; A = el byte en esa dirección
    ld (de), a          ; FLAGS+2 = result
    ret
```

Hay un ejemplo completo y ejecutable en `examples/import_demo`.

### Escribir la rutina en el propio guion (`ASM … ENDASM`)

No siempre quieres un fichero aparte. Puedes escribir el cuerpo **directamente en
el `.cyd`** entre `ASM nombre` y `ENDASM`, y llamarlo igual con `CALL`:

```cyd
[[
    ASM poner42
        ld a, 42
        ld (de), a          ; DE = FLAGS -> FLAGS+0 = 42
        ret
    ENDASM
    CALL poner42
]]
```

- El cuerpo se escribe **tal cual** (verbatim): comentarios `;`, etiquetas, números
  `0x…`… todo se pasa a SjASMPlus sin que CYD lo interprete. Puedes **sangrar el
  bloque** como quieras para alinearlo con el `[[ ]]`: CYD lleva las líneas de
  etiqueta (y de `EQU`) a la columna 0 por ti; basta con que las instrucciones
  queden más sangradas que las etiquetas.
- Vale la **misma ABI** que con `IMPORT` (entra con `DE = FLAGS`, termina en `RET`)
  y el mismo `CALL`. `ASM … ENDASM` no es más que un `IMPORT` con el cuerpo en
  línea. Si SjASMPlus da un error, CYD te lo remapea a la **línea de tu `.cyd`**.

### Bloques con varias entradas (`EXPORTS`)

Un bloque puede exponer **varias rutinas** que comparten ayudantes privados y se
llaman entre sí con un `call` normal (están en el mismo banco). Se declaran con
`EXPORTS`:

```cyd
[[
    ASM matriz EXPORTS poner_a, poner_b
    poner_a:
        ld a, 42
        jr guardar
    poner_b:
        inc de
        ld a, 99
    guardar:
        ld (de), a          ; helper privado, compartido
        ret
    ENDASM
    CALL poner_a            /* FLAGS+0 = 42 */
    CALL poner_b            /* FLAGS+1 = 99 */
]]
```

Cada nombre de `EXPORTS` es un destino de `CALL`. El bloque se ensambla y coloca
como **una sola unidad** (la unidad natural de una "librería").

### Acceder a los datos del motor

Al ensamblar tu rutina, CYD le inyecta por nombre las direcciones de las
estructuras residentes, para que no tengas que adivinarlas:

| Símbolo | Qué es |
|---|---|
| `FLAGS` | base del array de 256 variables (lo mismo que `DE` a la entrada) |
| `SCREEN_BUFFER_PXL` / `SCREEN_BUFFER_ATT` | buffer de imagen del motor (píxeles / atributos) |
| `VIDEO_PXL` / `VIDEO_ATT` | pantalla física del Spectrum (`$4000` / `$5800`) |

Por ejemplo, `ld hl, SCREEN_BUFFER_PXL` te da el buffer de imagen sin más.

#### Arrays

Los arrays de tu guion (`DIM`) también son accesibles. Por cada array `<nombre>`
CYD inyecta:

| Símbolo | Qué es |
|---|---|
| `ARR_<nombre>` | dirección del elemento 0 |
| `ARR_<nombre>_LEN` | número de elementos |
| `ARR_<nombre>_BANK` | banco físico donde vive, o `$FF` si es residente |

En 128K/+3 un array puede vivir en un **banco paginado** que tu rutina no puede
mapear sin autoexpulsarse. Por eso el acceso va por **servicios residentes** que
hacen la paginación por ti (en 48K, o si el banco es `$FF`, son acceso directo). Todos
preservan `BC`/`DE`/`HL`/`IX`/`IY` (salvo el resultado):

- **`CYD_PEEK`** — lee un byte. Entra `A = banco`, `HL = dirección`; sale `A = byte`.
- **`CYD_POKE`** — escribe un byte. Entra `A = banco`, `HL = dirección`, `E = byte`.
- **`CYD_ARR_MAP`** — copia el array entero a un buffer residente y te devuelve un
  puntero directo para trabajar sin paginar. Entra `A = banco`, `HL = ARR_<n>`,
  `BC = ARR_<n>_LEN`; sale `HL = puntero de trabajo`.
- **`CYD_ARR_FLUSH`** — vuelca ese buffer de vuelta al array. Mismos parámetros de
  entrada. (Solo un array mapeado a la vez.)

Ejemplo — incrementar el elemento 3 de `inv`:

```cyd
[[
    DIM inv(4) = {10, 20, 30, 40}
    ASM inc3
        ld a, ARR_inv_BANK
        ld hl, ARR_inv + 3
        call CYD_PEEK       ; A = inv[3]
        inc a
        ld e, a
        ld a, ARR_inv_BANK
        ld hl, ARR_inv + 3
        call CYD_POKE       ; inv[3] = inv[3] + 1
        ret
    ENDASM
    CALL inc3
]]
```

Si vas a tocar muchos elementos, `CYD_ARR_MAP` + `CYD_ARR_FLUSH` es más rápido:
mapeas una vez, recorres el puntero a pelo, y vuelcas al final.

### Llamar a otra rutina nativa (`USES` + `CYD_CALL`)

Dos rutinas del **mismo bloque** (`EXPORTS`) se llaman con un `call` normal. Para
llamar a una rutina de **otro bloque** (que en 128K/+3 puede estar en otro banco)
usa el trampolín residente `CYD_CALL` y declara a quién llamas con `USES`:

```cyd
[[
    ASM saludar EXPORTS saluda
    saluda:
        ld a, 55
        ld (FLAGS+1), a
        ret
    ENDASM
    ASM principal USES saluda
        ld a, 11
        ld (FLAGS), a
        ld a, RT_saluda     ; índice inyectado por USES
        call CYD_CALL       ; llama a 'saluda', esté en el banco que esté
        ret
    ENDASM
    CALL principal          /* FLAGS = [11, 55] */
]]
```

- `USES a, b, …` declara las rutinas a las que llamas; por cada una CYD inyecta un índice
  `RT_<nombre>`.
- `ld a, RT_<nombre> : call CYD_CALL` ejecuta esa rutina. Entra con `DE = FLAGS`
  (igual que un `CALL` del guion) y CYD hace la paginación por ti.

### Llamar a servicios del motor (`CYD_SYSCALL`)

Algunas cosas las hace el motor, no la máquina virtual: **imprimir un carácter** o
**leer el teclado**. Tu rutina puede pedírselas por un único punto de entrada,
`CYD_SYSCALL`, indicando en `A` el **número de servicio** (constantes `SVC_*` que CYD
inyecta) y los argumentos en registros:

```cyd
[[
    ASM saluda
        ld e, 72            ; código de 'H'
        ld a, SVC_PRINT_CHAR
        call CYD_SYSCALL    ; imprime 'H' en el cursor
        ret
    ENDASM
    CALL saluda
]]
```

Servicios disponibles (empezamos con un conjunto pequeño; crecerá):

| Servicio | Entrada / salida |
|---|---|
| `SVC_PRINT_CHAR` | `E` = carácter — lo imprime en el cursor (avanza, respeta tinta/papel/ventana) |
| `SVC_WAIT_KEY` | espera una tecla → `A` = código |
| `SVC_INKEY` | lee una tecla sin esperar → `A` = código (`0` si ninguna) |

Los números de servicio son un **contrato estable**: aunque el intérprete cambie por
dentro, tus rutinas siguen valiendo sin recompilar. Trata `CYD_SYSCALL` como cualquier
`call` (puede alterar los registros); en particular, no toques `IY` antes de llamarlo.

### Rutinas no usadas

Una rutina `IMPORT`/`ASM` que **nadie llama** no se ensambla ni ocupa memoria: CYD
la descarta sola. Puedes tener así una "librería" de rutinas y pagar solo por las
que uses de verdad. (Los servicios residentes de arriba —broker de arrays,
`CYD_CALL`, `CYD_SYSCALL`— también se eliminan del motor si ninguna rutina los usa.)

Hay un ejemplo con `ASM`, `EXPORTS`, arrays y `CYD_CALL` en `examples/inline_asm`.

### Targets soportados

Las rutinas nativas funcionan en **los seis targets** (48K, 128K, +3, esxdos, mld y mld128). En
128K, +3, esxdos y mld128 la rutina se coloca en un banco de RAM paginado y el motor lo pagina
automáticamente alrededor del `CALL`. En el **mld** estricto de 48K (Dandanator, sin
bancos), la rutina se copia de la flash a RAM residente al arrancar —igual que un array
`DIM`— y se ejecuta desde ahí, por lo que también admite rutinas automodificables o con
`DEFS` propio. Si no cupiera en la RAM residente, la compilación aborta con un error claro.

---

## Variables y expresiones numéricas

Los valores numéricos constantes se pueden expresar en base 10 por defecto, en hexadecimal con el prefijo `0x` o en binario con el prefijo `0b`. Por ejemplo, `240` sería en decimal, `0xF0` en hexadecimal y `0b11110000` en binario.

Hay a disposición del programador 256 contenedores de un byte (de 0 a 255) para almacenar valores, realizar operaciones y comparaciones con ellos. Constituyen el estado del programa. A partir de este momento, pueden ser llamados variables o banderas indistintamente a lo largo de este documento.

Para referirnos a una variable en una expresión numérica, el número debe estar precedido por el carácter `@`. Pero es posible dar un nombre significativo a las variables usando el comando `DECLARE` de la siguiente manera:

```cyd
[[
DECLARE 7 AS ColorTinta
INK @ColorTinta
]]
```

Hay que indicar que no se puede declarar una variable dos veces, ni puede haber etiquetas y variables con los mismos nombres, pero se permiten sinónimos de la siguiente forma:

```cyd
[[
DECLARE 10 AS UnNombre
DECLARE 10 AS OtroNombre
]]
```

Así, tanto _UnNombre_ como _OtroNombre_ servirán para identificar la variable 10. Ten en cuenta que, a pesar de tener distinto nombre, son la misma variable.

Para asignar valores a una variable, usamos el comando `SET varId TO varexpression`, de la siguiente manera:

```cyd
[[
  SET 0 TO 1                      /* Ponemos la variable cero a 1 */
  SET variable TO 2               /* Ponemos la variable llamada variable a 2 */
  SET variable2 TO @variable + 2  /* Ponemos la variable llamada variable2 al dos sumado al valor de la variable llamada variable */
  SET variable2 TO @variable2 - (@variable + 2)  /* Permite paréntesis */
]]

```

También tenemos ahora el siguiente sinónimo con `LET varId = varexpression`, de tal forma que los ejemplos anteriores se podrían reescribir así:

```cyd
[[
  LET 0 = 1                      /* Ponemos la variable cero a 1 */
  LET variable = 2               /* Ponemos la variable llamada variable a 2 */
  LET variable2 = @variable + 2  /* Ponemos la variable llamada variable2 al dos sumado al valor de la variable llamada variable */
  LET variable2 = @variable2 - (@variable + 2)  /* Permite paréntesis */
]]
```

Como se puede ver, a una variable se le puede asignar el valor de una expresión matemática compuesta por números, funciones y variables. Como ya se ha indicado, las variables dentro de una expresión numérica, es decir, el lado derecho de una asignación, **siempre deben estar precedidas del carácter `@`**.

Los operadores disponibles son:

- Suma: `SET variable TO @variable + 2`
- Resta: `SET variable TO @variable - 2`
- "AND" binario: `SET variable TO @variable & 2`
- "OR" binario: `SET variable TO @variable | 2`
- "NOT" binario o complemento de bits: `SET variable TO !@variable`
- Desplazamiento de bits a la izquierda: `SET variable TO @variable << 2`
- Desplazamiento de bits a la derecha: `SET variable TO @variable >> 2`

Además, `LET` soporta operadores de atajo para modificar una variable en el mismo sitio:

- Incremento: `LET variable += 2` (equivalente a `LET variable = @variable + 2`)
- Decremento: `LET variable -= 2` (equivalente a `LET variable = @variable - 2`)

Estos también funcionan con indirección y arrays: `LET [variable] += 1` y `LET miArray(0) += 1`.

El resultado de una expresión numérica no puede ser mayor de 255 (1 byte) ni menor que cero (no se soportan números negativos). Si al realizar las operaciones se rebasa alguno de los límites, el resultado se ajustará al límite correspondiente, es decir, si una suma supera 255, se ajustará a 255 y una resta que dé un resultado inferior a cero se quedará en cero.

Una cosa a destacar es que los operadores binarios **no son los mismos que los operadores lógicos de las expresiones condicionales** descritos más abajo. Un **&** no es lo mismo que un **AND**. Los operadores binarios realizan las correspondientes operaciones sobre los bits de la variable.

La mayor parte de los comandos aceptan expresiones numéricas en sus parámetros, por ejemplo:

```cyd
[[
INK 7
INK @7
]]
```

El primer comando pondrá el color del texto en blanco (color 7), mientras que el segundo pondrá el color del texto con el valor contenido en la variable número 7. Combinando con todo lo anteriormente descrito, se podría hacer:

```cyd
[[
INK 3+4
INK @Var-1
]]
```

Consulta la referencia de [comandos](#listado-de-comandos) para saber cuáles de ellos los aceptan.

Por último, hay una serie de comandos especiales llamados **funciones**. Estos comandos no pueden usarse por sí solos, sino que deben usarse dentro de una expresión numérica, ya que devuelven un valor a emplear dentro de ella.

- **RANDOM(expression)**: Devuelve un número aleatorio entre 0 y el valor indicado en **expression**.
- **RANDOM()** : Devuelve un número aleatorio entre 0 y 255. Es el equivalente a `RANDOM(255)`.
- **RANDOM(expression,expression)**: Devuelve un número aleatorio entre el valor indicado en el primer parámetro y el segundo, ambos inclusive.
- **INKEY()**: Se espera hasta que se pulse una tecla y devuelve el código de la tecla pulsada (solo teclado).
- **KEMPSTON()**: Devuelve los botones pulsados en un joystick Kempston conectado al Spectrum.
- **MIN(varexpression,varexpression)**: Acota el valor del primer parámetro al mínimo indicado por el segundo. Es decir, si el parámetro 1 es menor que el parámetro 2, se devuelve el parámetro 2, en otro caso se devuelve el 1.
- **MAX(varexpression,varexpression)**: Acota el valor del primer parámetro al máximo indicado por el segundo. Es decir, si el parámetro 1 es mayor que el parámetro 2, se devuelve el parámetro 2, en otro caso se devuelve el 1.
- **YPOS()**: Devuelve la fila actual en la que se encuentra el cursor en coordenadas 8x8 de la pantalla.
- **XPOS()**: Devuelve la columna actual en la que se encuentra el cursor en coordenadas 8x8 de la pantalla (Debido a la naturaleza de la fuente de ancho variable, el valor devuelto será la columna 8x8 donde esté actualmente el cursor).
- **LASTPOS(ID)**: Devuelve el índice de la última posición del array dado.

Así que, por ejemplo, `SET variable_no TO RANDOM(6)` asigna a la variable _variable_no_ un número aleatorio del 0 al 6. Y de la misma manera, podemos operar con ellos: `SET variable_no TO RANDOM(6) + @var + 1`

---

## Control de flujo y expresiones condicionales

Para controlar el flujo de ejecución, tenemos diferentes comandos, que describiré ahora:

- **GOTO ID**

Salta a la etiqueta _ID_.

- **GOSUB ID**

Salto de subrutina, hace un salto a la etiqueta _ID_, pero devuelve la ejecución a la instrucción siguiente al `GOSUB` en cuanto encuentre un comando `RETURN`.

- **RETURN**

Retorna al punto posterior a la llamada de la subrutina, ver `GOSUB`

- **IF condexpression THEN ... ENDIF**

Si la expresión condicional _condexpression_ resulta cierta, se imprime el texto y se ejecutan los comandos que haya desde `THEN` hasta `ENDIF`.

- **IF condexpression THEN ... ELSE ... ENDIF**

Si la expresión condicional _condexpression_ resulta cierta, se imprime el texto y se ejecutan los comandos que haya desde `THEN` hasta `ELSE`. En caso contrario, se imprime el texto y se ejecutan los comandos que haya desde `ELSE` hasta `ENDIF`

- **IF condexpression THEN ... ELSEIF condexpression THEN [... ELSEIF condexpression THEN] ... ELSE ... ENDIF**

Si la expresión condicional _condexpression1_ resulta cierta, se imprime el texto y se ejecutan los comandos que haya desde `THEN` hasta `ELSE`. En caso contrario, se
verifica si la expresión condicional _condexpression2_ se cumple, en cuyo caso se imprime el texto y se ejecutan los comandos que haya desde `ELSEIF` hasta el `ELSE` u otro `ELSEIF`. Se pueden encadenar varios `ELSEIF` hasta que se llegue a una última cláusula `ELSE`, que se ejecuta si ninguna de las condiciones anteriores se ha cumplido.

- **WHILE (condexpression) ... WEND**

Se repiten el texto y los comandos que haya hasta el `WEND` mientras la condición _condexpression_ evalúe a cierto. La evaluación se realiza al principio de cada iteración.

- **DO ... UNTIL (condexpression)**

Se repiten el texto y los comandos que haya desde `DO` hasta el `UNTIL` mientras la condición _condexpression_ evalúe a falso. La evaluación se realiza al final de cada iteración.

- **FOR variable = inicio TO fin [STEP paso] ... NEXT [variable]**

Bucle contado: repite el texto y los comandos hasta `NEXT` recorriendo _variable_ desde _inicio_ hasta _fin_. El `STEP` (paso) es **opcional** y por defecto vale `1`; puede ser negativo (`STEP -2`) para contar hacia atrás. El paso debe ser una **constante** (no una variable ni una constante `CONST`), porque el compilador necesita conocer la dirección del bucle. La variable del contador va **pelada** (como en `SET`/`LET`); dentro del cuerpo se lee su valor con `@variable`. El `NEXT` puede llevar opcionalmente el nombre de la variable (`NEXT i`), que debe coincidir. Los límites _inicio_ y _fin_ pueden ser expresiones (incluso variables); _fin_ se reevalúa en cada iteración. Si al empezar el contador ya ha pasado el límite, el bucle se ejecuta **cero veces** (semántica BASIC). Ejemplo:

```cyd
[[
DECLARE 0 AS i
FOR i = 1 TO 5           /* i = 1, 2, 3, 4, 5 */
  PRINT @i
NEXT
FOR i = 10 TO 0 STEP -2  /* cuenta atrás: 10, 8, 6, 4, 2, 0 */
  PRINT @i
NEXT
]]
```

El contador es un **byte** (0..255). El bucle está protegido internamente contra el desbordamiento del byte, de modo que `FOR i = 0 TO 255` y `FOR i = 10 TO 0 STEP -1` funcionan correctamente (no entran en bucle infinito). Ten en cuenta, eso sí, que los límites deben caber en un byte.

Como se puede ver, muchas de estas funciones se ejecutan dependiendo de si se cumple una condición. Por ejemplo:

```cyd
[[IF @var = 0 THEN GOTO salto ENDIF]]
```

Para que se ejecute el salto, tiene que cumplirse que la variable _var_ sea igual a cero. Esto es lo que se llama una expresión condicional.

Una condición es siempre una comparación entre dos expresiones numéricas:

- Igual que: `IF @variable = 0 THEN GOTO salto ENDIF`
- Mayor que: `IF @variable > 0 THEN GOTO salto ENDIF`
- Menor que: `IF @variable2 < @variable THEN GOTO salto ENDIF`
- Distinto de: `IF @variable <> 0 THEN GOTO salto ENDIF`
- Menor o igual que: `IF @variable <= 0 THEN GOTO salto ENDIF`
- Mayor o igual que: `IF @variable >= 0 THEN GOTO salto ENDIF`

Además, las condiciones se pueden combinar formando expresiones condicionales mediante operaciones lógicas. Por ejemplo:

```cyd
[[IF (@variable = 0 AND @variable2 = 1) AND NOT @variable3 = 1 THEN GOTO salto ENDIF]]
```

- Cond1 **AND** Cond2: Cierto si se cumple tanto Cond1 como Cond2.
- Cond1 **OR** Cond2: Cierto si se cumple Cond1 o Cond2.
- **NOT** Cond1: Cierto si la condición Cond1 es falsa.

Recuerdo de nuevo que los operadores lógicos de las expresiones condicionales **no son los mismos que los operadores binarios**.

Además, para aquellos que tengan nociones avanzadas de programación, las condiciones no son "cortocircuitantes", es decir, se evalúan todas las operaciones lógicas y comparaciones hasta el final.

---

## Asignaciones e indirección

Las asignaciones y expresiones numéricas ya las hemos visto en [su sección](#variables-y-expresiones-numéricas), pero vamos a explicar más detalladamente su funcionamiento con la indirección, lo cual merece una sección aparte.

La indirección se realiza poniendo entre corchetes simples una expresión numérica, por ejemplo `[@var+1]`. Lo que estamos queriendo decir es que **nos vamos a referir a la variable con el número calculado por la expresión numérica encerrada entre corchetes**. Vamos a verlo con ejemplos:

- `SET var to [2+2]`: indica que vamos a asignar a _var_ el contenido de la variable 2+2, es decir 4. Esto es equivalente a `SET var TO @4`, pero nos permite ir afianzando el concepto.
- `SET var TO [@indice]`: aquí es donde se muestra realmente la utilidad, ya que estamos indicando que guardamos en _var_ el contenido de la variable cuyo número corresponde con el contenido de la variable _indice_. Es decir, podemos cambiar de forma dinámica la variable a la cual hacemos la asignación.
- `SET var TO [@indice+2]`: la indirección soporta cualquier expresión numérica, esto significa que guardamos en _var_ el contenido de la variable que corresponda con el contenido de _indice_ más dos.
- `SET [var] TO 0`: La indirección también puede usarse en el lado izquierdo, y en este caso, no se soportan expresiones numéricas, solo el número o el identificador de la variable si se ha declarado. Esto significa "asigna cero a la variable cuyo índice corresponda con el contenido de la variable _var_".
- `INK [@var]`: La indirección también es soportada por aquellos comandos que admitan expresiones numéricas.
- `SET [@@var] TO 0`: Por completitud, ya que operamos con punteros, usando `@@` tenemos la operación complementaria a la indirección, es decir, devuelve el número de índice de una variable dada, con lo que en el ejemplo, la operación sería equivalente a `SET var TO 0`.

Si usamos los indicadores numéricos con las variables (p. ej. `@0`) no resulta muy útil. Su verdadera utilidad reside en usarlo con los identificadores de variables, tal que si tenemos:

```cyd
[[
DECLARE 20 AS var : DECLARE 10 AS index: SET index TO @@var : SET [index] TO 0
]]
```

Vemos que esto nos permite inicializar variables que vayamos a usar para indirección con el identificador de otra variable.

La indirección constituye una herramienta poderosa que nos permite implementar arrays en las variables, pero ¡ojo, que solo tenemos 256! Además, no hay que confundirlos con los arrays descritos en la siguiente sección, que son de una naturaleza diferente.

Por último, podemos realizar asignaciones múltiples mediante la siguiente construcción:

```cyd
[[
DECLARE 10 AS var
SET var TO {0, 1, 2, 3}
]]
```

Esto sería equivalente a:

```cyd
[[
SET 10 TO 0
SET 11 TO 1
SET 12 TO 2
SET 13 TO 3
]]
```

Es decir, podemos asignar de forma consecutiva una secuencia de valores a una secuencia de variables, comenzando por la variable indicada en el lado izquierdo. Lo cual permite asignar múltiples valores de forma consecutiva.

---

## Constantes

A lo largo del desarrollo, puede que necesitemos tener valores con una denominación significativa. De la misma forma que con las variables, podemos darles nombre con `CONST nombre = valor`, y luego usar `nombre` en su lugar. Por ejemplo:

```cyd
[[
  CONST maxBalas = 10      /* declaramos la constante maxBalas con valor 10 */
  PRINT maxBalas           /* imprimimos el valor 10 */
]]
```

Al contrario que las variables, podemos usar tantas constantes como queramos, ya que durante el proceso de compilación se sustituirán por su valor correspondiente.

El nombre de la constante no puede coincidir con el de otra variable, etiqueta o alguno de los comandos.

---

## Arrays o "secuencias"

En la sección anterior hemos descrito el uso de la indirección para usar las variables como un array, pero `CYD` también dispone de una forma alternativa de crear arrays de datos mediante el comando `DIM`, de tal manera que con `DIM nombre(tamaño)` declaramos un array de nombre `nombre` y tamaño `tamaño`. El tamaño de un array no puede ser mayor de 256 ni ser cero. Accedemos a cada uno de los elementos del array con la nomenclatura `nombre(pos)`, donde `pos` es el número de posición del elemento a acceder dentro del array, empezando desde cero. Vamos a verlo con ejemplos:

```cyd
[[
  DIM miArray(5)          /* Declaramos un array de 5 elementos del 0 al 4              */
  LET miArray(3) = 1      /* Asignamos 1 a la posición 3 del array, que sería la cuarta */
  PRINT miArray(3)         /* Imprimimos el valor almacenado en la posición 3           */
]]
```

Si intentamos acceder a una posición fuera del rango, el motor fallará y dará un error. Para saber cuál es la última posición accesible del array, tenemos la función `LASTPOS`:

```cyd
[[
  DIM miArray(5)          /* Declaramos un array de 5 elementos  */
  PRINT LASTPOS(miArray)  /* Devolvería 4                        */
]]
```

Asignar valores iniciales a un array se puede hacer de la siguiente forma: `DIM nombre_array(tamaño) = {valor1, valor2, ...}`. Siguiendo el ejemplo anterior:

```cyd
[[
  DIM miArray(5) = {1, 2, 3, 4, 5}   /* Asignamos valores al array */
  PRINT miArray(1)                   /* Esto imprimiría 2          */
]]
```

Las posiciones no inicializadas siempre tendrán valor 0 por defecto, con lo que podemos tener un array con más posiciones que valores. Lo contrario nos daría un error:

```cyd
[[
  DIM miArray(5) = {1, 2, 3}         /* Esto se permite  */
  DIM miArray(3) = {1, 2, 3, 4, 5}   /* Esto daría error */
]]
```

Por último, y como conveniencia, podemos dejar vacío el número de posiciones del array al declararlo con valores. El compilador creará un array de tantas posiciones como elementos haya en la inicialización:

```cyd
[[
  DIM miArray() = {1, 2, 3}  /* Esto se permite, miArray sería de 3 posiciones  */
  DIM miArray()              /* Esto daría error                                */
]]
```

Este tipo de arrays tiene una serie de limitaciones que hay que tener en cuenta a la hora de usarlos. La más evidente es que no pueden tener más de 256 elementos y son unidimensionales y no se pueden redimensionar.

Otra limitación es que no se pueden salvar ni recuperar los datos de estos arrays mediante `SAVE` y `LOAD` directamente. La única opción es mover los datos del array desde o hacia las variables y realizar las operaciones de grabar o recuperar en las mismas.

Por último, si se modifican los datos de un array, no se pueden recuperar los valores originales a menos que se haga una copia en otro array previamente.

## Datos inmutables (`DATA` / `READ` / `RESTORE` / `DATAEND()`)

Cuando lo que necesitamos es un bloque de datos de **solo lectura** (tablas, mapas, textos comprimidos byte a byte, secuencias…), `CYD` ofrece el mecanismo `DATA`, análogo al de BASIC. A diferencia de los arrays `DIM` —que son escribibles y están limitados a 256 elementos—, los `DATA` son **inmutables** y forman un **único flujo global** que puede llegar hasta **16 KB** (más de 16000 elementos). Al no modificarse nunca, ocupan **0 bytes de RAM en Dandanator/MLD** (se leen directamente de la flash).

Cada sentencia `DATA` añade sus bytes, en el orden en que aparecen en el fuente, a ese flujo global. Se leen secuencialmente con `READ`, que usa el mismo destino "pelado" que `SET`/`LET`:

```cyd
[[
  DECLARE 0 AS v

  DATA 10, 20, 30      /* estos cinco valores forman un único flujo:  */
  DATA 40, 50          /* 10, 20, 30, 40, 50                          */

  READ v               /* v = 10, y el cursor avanza      */
  READ [v]             /* destino indirecto (índice en v), como LET [v] */
]]
```

Hay un **único cursor global** que empieza al principio del flujo. `RESTORE` lo rebobina al principio, y `RESTORE etiqueta` lo coloca en el **primer `DATA` que aparezca tras esa etiqueta** (misma semántica que el `RESTORE línea` de BASIC; se reutilizan las etiquetas `LABEL`):

```cyd
[[
  DECLARE 0 AS v

  DATA 11, 22, 33
  LABEL segundo
  DATA 44, 55

  RESTORE segundo      /* el cursor se coloca en el '44' */
  READ v               /* v = 44                        */
]]
```

La función `DATAEND()` devuelve `1` si el cursor ha llegado al final del flujo y `0` en caso contrario. Es útil para recorrer todos los datos con un bucle (nótese que es una función, con paréntesis, y que para usarla como condición se compara, p. ej. `DATAEND() = 0`):

```cyd
[[
  DECLARE 0 AS v

  DATA 65, 66, 67

  WHILE (DATAEND() = 0)  /* mientras no lleguemos al final */
    READ v
    CHAR @v              /* imprime el carácter A, B, C    */
  WEND
]]
```

Consideraciones a tener en cuenta:

- Los `DATA` **no se ejecutan**: pueden colocarse en cualquier punto del guion (el compilador los recoge todos y los saca del flujo de código). Por claridad conviene agruparlos.
- **Cinta sin fin**: leer más allá del final rebobina automáticamente el cursor al principio del flujo (no da error). Usa `DATAEND()` si quieres detectar el final y parar.
- Los valores son constantes de byte (aceptan las mismas expresiones y constantes con nombre que la inicialización de un `DIM`).
- Si un programa no usa `DATA`, los opcodes correspondientes se eliminan del intérprete (coste 0).

---

## Constantes anchas (`WORD` / `DWORD` / cadenas)

`CYD` trabaja con bytes, pero a menudo necesitas colocar en memoria valores de **16 bits** (0..65535) o **32 bits** (compatibles con la librería `math16_32`), o el código de los caracteres de una **cadena**. Para eso están las constantes anchas: valores que el compilador expande a una secuencia **fija de bytes consecutivos en formato _little-endian_** (byte bajo primero). Todo ocurre en tiempo de compilación: **no añaden ningún runtime**.

Se pueden usar en tres sitios: en `DATA`, en la inicialización de un `DIM` y en `LET`/`SET` de una variable.

- **Autodetección por magnitud** (solo en `DATA` y `DIM`): un valor de 0 a 255 ocupa 1 byte, de 256 a 65535 ocupa 2 bytes y de 65536 en adelante ocupa 4 bytes, automáticamente.
- **Marcadores `WORD` y `DWORD`**: fuerzan 2 o 4 bytes aunque el valor quepa en menos (`WORD 5` = 2 bytes). `WORD` no admite valores mayores de 16 bits y `DWORD` no admite mayores de 32 bits.
- **Cadenas** `"..."`: se expanden a los códigos de sus caracteres (sin terminador; tú conoces la longitud porque la escribiste). Una cadena se cierra en la misma línea y no puede contener `"` ni `]]`; una comilla sin cerrar da el error `Unterminated string`.

```cyd
[[
  DATA WORD 1000, 5, "HI"         /* 2 bytes + 1 byte + 2 bytes */
  DIM tabla() = { DWORD 100000, 42 }  /* 4 bytes + 1 byte -> array de 5 bytes */
]]
```

Los arrays quedan **byte a byte** (_byte-plano_): no hay acceso "ancho" a un array, eres tú quien recompone el valor leyendo los bytes que necesites (con `math16_32` si vas a operar).

En `LET`/`SET`, el ancho lo marca **siempre la palabra clave** (`WORD`/`DWORD`) o la cadena; los bytes se escriben en la variable de destino y las siguientes consecutivas. Aquí **no hay autodetección** (el número de variables ocupadas debe conocerse al compilar, así que un `LET v = 1000` sin marcador seguiría siendo de 1 byte y daría error por no caber):

```cyd
[[
  DECLARE 0 AS puntos     /* ocupará las variables 0 y 1 */
  DECLARE 2 AS nombre     /* ocupará las variables 2 y 3 */
  LET puntos = WORD 1000  /* var 0 = byte bajo (232), var 1 = byte alto (3) */
  LET nombre = "AB"       /* var 2 = cód. 'A', var 3 = cód. 'B'             */
]]
```

Solo se admite destino **directo** (índices consecutivos conocidos): la indirección `LET [v]` no se puede usar con constantes anchas.

---

## Literales cómodos (carácter, rangos, repetición)

Para no memorizar códigos ni escribir secuencias largas a mano, `CYD` ofrece varios literales que el compilador expande en tiempo de compilación (0 runtime):

- **Literal de carácter `'A'`** → el **código de glifo** del carácter. Vale en cualquier sitio donde vaya un número (`DATA`, `DIM`, `LET`, expresiones, `CASE`…). Ej.: `LET tecla = 'A'` equivale a `LET tecla = 65`.
- **Rangos `{a..b}`** → la secuencia de bytes `a, a+1, …, b` (o descendente si `a > b`). Los extremos son constantes de byte y admiten caracteres: `'A'..'Z'`. Ej.: `DIM cuenta() = { 1..8 }`.
- **Repetición `{ v REPEAT n }`** → `n` copias de `v` (que puede ser un valor, una constante ancha, una cadena o un rango). Ej.: `DIM buffer() = { 0 REPEAT 16 }` (dieciséis ceros).

Rangos y repetición solo tienen sentido en contextos de **lista** (`DATA`, inicialización de `DIM`), y se combinan entre sí: `DATA 255 REPEAT 4, 1..3, 'A'`.

---

## Listado de comandos

Antes de describir los comandos, vamos a hablar resumidamente de la leyenda utilizada:

- **ID** es un identificador y es una cadena de cifras, letras o subrayado que empieza por una letra o un subrayado. No se admiten letras acentuadas ni la ñ.
- **expression** es una expresión numérica sin variables. Es un número en decimal o hexadecimal, pero también se admiten operaciones aritméticas simples que serán calculadas en tiempo de compilación.
- **varexpression**, expresión numérica tal y como es descrita en su [sección](#variables-y-expresiones-numéricas) correspondiente. Puede contener variables con `@` e indirecciones.
- **condexpression**, expresión condicional tal y como es descrita en su [sección](#control-de-flujo-y-expresiones-condicionales) correspondiente. Consiste en una comparación o varias comparaciones con operaciones lógicas entre las mismas.
- **varID**, identificador de variable, puede ser una _expression_ si usamos su índice numérico o un _ID_ si lo hemos declarado así con `DECLARE`.

---

Este es el listado completo de comandos:

### INCLUDE "ruta/al/archivo.cyd"

Directiva de compilación que inserta otro fichero `.cyd` en el punto actual. Debe usarse dentro de bloques `[[ ]]`. Se resuelve antes del parseo, admite inclusiones anidadas y previene referencias circulares.

### LABEL ID

Declara la etiqueta _ID_ en este punto. Todos los saltos con referencia a esta etiqueta dirigirán la ejecución a este punto.

### #ID

Versión resumida para declarar la etiqueta _ID_, de tal manera que `#LabelId` es lo mismo que `LABEL LabelId`.

### DECLARE expression AS ID

Declara el identificador _ID_ como un símbolo que representa a la variable _expression_ en su lugar.

### CONST ID = expression

Declara la constante _ID_ con el valor de _expression_.

### DIM ID(expression)

Crea un array de nombre _ID_ con tantos elementos como se indique en _expression_. El número de elementos no puede ser mayor de 256.

### DIM ID(expression) = {expression, expression...}

Igual que [DIM ID(expression)](#dim-idexpression), pero asignando valores separados por comas. Los elementos pueden ser constantes de byte, **constantes anchas** (`WORD`/`DWORD` o autodetectadas) o cadenas; el array queda byte a byte (ver [Constantes anchas](#constantes-anchas-word--dword--cadenas)).

### DATA expression, expression...

Añade los valores al flujo global de datos inmutables de solo lectura, en el orden en que aparecen en el fuente. Todas las sentencias `DATA` del guion forman un único flujo (máximo 16 KB). No se ejecutan; el compilador las extrae del código. Cada elemento puede ser una constante de byte, una **constante ancha** (`WORD`/`DWORD` o autodetectada por magnitud) o una cadena; ver [Constantes anchas](#constantes-anchas-word--dword--cadenas).

### READ varID

Lee el siguiente byte del flujo de datos a la variable _varID_ y avanza el cursor.

### READ [varID]

Igual que [READ varID](#read-varid), pero el destino es la variable cuyo índice corresponde con el contenido de _varID_ (destino indirecto).

### RESTORE

Rebobina el cursor del flujo de datos al principio.

### RESTORE ID

Coloca el cursor del flujo de datos en el primer `DATA` que aparezca tras la etiqueta _ID_ en el fuente.

### DATAEND()

Devuelve `1` si el cursor del flujo de datos ha llegado al final, `0` en caso contrario.

### GOTO ID

Salta a la etiqueta _ID_.

### GOSUB ID

Salto de subrutina, hace un salto a la etiqueta _ID_, pero vuelve al siguiente comando en cuanto encuentra un comando `RETURN`.

El intérprete guarda la dirección de vuelta en una pila con sitio para unos 250 `GOSUB` anidados, y no la comprueba. Por eso:

- Una subrutina debe terminar siempre con `RETURN`. Si sale con `GOTO` (por ejemplo, volviendo a la localidad), su dirección de vuelta se queda en la pila; al repetirlo unos cientos de veces, la pila invade la memoria de las variables y el juego se cuelga o se reinicia.
- A una subrutina solo se debe llegar con `GOSUB`, `OPTION GOSUB` o los `THEN GOSUB` de `CHOOSE`. Si se entra con `GOTO`, o cayendo desde el código que tiene encima (por ejemplo, al incluir un fichero de subrutinas al principio sin un `GOTO` que las salte), su `RETURN` no tiene adónde volver.

El compilador analiza el flujo del programa y avisa de los dos casos (`WARNING [CODEGEN]`) con la línea donde ocurren; se desactiva con `--no-warn-gosub`. Para comprobarlo también al ejecutar, compila con `--debug-stack` (ver [Códigos de error](#códigos-de-error)).

También avisa de un `GOSUB` a una etiqueta que nunca llega a un `RETURN`, como un `CHOOSE IF WAIT ... THEN GOSUB` a un lugar normal del juego: ahí hace falta `GOTO`. Cada aviso sale aunque haya otro error de este tipo en el guion, así que no hace falta corregir uno para ver el siguiente.

### RETURN

Retorna al punto posterior a la llamada de la subrutina, ver `GOSUB`. Si no hay ningún `GOSUB` pendiente, el resultado es imprevisible.

### IF condexpression THEN ... ENDIF

Si la expresión condicional _condexpression_ resulta cierta, se imprime el texto y se ejecutan los comandos que haya desde `THEN` hasta `ENDIF`.

### IF condexpression THEN ... ELSE ... ENDIF

Si la expresión condicional _condexpression_ resulta cierta, se imprime el texto y se ejecutan los comandos que haya desde `THEN` hasta `ELSE`. En caso contrario, se imprime el texto y se ejecutan los comandos que haya desde `ELSE` hasta `ENDIF`

### IF condexpression1 THEN ... ELSEIF condexpression2 THEN ... ELSE ... ENDIF

Si la expresión condicional _condexpression1_ resulta cierta, se imprime el texto y se ejecutan los comandos que haya desde `THEN` hasta `ELSE`. En caso contrario, se
verifica si la expresión condicional _condexpression2_ se cumple, en cuyo caso se imprime el texto y se ejecutan los comandos que haya desde `ELSEIF` hasta el `ELSE` u otro `ELSEIF`. Se pueden encadenar varios `ELSEIF` hasta que se llegue a una última cláusula `ELSE`, que se ejecuta si ninguna de las condiciones anteriores se ha cumplido.

### WHILE (condexpression) ... WEND

Se repiten el texto y los comandos que haya hasta el `WEND` mientras la condición _condexpression_ evalúe a cierto. La evaluación se realiza al principio de cada iteración.

### DO ... UNTIL (condexpression)

Se repiten el texto y los comandos que haya desde `DO` hasta el `UNTIL` mientras la condición _condexpression_ evalúe a falso. La evaluación se realiza al final de cada iteración.

### SELECT varexpression ... CASE valor[,valor...] ... [CASE ELSE ...] ENDSELECT

Selección múltiple: evalúa _varexpression_ y ejecuta la rama del `CASE` cuyo valor coincida (`CASE 1, 2, 3` = varios valores para la misma rama). `CASE ELSE` (opcional) es la rama por defecto. **Sin _fall-through_**: al acabar una rama, salta al final (semántica BASIC). El sujeto se reevalúa en cada comparación (como el límite del `FOR`), así que conviene que sea una variable o una expresión sin efectos secundarios. Ver [control de flujo](#control-de-flujo-y-expresiones-condicionales).

### ENUM [nombre] { A, B=valor, C, ... }

Declara constantes secuenciales (como varios `CONST`): autoincremento desde 0, o desde el último valor explícito (estilo C). `ENUM { NORTE, SUR, ESTE }` → 0, 1, 2. Los nombres son **constantes globales**; el _nombre_ opcional es solo agrupación/legibilidad. Los valores explícitos deben ser literales numéricos.

### SWAP varID, varID

Intercambia el contenido de dos variables sin usar una temporal. Operandos **pelados** (son destinos). También admite destino **indirecto** en cada lado: `SWAP [a], [b]`, `SWAP a, [b]`.

### FOR varID = varexpression TO varexpression [STEP expression] ... NEXT [varID]

Bucle contado: recorre _varID_ desde el valor inicial hasta el final. `STEP` es opcional (por defecto `1`) y debe ser una **constante** (puede ser negativa). El contador es un byte y va pelado; en el cuerpo se lee con `@varID`. Si el inicio ya ha pasado el límite, se ejecuta cero veces. Ver la sección de [control de flujo](#control-de-flujo-y-expresiones-condicionales) para más detalles.

### SET varID TO varexpression

Asigna el valor de _varexpression_ a la variable _varID_.

### SET varID TO WORD expression / DWORD expression / "cadena"

Asigna una **constante ancha** a _varID_ y las variables consecutivas: `WORD` escribe 2 bytes (little-endian), `DWORD` 4 bytes y una cadena sus códigos de carácter. Ver [Constantes anchas](#constantes-anchas-word--dword--cadenas). (También válido con `LET varID = ...`.)

### SET [varID] TO varexpression

Asigna el valor de _varexpression_ a la variable cuyo índice corresponde con el contenido de _varID_.

### SET varID TO {varexpression1, varexpression2,...}

Asigna el valor de _varexpression1_ a la variable _varID_,  _varexpression2_ a la variable _varID_+1, y así.

### SET [varID] TO {varexpression1, varexpression2,...}

Asigna el valor de _varexpression1_ a la variable cuyo índice corresponde con el contenido de _varID_, _varexpression2_ a la variable cuyo índice corresponde con el contenido de _varID_+1, y así.

### LET varID = varexpression

Asigna el valor de _varexpression_ a la variable _varID_.

### LET [varID] = varexpression

Asigna el valor de _varexpression_ a la variable cuyo índice corresponde con el contenido de _varID_.

### LET varID = {varexpression1, varexpression2,...}

Asigna el valor de _varexpression1_ a la variable _varID_,  _varexpression2_ a la variable _varID_+1, y así.

### LET [varID] = {varexpression1, varexpression2,...}

Asigna el valor de _varexpression1_ a la variable cuyo índice corresponde con el contenido de _varID_, _varexpression2_ a la variable cuyo índice corresponde con el contenido de _varID_+1, y así.

### LET varID += varexpression

Incrementa la variable _varID_ en el valor de _varexpression_. Equivalente a `LET varID = @varID + varexpression`.

### LET [varID] += varexpression

Incrementa la variable cuyo índice corresponde con el contenido de _varID_ en el valor de _varexpression_.

### LET arrayID(varexpression) += varexpression

Incrementa el elemento de la posición _varexpression_ del array _arrayID_ en el valor de la segunda _varexpression_.

### LET varID -= varexpression

Decrementa la variable _varID_ en el valor de _varexpression_. Equivalente a `LET varID = @varID - varexpression`.

### LET [varID] -= varexpression

Decrementa la variable cuyo índice corresponde con el contenido de _varID_ en el valor de _varexpression_.

### LET arrayID(varexpression) -= varexpression

Decrementa el elemento de la posición _varexpression_ del array _arrayID_ en el valor de la segunda _varexpression_.

### END

Finaliza la aventura y reinicia el ordenador.

### CLEAR

Borra el área de texto definida.

### CENTER

Pone el cursor de impresión en el centro de la línea.

### WAITKEY

Espera la pulsación de la tecla de aceptación para continuar, presentando un icono animado de espera. Ideal para separar párrafos o pantallas.

### OPTION GOTO ID

Crea un punto de opción que el usuario puede seleccionar (ver `CHOOSE`). Si confirma esta opción, salta a la etiqueta _ID_. Si se borra la pantalla, el punto de opción se elimina y solo se permiten 32 como máximo en una pantalla. Los puntos de opción se van acumulando en orden de declaración en una lista que será recorrida de acuerdo a la pulsación de las teclas de manejo, y en el mismo orden en el que se declararon los puntos de opción. Si resulta la opción seleccionada en el menú, el valor devuelto por `OPTIONVAL()` es su posición dentro de la lista de opciones del menú.

### OPTION GOSUB ID

Crea un punto de opción que el usuario puede seleccionar (ver `CHOOSE`). Si confirma esta opción, hace un salto de subrutina a la etiqueta _ID_, volviendo después del `CHOOSE` cuando encuentra un `RETURN`. Si se borra la pantalla, el punto de opción se elimina y solo se permiten 32 como máximo en una pantalla. Los puntos de opción se van acumulando en orden de declaración en una lista que será recorrida de acuerdo a la pulsación de las teclas de manejo, y en el mismo orden en el que se declararon los puntos de opción. Si resulta la opción seleccionada en el menú, el valor devuelto por `OPTIONVAL()` es su posición dentro de la lista de opciones del menú.

### OPTION VALUE(varexpression) GOTO ID

Funciona igual que `OPTION GOTO ID`, pero le asignamos un valor específico que será lo que devuelva `OPTIONVAL()` si resulta la opción elegida en el menú.

### OPTION VALUE(varexpression) GOSUB ID

Funciona igual que `OPTION GOSUB ID`, pero le asignamos un valor específico que será lo que devuelva `OPTIONVAL()` si resulta la opción elegida en el menú.

### CHOOSE

Detiene la ejecución y permite al jugador seleccionar una de las opciones que haya en este momento en pantalla. Realizará el salto a la etiqueta indicada en la opción correspondiente.
La selección se realiza con las teclas **O** y **P** para "desplazamiento horizontal" y **Q** y **A** para desplazamiento vertical. También se pueden usar las direcciones correspondientes del joystick Kempston y las teclas del cursor.
Cuando se pulsan las teclas, un puntero se desplaza sobre la lista de opciones realizando incrementos o decrementos de acuerdo a la configuración actual del mismo (ver [MENUCONFIG](#menuconfig-varexpression-varexpression)). Por defecto, solo tiene configurado un desplazamiento vertical con las teclas **Q** y **A** o **arriba** y **abajo** en el joystick Kempston o teclas de cursor. Las teclas se pueden cambiar con [MENUKEY](#menukey-varexpression-varexpression), y [MENUJOY](#menujoy-varexpression) añade un joystick Sinclair o de cursor. Es responsabilidad del usuario colocar los puntos de opción en pantalla de una forma coherente al movimiento del menú configurado.

Recuerda que si se borra la pantalla antes de este comando, perderás las opciones y dará un error de sistema.

### CHOOSE IF WAIT expression THEN GOTO ID

Funciona exactamente igual que `CHOOSE`, pero con la salvedad de que se declara un tiempo límite; si se agota sin seleccionar ninguna opción, salta a la etiqueta _ID_.
El tiempo límite tiene como máximo 65535 (16 bits).

### CHOOSE IF WAIT expression THEN GOSUB ID

Igual que el anterior, pero al agotarse el tiempo hace un salto de subrutina a la etiqueta _ID_. Su `RETURN`, como el de una opción `OPTION GOSUB`, vuelve al comando siguiente al `CHOOSE`. Es útil, por ejemplo, para que los enemigos ataquen si el jugador se queda quieto.

### CHOOSE IF CHANGED THEN GOSUB ID

Funciona exactamente igual que `CHOOSE`, pero se hace un salto de subrutina a la etiqueta _ID_ cada vez que se cambia de opción. Por tanto, es recomendable que se haga un `RETURN` lo antes posible para evitar lentitud. Para saber la opción elegida y el número de opciones total de nuestro menú, podemos usar las funciones `OPTIONSEL()` y `NUMOPTIONS` respectivamente.

### OPTIONSEL()

_Función_ que devuelve la opción actualmente seleccionada en el menú actualmente activo. Si no tenemos un menú activo, el resultado de esta función está indefinido.

### NUMOPTIONS()

_Función_ que devuelve el número de opciones del menú actualmente activo. Si no tenemos un menú activo, el resultado de esta función está indefinido.

### OPTIONVAL()

_Función_ que devuelve el valor asignado a la opción seleccionada y aceptada en el menú, solo se actualiza cuando una opción es elegida y se sale del menú.

### CLEAROPTIONS

Elimina las opciones almacenadas en el menú.

### MENUCONFIG varexpression, varexpression, varexpression, varexpression

Configura el menú de opciones. Los parámetros que se pueden configurar son los siguientes:

- El primer parámetro determina el incremento o decremento del número de opción seleccionado cuando pulsamos **P** y **O** respectivamente (o las teclas de izquierda y derecha del cursor o del joystick).
- El segundo parámetro determina el incremento o decremento del número de opción seleccionado cuando pulsamos **A** y **Q** respectivamente (o las teclas de arriba y abajo del cursor o del joystick).
- El tercer parámetro es la opción que se seleccionará al principio cuando se inicie el menú con `CHOOSE`. El valor por defecto es cero (la primera opción registrada).
- El cuarto parámetro, si es cero no muestra el icono de selección y si es distinto de cero, lo muestra.

El comportamiento al iniciarse el intérprete es como si se hubiese ejecutado `MENUCONFIG 0,1,0,1`.
**Si se cambia la configuración para un menú, es recomendable hacerlo lo primero, antes de situar las opciones.**

### MENUCONFIG varexpression, varexpression, varexpression

Si se omite el cuarto parámetro, `MENUCONFIG x,y,d` equivale a `MENUCONFIG x,y,d,1`.

### MENUCONFIG varexpression, varexpression

Si se omiten el tercer y cuarto parámetros, `MENUCONFIG x,y` equivale a `MENUCONFIG x,y,0,1`.

### MENUKEY varexpression, varexpression

Cambia la tecla de una acción de los menús. El primer parámetro es la acción y el segundo, la tecla:

| Acción | Qué hace | Tecla al arrancar |
|--------|----------|-------------------|
| 0 | arriba | `Q` |
| 1 | abajo | `A` |
| 2 | izquierda | `O` |
| 3 | derecha | `P` |
| 4 | seleccionar | `SPACE` |

La tecla es el código que devuelve `INKEY`, así que la forma natural de redefinirla es preguntársela al jugador con `INKEY(0)`. Con 0, la acción se queda sin tecla. La tecla anterior deja de funcionar.

Afecta a todo lo que espera al jugador: los menús de `CHOOSE`, `WAITKEY`, `PAUSE` y la pausa de página. Además de las teclas que se configuren, siempre funcionan las teclas de cursor, `ENTER` para seleccionar y el joystick Kempston, así que el jugador nunca se queda sin poder manejar el menú.

Una acción fuera de 0 a 4 es un error de compilación si es una constante; si se calcula al ejecutar, la sentencia no hace nada.

La configuración vive en el intérprete, no en las variables: no ocupa ninguna, no se graba con la partida (`SAVE`, `RAMSAVE`) y el guion no puede leerla. Vuelve a las teclas de arranque al cargar el programa de nuevo.

```
[[
    /* tmp es una variable temporal cualquiera */
    ]]Arriba: [[ LET tmp = INKEY(0) : MENUKEY 0, @tmp : CHAR @tmp : NEWLINE
    ]]Abajo: [[  LET tmp = INKEY(0) : MENUKEY 1, @tmp : CHAR @tmp : NEWLINE
]]
```

### MENUJOY varexpression

Elige el joystick que va por el teclado, que funciona a la vez que las teclas de [MENUKEY](#menukey-varexpression-varexpression):

| Tipo | Joystick | Arriba | Abajo | Izquierda | Derecha | Disparo |
|------|----------|--------|-------|-----------|---------|---------|
| 0 | ninguno (al arrancar) | | | | | |
| 1 | Sinclair, puerto 1 | `9` | `8` | `6` | `7` | `0` |
| 2 | Sinclair, puerto 2 | `4` | `3` | `1` | `2` | `5` |
| 3 | cursor (Protek, AGF) | `7` | `6` | `5` | `8` | `0` |

Para el Spectrum, estos joysticks son teclas del teclado, y los dos tipos usan las mismas teclas con significados distintos: por eso hay que elegir uno. El Kempston no necesita `MENUJOY`: se lee aparte y funciona siempre.

Un tipo fuera de 0 a 3 es un error de compilación si es una constante; si se calcula al ejecutar, cuenta como 0. Igual que `MENUKEY`, no ocupa variables ni se graba con la partida.

```
[[
    OPTION GOTO SinJoy   ]]Teclado o Kempston[[
    OPTION GOTO Sinclair ]]Sinclair[[
    OPTION GOTO Cursor   ]]Cursor[[
    CHOOSE
#SinJoy
    MENUJOY 0 : GOTO Menu
#Sinclair
    MENUJOY 1 : GOTO Menu
#Cursor
    MENUJOY 3 : GOTO Menu
]]
```

### CHAR varexpression

Imprime el carácter indicado con su número correspondiente.

### REPCHAR expression, expression

Imprime el carácter indicado en el primer parámetro tantas veces como número se indique en el segundo parámetro. Ambos valores tienen un tamaño de 1 byte, es decir, van del 0 al 255. Además, si el número de veces es cero, el carácter se repetirá 256 veces en lugar de ninguna.

### TAB expression

Imprime tantos espacios como los indicados en el parámetro. Es el equivalente a `REPCHAR 32, expression`, pero ocupa menos memoria.

### PRINT varexpression

Imprime el valor numérico indicado.

### PAGEPAUSE expression

Controla si al rellenar por completo el área de texto actual, debe solicitar continuar al jugador, presentando un icono animado de espera (parámetro \<> 0) o hace un desplazamiento hacia arriba del texto y sigue imprimiendo (parámetro = 0).

### INK varexpression

Define el valor del color de los caracteres (tinta). Valores de 0-7, correspondientes a los colores del Spectrum. En ZX-V y en la web, de 0 a 15: de 8 a 15 son los colores brillantes, independientes de `BRIGHT` (ver [Target ZX-V](#target-zx-v)).

### PAPER varexpression

Define el valor del color del fondo (papel). Valores de 0-7, correspondientes a los colores del Spectrum. En ZX-V y en la web, de 0 a 15, como `INK`.

### BORDER varexpression

Define el color del borde, valores 0-7. En ZX-V y en la web, de 0 a 15 (ver [Target ZX-V](#target-zx-v)).

### BRIGHT varexpression

Activa o desactiva el brillo (0 desactivado, 1 activado).

### FLASH varexpression

Activa o desactiva el parpadeo (0 desactivado, 1 activado).

### NEWLINE expression

Imprime tantos saltos de línea como el número indicado en el parámetro (0 es 256)

### NEWLINE

Equivalente a `NEWLINE 1`.

### BACKSPACE expression

Retrasa el cursor de impresión tantas posiciones como las indicadas en el parámetro (0 es 256), eliminando el carácter en la nueva posición y sustituyéndolo por un espacio. El tamaño de carácter que se usará es el del espacio (número 32).
Hay que tener en cuenta que si se usan caracteres de distintos tamaños al del espacio, esta operación no funcionará bien.

### BACKSPACE

Equivalente a `BACKSPACE 1`.

### SFX varexpression

Si se ha cargado un fichero de efectos de sonido, reproduce el efecto indicado.
Si no se ha cargado dicho fichero, el comando es ignorado.

### SAMPLE varexpression

**Solo ZX-V y web.** Toca la muestra indicada, el fichero `NNN.wav` de la carpeta de
`-smp`, a su altura y sin esperar a que acabe: el guion sigue mientras suena, a la vez
que la música y que otras muestras (hay hasta 12 a la vez). Si no existe esa muestra,
el comando es ignorado.

Al compilar, las muestras se pasan a mono y se guardan en PCM de 8 bits; si en total
no caben en los 96 KB de la memoria de sonido de ZX-V, todas en ADPCM, que ocupa la
cuarta parte (con algo menos de calidad). Si tampoco caben así, es un error de
compilación. Se cargan todas al arrancar la aventura.

### SAMPLE varexpression, varexpression, varexpression

**Solo ZX-V y web.** Como el anterior, con el volumen (de 0 a 64; sin él, 64) y el
panorama (0 a la izquierda, 128 en el centro, 255 a la derecha; sin él, 128).

```
SAMPLE 3, 40, 255      /* la muestra 003.wav, algo más baja, por la derecha */
```

### AYFX varexpression

**Solo ZX-V y web.** Toca el efecto indicado del banco AYFX (`.afb`, el formato de AYFX
Editor) que se pasa al compilar con `-afb`, sin esperar a que acabe. Suena en los
canales del segundo AY, así que la música, que va en el primero, no se interrumpe;
si los tres están ocupados, sustituye al efecto que lleva más tiempo sonando. Sin
banco, el comando es ignorado. Con una canción TurboSound, que también usa el
segundo AY, el efecto tapa uno de sus canales mientras suena y después la canción
sigue en él.

### PICTURE varexpression

Carga en el buffer la imagen indicada como parámetro. Por ejemplo, si se indica 3, cargará el fichero `003.CSC`.
La imagen no se muestra, lo que permite controlar cuándo se realiza la carga del fichero.

### DISPLAY varexpression

Muestra el contenido actual del buffer en pantalla. Si todavía no se ha cargado ninguna imagen con `PICTURE`, no hace nada.
El parámetro indica si se muestra o no la imagen, con un 0 no se muestra, y con un valor distinto de cero, sí.
Se muestran tantas líneas como se hayan definido en la imagen correspondiente y el contenido de la pantalla será sobrescrito.

### BLIT varexpression, varexpression, varexpression, varexpression AT varexpression, varexpression

Copia una parte de la imagen cargada en el buffer a la pantalla.
Definimos con los parámetros un rectángulo dentro del buffer que se copiará en la pantalla a partir de la posición indicada.

Los parámetros, por orden, son:

- Columna origen del rectángulo a copiar desde el buffer.
- Fila origen del rectángulo a copiar desde el buffer.
- Ancho del rectángulo a copiar desde el buffer.
- Alto del rectángulo a copiar desde el buffer.
- Columna destino en pantalla.
- Fila destino en pantalla.

La unidad de medida empleada en todos los parámetros es el carácter 8x8 y todos ellos aceptan variables.

El rectángulo de origen tiene que estar dentro de la imagen cargada: la parte que se salga no se recorta, y se dibuja lo que haya en memoria a continuación del buffer.

### WAIT expression

Realiza una pausa. El parámetro es el número de "fotogramas" (50 por segundo) a esperar, y es un número de 16 bits.

### PAUSE expression

Igual que `WAIT`, pero con la salvedad de que el jugador puede abortar la pausa con la pulsación de la tecla de confirmación.

### TYPERATE expression

Indica la pausa que debe haber entre la impresión de cada carácter. Mínimo 0, máximo 65535. Es un bucle de espera, no va por fotogramas: cada unidad son 31 ciclos de reloj (unos 9 µs), así que la pausa se nota a partir de unos miles; con `TYPERATE 10000` se imprimen unos 11 caracteres por segundo.

Antes de la versión 1.7.0, `TYPERATE` usaba los dos bytes del valor al revés: `TYPERATE 100` esperaba como el `TYPERATE 25600` de ahora. Para que un juego antiguo vaya a la misma velocidad, multiplica el valor por 256.

### MARGINS expression, expression, expression, expression

Define el área de pantalla donde se escribirá el texto. Los parámetros, por orden, son:

- Columna inicial.
- Fila inicial.
- Ancho (en caracteres).
- Alto (en caracteres).

Los tamaños y posiciones siempre se definen como si fuesen caracteres 8x8.

### FADEOUT expression, expression, expression, expression

Hace un fundido en negro en el área de pantalla definida por los parámetros que, por orden, son:

- Columna inicial.
- Fila inicial.
- Ancho (en caracteres).
- Alto (en caracteres).

Los tamaños y posiciones siempre se definen como si fuesen caracteres 8x8. La parte del área que quede fuera de la pantalla no se toca, y con un ancho o un alto de 0 no hace nada.

### FADEOUT varexpression

**Solo ZX-V y web.** Funde toda la pantalla a negro cambiando la paleta, en el número de
frames indicado (50 por segundo), y espera a que acabe. La pantalla se queda en
negro hasta un `FADEIN`, aunque se escriba o se dibuje en ella, así que se puede
preparar la escena siguiente sin que se vea. Con 0, el cambio es inmediato.

```
FADEOUT 25 : CLEAR : PICTURE 2 : DISPLAY 2 : FADEIN 25
```

### FADEIN varexpression

**Solo ZX-V y web.** Devuelve la pantalla de negro a sus colores en el número de frames
indicado, después de un `FADEOUT` de un valor, y espera a que acabe. Sin un
`FADEOUT` antes, no hace nada.

### PALETTE varexpression, varexpression, varexpression, varexpression

**Solo ZX-V y web.** Cambia el color indicado (0-15) por el que forman sus componentes
roja, verde y azul (cada una de 0 a 255). Cambia al momento todo lo que haya en
pantalla con ese color, texto incluido. Los colores de una imagen PNG con paleta
propia sustituyen a estos mientras se ve; una imagen sin paleta devuelve los de la
aventura.

```
PALETTE 3, 255, 128, 0 : INK 3     /* el magenta pasa a ser naranja */
```

### AT varexpression, varexpression

Sitúa el cursor en una posición dada, relativa al área definida por el comando `MARGINS`.
Los parámetros, por orden, son:

- Columna relativa al origen del área de texto.
- Fila relativa al origen del área de texto.

Las posiciones se asumen en tamaño de carácter 8x8.

### FILLATTR varexpression, varexpression, varexpression, varexpression, varexpression

Rellenamos en pantalla un rectángulo con un valor de atributos determinado. Los píxeles no se alteran.
Los parámetros, por orden, son:

- Columna origen del rectángulo a rellenar.
- Fila origen del rectángulo a rellenar.
- Ancho del rectángulo a rellenar.
- Alto del rectángulo a rellenar.
- Valor de atributos en formato de pantalla de Spectrum, es decir, un byte con bits en formato FBPPPIII (F = Flash, B = Brillo, P = Papel, I = Tinta).

La parte del rectángulo que quede fuera de la pantalla no se rellena, y con un ancho o un alto de 0 no hace nada.

### PUTATTR varexpression, varexpression AT varexpression, varexpression

Ponemos los atributos de un carácter 8x8 en pantalla con unos valores determinados. Los píxeles no se alteran.
Los parámetros, por orden, son:

- Valor de atributos en formato de pantalla de Spectrum, es decir, un byte con bits en formato FBPPPIII (F = Flash, B = Brillo, P = Papel, I = Tinta).
- Máscara a aplicar sobre los atributos ya existentes en pantalla. Si el bit es cero, conservamos el de la pantalla, y si es uno usamos el nuevo valor.
- Columna del carácter 8x8.
- Fila del carácter 8x8.

### PUTATTR varexpression AT varexpression, varexpression

Equivalente a `PUTATTR varexpression, 0xFF AT varexpression, varexpression`

### GETATTR (varexpression, varexpression)

_Función_ que devuelve el valor de atributo de un carácter 8x8 en pantalla, en formato de pantalla de Spectrum, es decir, un byte con bits en formato FBPPPIII (F = Flash, B = Brillo, P = Papel, I = Tinta).

Los parámetros, por orden, son:

- Columna del carácter 8x8.
- Fila del carácter 8x8.

### ATTRVAL (expression COMMA expression COMMA expression COMMA expression)

_Función_ que devuelve el valor de atributos en formato de pantalla de Spectrum, es decir, un byte con bits en formato FBPPPIII (F = Flash, B = Brillo, P = Papel, I = Tinta), utilizado en los comandos `PUTATTR` y `FILLATTR`.

Los parámetros, por orden, son:

- Color de tinta (0 a 7).
- Color de fondo (0 a 7).
- Uso de brillo (0 o 1).
- Uso de parpadeo (0 o 1).

### ATTRMASK (expression COMMA expression COMMA expression COMMA expression)

_Función_ que devuelve un valor de máscara, utilizado en los comandos `PUTATTR` y `FILLATTR`.

Los parámetros, por orden, son:

- Máscara de tinta. Si el valor es cero, conservamos el valor de la pantalla, y si es uno usamos el nuevo valor.
- Máscara de fondo. Si el valor es cero, conservamos el valor de la pantalla, y si es uno usamos el nuevo valor.
- Máscara de brillo. Si el valor es cero, conservamos el valor de la pantalla, y si es uno usamos el nuevo valor.
- Máscara de parpadeo. Si el valor es cero, conservamos el valor de la pantalla, y si es uno usamos el nuevo valor.

### RANDOM(expression)

_Función_ que devuelve un número aleatorio entre 0 y el valor indicado en **expression**. El máximo es 255.

### RANDOM()

_Función_ que devuelve un número aleatorio entre 0 y 255. Es el equivalente a `RANDOM(255)`.

### RANDOM(expression, expression)

_Función_ que devuelve un número aleatorio entre el valor indicado en el primer parámetro y el segundo, ambos inclusive.

### INKEY(expression)

_Función_ que devuelve el código de la tecla pulsada. Si el parámetro es cero, se espera hasta que se pulse una tecla. Si es distinto de cero, devuelve el código de la tecla pulsada en ese momento, y cero si no hay ninguna tecla pulsada. **Solo responde a las pulsaciones del teclado, no del joystick**

### INKEY()

_Función_ que espera hasta que se pulse una tecla y devuelve el código de la tecla pulsada. Es equivalente a `INKEY(0)`

### KEMPSTON()

_Función_ que devuelve los botones pulsados en un joystick Kempston conectado. Los bits siguientes estarán a uno si el botón correspondiente está pulsado:

- Bit 0 = Derecha.
- Bit 1 = Izquierda.
- Bit 2 = Abajo.
- Bit 3 = Arriba.
- Bit 4 = Disparo.

### MIN(varexpression,varexpression)

_Función_ que acota el valor del primer parámetro al mínimo indicado por el segundo. Es decir, si el parámetro 1 es menor que el parámetro 2, se devuelve el parámetro 2, en otro caso se devuelve el 1.

### MAX(varexpression,varexpression)

_Función_ que acota el valor del primer parámetro al máximo indicado por el segundo. Es decir, si el parámetro 1 es mayor que el parámetro 2, se devuelve el parámetro 2, en otro caso se devuelve el 1.

### YPOS()

_Función_ que devuelve la fila actual en la que se encuentra el cursor en coordenadas 8x8.

La fila se cuenta desde el borde superior de la pantalla, no desde el área de texto: a diferencia de `AT`, no depende de `MARGINS`. Con un área de texto que no empiece en la fila 0, `AT XPOS(), YPOS()` no deja el cursor donde estaba.

### XPOS()

_Función_ que devuelve la columna actual en la que se encuentra el cursor en coordenadas 8x8 (Debido a la naturaleza de la fuente de ancho variable, el valor devuelto será la columna 8x8 donde esté actualmente el cursor).

Como `YPOS()`, la columna se cuenta desde el borde izquierdo de la pantalla, no desde el área de texto.

### WINDOW expression

Se cambia a la "ventana" indicada por el parámetro y se soportan hasta 8 ventanas (desde 0 a 7). Por defecto, la ventana inicial es la 0.
Las "ventanas" de CYD son un área de pantalla definida por su posición de origen, su ancho, su alto, la posición del cursor y los atributos actuales. Esto permite tener diferentes áreas de texto independientes en pantalla simultáneamente sin tener que estar cambiando márgenes y la posición del cursor continuamente para pasar de un área a otra. Ten en cuenta que si se solapan ventanas el contenido de una ventana no se conserva si se sobrescribe con otra ventana.

### CHARSET expression

Cambia el juego de caracteres empleado al imprimir textos. Con el parámetro a cero, se usa el juego inferior (caracteres del 0 al 127), y con un valor distinto de cero, se usa el juego superior (caracteres del 128 al 255). Recuerda que los caracteres del 0 al 32 y del 127 al 143 no son imprimibles. Esta instrucción no afecta a REPCHAR y CHAR.

### RANDOMIZE expression

Inicializa el generador de números aleatorios con el valor del parámetro como semilla. La generación de números aleatorios no es realmente "aleatoria" y esto puede ocasionar que el generador devuelva siempre los mismos resultados si se usa en un emulador, por lo que se necesita alguna fuente de aleatoriedad o entropía. Si usamos este comando con el valor cero como parámetro, se inicializa el generador usando el número de "frames" o "fotogramas" transcurridos, con lo que si se ejecuta en respuesta a algún evento arbitrario, como la pulsación de una tecla, garantizamos la aleatoriedad. Con un valor distinto de cero, ese valor es la semilla, pero **RANDOM()** no da siempre la misma secuencia: cada número mezcla también un registro del procesador que cambia con el tiempo que pasa entre una llamada y otra (por ejemplo, lo que tarda el jugador en pulsar una tecla), así que no sirve como generador procedural.

### RANDOMIZE

Esto es equivalente a hacer `RANDOMIZE 0`, con lo que el generador de números aleatorios se cargará con el número de frames o fotogramas transcurridos.

### TRACK varexpression

Carga en memoria el fichero de Vortex Tracker indicado como parámetro. Por ejemplo, si se indica 3, cargará la pista de música del fichero `003.PT3` (o `003.mus` en caso de usar WyzTracker). Si existiese una pista cargada previamente, la sobrescribirá.

### PLAY varexpression

Si el parámetro es distinto de cero y la música está desactivada, reproduce la pista musical cargada. Si está en ese momento reproduciendo, y se pasa 0 como parámetro, para la reproducción.

### LOOP varexpression

Establece si al acabar la pista musical cargada en ese momento, se repite de nuevo o no. Un valor 0 significa falso y distinto de cero, verdadero. Por defecto se repite, y el ajuste se mantiene aunque se cargue otra pista con `TRACK`.
Este comando no funciona con WyzTracker.

### RAMSAVE varID, expression

Copia desde la variable indicada en el primer parámetro, tantas variables como las indicadas en el segundo parámetro (si es cero, se considera como 256) a un almacenamiento temporal. Antes de realizar la copia, el almacén temporal se rellena con ceros, con lo que las variables no copiadas tendrán este valor en el almacén temporal.

### RAMSAVE varID

Es el equivalente a `RAMSAVE varId, 0`, es decir, copia todas las variables desde el primer parámetro hasta el final al almacén temporal.

### RAMSAVE

Es el equivalente a `RAMSAVE 0, 0`, es decir, copia todas las variables al almacén temporal.

### RAMLOAD varID, expression

Es la operación inversa a `RAMSAVE`. Copia desde el almacenamiento temporal a las variables, desde la variable indicada en el primer parámetro y tantas variables como las indicadas en el segundo (si es cero, se considera como 256).

### RAMLOAD varID

Es el equivalente a `RAMLOAD varId, 0`, es decir, copia todas las variables desde el primer parámetro hasta el final desde el almacén temporal.

### RAMLOAD

Es el equivalente a `RAMLOAD 0, 0`, es decir, copia todas las variables desde el almacén temporal.

### SAVE varexpression, varId, expression

Salva una serie de variables en cinta o disco.  El primer parámetro indica el número de fichero a guardar, el segundo parámetro es la variable inicial del rango de variables que se guardarán en el fichero, y el tercero el número de variables a guardar en ese rango (si es cero, se considera como 256).
Cualquier cosa que haya en el almacén temporal que se haya cargado con `RAMSAVE` será eliminada, ya que se usará para almacenar el fichero de forma temporal.

- En el caso del disco, se guardará el fichero con el número indicado de tres dígitos y extensión `.SAV`. P. ej. el fichero a cargar con 16 sería el `016.SAV`. Si el fichero ya existiese, se sobrescribirá.
- En el caso de la cinta, se guardará en esta. El sistema empezará inmediatamente a guardar, con lo que el autor es el responsable de indicar al usuario que se va a grabar y que tiene que poner la unidad de casete (o equivalente) a grabar. El proceso puede interrumpirse con la tecla **BREAK**.

El resultado de la operación se puede consultar con la función `SAVERESULT()`.

### SAVE varexpression, varId

Es el equivalente a `SAVE varexpression, varId, 0`, es decir, guarda todas las variables desde el segundo parámetro hasta el final.

### SAVE varexpression

Es el equivalente a `SAVE varexpression, 0, 0`, es decir, guarda todas las variables

### LOAD varexpression

Carga una serie de variables desde cinta o disco. El parámetro indica el número de fichero a cargar, y se cargará el rango de variables que se haya indicado al salvar el fichero. Cualquier cosa que haya en el almacén temporal que se haya cargado con `RAMSAVE` será eliminada, ya que se usará para almacenar el fichero de forma temporal.

- En el caso del disco, se cargará el fichero con el número indicado de tres dígitos y extensión `.SAV`. P. ej. el fichero a cargar con 16 sería el `016.SAV`.
- En el caso de la cinta, se cargará el primer bloque sin cabecera que encuentre, con lo que es necesario que el usuario avance la cinta a la posición correcta. El sistema empezará inmediatamente a cargar, con lo que el autor es el responsable de indicar al usuario que se va a cargar y que tiene que poner la unidad de casete (o equivalente) a reproducir. El proceso puede interrumpirse con la tecla **BREAK**.

El resultado de la carga se puede consultar con la función `SAVERESULT()`.

### SAVERESULT()

_Función_ que devuelve el resultado de la última operación de `SAVE` o `LOAD`. Los valores posibles son los siguientes:

0. Resultado correcto.
1. Error al cargar/guardar en cinta/disco. En caso de cinta, operación interrumpida con **BREAK**. En el cartucho Dandanator, también si el `.MLD` no se ha metido en una ROM con un generador como `mld2rom`, que es quien le da al juego los sectores donde guardar.
2. La partida grabada no corresponde al juego actual (se compara el nombre del juego).
3. El slot seleccionado de la partida grabada no corresponde al que se ha solicitado.
4. Error de chequeo del fichero de partida grabada.

Con cualquier otro valor, el resultado está indefinido.

### ISDISK()

_Función_ que devuelve 1 si el target carga sus recursos (imágenes, música, partidas) desde un sistema de ficheros —es decir, disco +3 o tarjeta SD de esxDOS— y 0 en caso contrario (cinta o cartucho Dandanator, donde los recursos residen en memoria). Es útil para que la aventura sepa si los medios se cargan bajo demanda.

### LASTPOS(ID)

_Función_ que devuelve la última posición accesible del array dado. A todos los efectos, el tamaño del array menos 1.

---

## Imágenes

El motor soporta un máximo de 256 imágenes, aparte de lo que quepa en el disco o la memoria, y deben estar nombradas con un número de 3 dígitos, que corresponderá al número de imagen que se invocará desde el programa. Por ejemplo, la imagen 0 debería llamarse `000.scr`, la imagen número 1 `001.scr`, y así hasta 255. Las imágenes deben estar en el formato de pantalla de Spectrum.

Para mostrar imágenes, el compilador comprime los ficheros en formato SCR de la pantalla de Spectrum en ficheros comprimidos con extensión `csc`. El proceso de compresión puede ser largo, así que el compilador guarda las imágenes comprimidas en la carpeta `cyd_cache` de la carpeta de salida, y solo vuelve a comprimir una imagen cuando cambia su fichero `scr` o cuando hay que comprimirla de otra forma (otro número de líneas u otro ajuste de simetría). El directorio de imágenes solo se lee: un fichero `csc` que pongas ahí sin su `scr` se usa como imagen ya comprimida.

Se puede configurar el número de líneas horizontales de la imagen a mostrar usando el parámetro correspondiente con el compilador para reducir aún más el tamaño. Además, si detecta que la mitad derecha de la misma está espejada con la izquierda, descarta la derecha para reducir aún más el tamaño, aunque podemos forzar este comportamiento con cualquier imagen. Para ello hay que crear un fichero llamado `images.json` dentro del directorio de imágenes.

La estructura del fichero `images.json` es la siguiente:

```json
[
  {
    "id": 0,
    "num_lines": 192,
    "force_mirror": false
  },
  {
    "id": 1,
    "num_lines": 64,
    "force_mirror": true
  }
]
```

Es un listado de registros con los siguientes campos:

- `id` : Es el número de imagen correspondiente a esta entrada. En el ejemplo, `"id":0` corresponde a la imagen `000.scr` e `"id":1` corresponde a la imagen `001.scr`.
- `num_lines` : Indica el número de líneas a incluir en el fichero comprimido. El mínimo es 1 y el máximo (pantalla completa) es 192.
- `force_mirror`: Con valor `true`, forzamos a que la imagen se considere simétrica. Esto hará que se descarte la mitad derecha de la imagen y que cuando se descomprima en memoria, se dibuje en su lugar la mitad izquierda reflejada. En otro caso, este campo debe tener el valor `false`.

Debemos indicar en el JSON tantos registros como imágenes de las que queramos definir el comportamiento. Aquellas imágenes que no estén definidas en el fichero `images.json` se tratarán con el comportamiento normal, el cual es usar el número de líneas definidas con el parámetro `-il` o 192 por defecto, y usar el espejado solo en aquellas imágenes detectadas como simétricas.

Hay dos comandos necesarios para mostrar una imagen, el comando `PICTURE n` cargará en un buffer la imagen número n. Es decir, si hacemos `PICTURE 1`, cargará el fichero `001.CSC` en el buffer. Cualquier operación con una imagen requiere su carga previa en dicho buffer. Esto es útil para controlar cuándo se debe cargar la imagen, ya que supondrá espera para la carga desde el disco, además de cierto tiempo para realizar la descompresión de la imagen tanto en cinta como en disco. Por eso es recomendable realizar este comando en un momento adecuado, por ejemplo hacerlo al iniciar un capítulo. Si intentamos cargar una imagen que no exista, recibiremos un error 1, y si se intenta cargar una imagen cuyo fichero no existe en disco, se generará el error de disco 23.

Para mostrar una imagen cargada en el buffer, usamos `DISPLAY n`, donde n tiene que ser distinto de cero para ejecutarse. La imagen que se mostrará será la última cargada en el buffer (si existe). La imagen comienza a pintarse desde la esquina superior izquierda de la pantalla y se dibujan tantas líneas como las indicadas al comprimir el fichero y se sobrescribe todo lo que hubiese en pantalla hasta el momento.

También existe un método alternativo para mostrar imágenes, que es el comando `BLIT`, el cual nos permite copiar un fragmento en lugar de una imagen completa en pantalla, además de poder indicar su posición en la misma. El formato del comando es `BLIT xo, yo, ancho, alto AT xd, yd`, y tienes más detalles sobre él en su [sección](#blit-varexpression-varexpression-varexpression-varexpression-at-varexpression-varexpression) correspondiente. `BLIT` es más versátil que `DISPLAY`, pero también es más lento, y también requiere que haya una imagen cargada en el buffer de imagen con `PICTURE` previamente y sobrescribirá cualquier cosa que hubiese en pantalla en la posición donde se dibuje.

---

## Efectos de sonido

Añadir efectos de sonido con el beeper es muy sencillo. Para ello tenemos que crear un banco de efectos con la utilidad BeepFx. Debemos exportar el fichero de efectos como un fichero en ensamblador usando la opción `File->Compile` del menú superior. En la ventana flotante que aparece, debemos asegurarnos de que tenemos seleccionado `Assembly` e `Include Player Code`, el resto de opciones son irrelevantes, ya que el compilador modificará el fichero fuente para incrustarlo en el intérprete.

Para invocar un efecto, usamos el comando `SFX n`, siendo n el número del efecto a reproducir. Si se llama a este comando sin que exista un fichero de efectos cargado, será ignorado y seguirá la ejecución.

No está contemplado llamar a un número de efecto que no exista en el fichero incluido, así que es responsabilidad del autor tener cuidado de esta circunstancia, ya que el comportamiento en ese caso es impredecible.

Los efectos van dentro del intérprete, y el intérprete tiene que caber en 32 KB en 48K y en 16 KB en el resto de targets (de `$8000` a `$BFFF`, porque los bancos se paginan en `$C000`). Un banco de efectos grande puede no caber en 128K aunque quepa en 48K, como le pasa al ejemplo `CYD_presents`. Si el intérprete no cabe, el compilador dice cuánto ocupan los efectos, el reproductor de música, las abreviaturas, el juego de caracteres y el resto, para saber qué recortar:

```
ERROR: El intérprete ocupa 22272 bytes y en 128k tiene que caber en 16384 (16 KB):
  Efectos de sonido (-sfx): 12410 bytes
  Abreviaturas del texto  :    28 bytes
  Juego de caracteres     :  2304 bytes
  Resto del intérprete    :  7530 bytes
  Con -trim se quita el código de los comandos que el juego no usa.
```

---

## Melodías Vortex Tracker

El motor `CYD` permite reproducir módulos de música creados con Vortex Tracker en formato `PT3`. Su funcionamiento replica el mecanismo de carga de imágenes, es decir, los módulos deben nombrarse con tres dígitos que representan el número de pista que el intérprete cargará con el comando `TRACK`. Por ejemplo, si el intérprete encuentra el comando `TRACK 3`, entonces buscará la pista del fichero `003.PT3` y cargará en memoria el módulo para su reproducción. Y de la misma manera, el máximo número de módulos que se pueden cargar es 256 (de 0 a 255) y no se permite que el módulo sea de más de 16 KB para cinta y 8 KB en caso de usar +3.

Una vez cargado un módulo, se podrá reproducir con el comando `PLAY`. Como se indica en la referencia de comandos, si el parámetro es distinto de cero, se reproducirá el módulo; y si es igual a cero, se detendrá la reproducción.

Cuando se llegue al final del módulo, por defecto volverá a reproducirse desde su punto de bucle (la posición de bucle que se marca en Vortex Tracker; si no se ha cambiado, es el principio del módulo). Podemos cambiar este comportamiento con el comando `LOOP`. De nuevo, según se indica en la referencia, si el parámetro es igual a cero, al llegar al final se detendrá la reproducción; y si es distinto de cero, se volverá a repetir. El ajuste se mantiene aunque se cargue otra pista con `TRACK`, así que, si no quieres que se repita ninguna, basta con poner `LOOP 0` una vez, después del primer `TRACK` (sin módulo cargado, `LOOP` da el error de sistema 5).

---

## Melodías WyzTracker

`CYD` también permite reproducir módulos de música creados con WyzTracker v2.0. El funcionamiento es similar al mecanismo de Melodías de Vortex Tracker y las imágenes; los nombres de los ficheros de los módulos tienen que ser números de 0 a 255 y con tres dígitos, de tal manera que con `TRACK 3`, cargaríamos el módulo `003.mus` correspondiente.

Una vez cargado un módulo, se podrá reproducir con el comando `PLAY`. Como se indica en la referencia de comandos, si el parámetro es distinto de cero, se reproducirá el módulo; y si es igual a cero, se detendrá la reproducción.

A diferencia de los módulos de Vortex Tracker, no se soporta el comando `LOOP` de forma completa, ya que son los propios módulos los que definen si estos se reproducirán en bucle o no.

Debido a las peculiaridades del formato de WyzTracker, hay que tener en cuenta una serie de consideraciones que afectarán al uso del motor con este reproductor de música:

- Todos los módulos deben compartir los mismos instrumentos. El fichero de instrumentos se debe llamar `instruments.asm` y debe depositarse junto a los ficheros de módulos en el directorio `TRACKS`.
- _Se reservará la totalidad del banco 1_ de la memoria del Spectrum, en el cual se almacenará el código del reproductor, los instrumentos y las melodías. Esto supone que se dispondrá de 16 KB menos para la versión de cinta, y 8 KB menos para la versión de +3.
- Las diferentes melodías serán comprimidas para ahorrar espacio y cada vez que se cargue una de ellas, será descomprimida en el espacio restante del banco 1. El compilador generará un error si alguna de las melodías incluidas no cabe en ese espacio restante.
- No se soportan efectos de sonido.

---

## Cómo generar una aventura

Lo primero es generar un guion de la aventura mediante cualquier editor de textos empleando la sintaxis arriba descrita. Es MUY recomendable hacer el guion de la misma antes de ponerse a programar la lógica ya que conviene tener el texto perfilado antes para tener una compresión adecuada (más detalles más adelante).

Es importante que la codificación del fichero sea UTF-8, pero hay que tener en cuenta que caracteres por encima de 128 no se imprimirán bien y solo se admiten los caracteres propios del castellano, indicados en la sección [Juego de caracteres](#juego-de-caracteres), que serán convertidos a los códigos allí indicados.

Una vez tenemos la aventura, usamos el compilador `CYDC` para generar un fichero DSK o TAP. El compilador busca las mejores abreviaturas para comprimir el texto lo máximo posible. El proceso puede ser muy largo dependiendo del tamaño de la aventura. Por eso es importante tener la aventura perfilada antes, para realizar este proceso al principio. La compilación la realizaremos con el parámetro `-T` de tal manera que con `-T abreviaturas.json`, por ejemplo, exportaremos las abreviaturas encontradas al fichero _abreviaturas.json_.

A partir de este momento, si ejecutamos el compilador con el parámetro `-t abreviaturas.json`, este no realizará la búsqueda de abreviaturas y usará las que ya habíamos encontrado antes, con lo que la compilación será casi instantánea.
Cuando ya consideremos que la aventura está terminada, podremos volver a realizar una nueva búsqueda de abreviaturas para intentar conseguir algo más de compresión.

Para añadir efectos de sonido, imágenes y melodías, consulta las secciones correspondientes.

El proceso es bastante simple, pero tiene algunos pasos dependientes, así que CYD incluye herramientas que lo hacen todo por nosotros: el programa `make_adventure.py`, los scripts `make_adv.cmd` (Windows) y `make_adv.sh` (UNIX) que lo ejecutan, y una interfaz gráfica. Todas trabajan sobre un **proyecto**.

### Proyectos

Cada aventura vive en **su propia carpeta: el proyecto**. La carpeta de CYD (la que tiene `make_adventure.py` y `make_adv.cmd`) no puede ser un proyecto, pero cualquier otra sí, esté donde esté: así no hay que copiar el juego al actualizar CYD, y se puede trabajar en varios juegos a la vez. Los ejemplos de `examples/` también son proyectos.

Un proyecto tiene:

- El guion principal (por ejemplo `mi_juego.cyd`) y los ficheros que incluye con `INCLUDE`, que pueden estar en subcarpetas.
- `IMAGES/` con las imágenes (`000.scr`, `001.scr`...; ver [Imágenes](#imágenes)) y `TRACKS/` con la música (ver [Melodías Vortex Tracker](#melodías-vortex-tracker)).
- `SFX.ASM` con los efectos de sonido, si los hay (ver [Efectos de sonido](#efectos-de-sonido)), e `IMAGES/LOAD.scr` con la pantalla de carga, si la hay.
- `tokens.json` con las abreviaturas: se crea la primera vez que se compila el proyecto. Si quieres regenerarlo (es recomendable cuando te estés quedando sin memoria o estés terminando la aventura), bórralo y la siguiente compilación las volverá a buscar.
- `charset.json` con el juego de caracteres, si quieres uno distinto del de por defecto (ver [CYD Character Set Converter](#cyd-character-set-converter)).
- `cyd_project.ini`, opcional, con la configuración del proyecto.

Los ficheros compilados van a la carpeta `OUTPUT/` del proyecto: el `.tap`, el `.DSK`, el `.MLD` o los ficheros de la tarjeta SD con esxDOS (y el `.map` con `--debug-errors`). El compilador hace sus ficheros intermedios en `OUTPUT/cyd_tmp/` y los borra cuando la compilación termina bien (ver `--keep-temp`), y guarda las imágenes comprimidas en `OUTPUT/cyd_cache/`, así que solo vuelve a comprimir una imagen cuando cambia. Puedes borrar `OUTPUT/` cuando quieras.

Para crear un proyecto nuevo con un juego corto del que partir, usa el botón **Nuevo…** de la GUI o:

```batch
make_adventure.py --new mi_juego 128k
```

#### `cyd_project.ini`

Toda su configuración es opcional: sin el fichero (o sin un ajuste), se usan los valores por defecto. Las rutas son relativas a la carpeta del proyecto; las líneas que empiezan por `;` son comentarios (un comentario va en su propia línea, no detrás de un valor). Estos son todos, con sus valores por defecto:

```ini
; Mi aventura
[project]
; el nombre del juego; por defecto, el del fichero principal sin .cyd
name = mi_juego
; el guion principal; por defecto <name>.cyd, o el único .cyd que haya
main = mi_juego.cyd
; 48k, 128k, plus3, esxdos, mld, mld128, zxv o web
target = 128k

[paths]
images = IMAGES
tracks = TRACKS
sfx = SFX.ASM
load_scr = IMAGES/LOAD.scr
tokens = tokens.json
charset = charset.json
output = OUTPUT
; más carpetas para INCLUDE, separadas por ";"
include_paths =
; carpetas para INCLUDE LIB, antes de la lib/ de CYD
lib_paths =
; más carpetas para IMPORT
import_paths =
; zxv, web: las muestras de SAMPLE (NNN.wav) y el banco de AYFX
samples = SAMPLES
ayfx = AYFX.afb

[options]
; líneas de las imágenes (-il)
image_lines = 192
; abreviaturas (-l, -L, -s)
min_length = 3
max_length = 30
superset_limit = 100
; --token-format
token_format = auto
; -S
slice_texts = no
; -trim
trim_interpreter = no
; -dce
dead_code_elimination = no
; -code
show_bytecode = no
; --no-strict-colons
no_strict_colons = no
; -wyz
use_wyz = no
; -720
disk_720 = no
; -autoboot (esxdos)
autoboot = no
; -pause
pause_after_load =
; --max-errors
max_errors = 20
; no: --no-warn-unused
warn_unused = yes
; no: --no-warn-gosub
warn_gosub = yes
; no: --no-warn-shared-vars
warn_shared_vars = yes
; --debug-stack
debug_stack = no
; --debug-errors
debug_errors = no
; --keep-temp
keep_temp = no
; copia el guion principal en BACKUP/ del proyecto tras cada compilación
backup = no
; zxv, web: modo de pantalla, 0 (256x192) o 1 (512x384) (--zxv-mode)
zxv_mode = 0
```

Las `[options]` son las opciones del mismo nombre del [compilador](#cydc-compilador). La GUI escribe este fichero por ti, conservando tus comentarios; también puedes editarlo a mano.

### make_adventure.py (helper CLI)

`make_adventure.py` compila un proyecto: reúne sus imágenes, música, efectos, pantalla de carga, abreviaturas y juego de caracteres, ejecuta el compilador con la configuración del proyecto y deja el resultado en su carpeta de salida. Lo usan los scripts `make_adv` y la GUI.

```batch
make_adventure.py [opciones] [TARGET] [PROYECTO]
```

- `PROYECTO` es la carpeta del proyecto, o su guion principal (`.cyd`). El target y el proyecto se pueden dar en cualquier orden.
- `TARGET` es uno de `48k`, `128k`, `plus3`, `esxdos`, `mld`, `mld128` (estos dos son EXPERIMENTALES), `zxv` (ver [Target ZX-V](#target-zx-v)) o `web` (ver [Target web](#target-web)). Sin él, se usa el del proyecto.

Opciones principales:
- `--new CARPETA`: crea un proyecto nuevo en `CARPETA` (un juego corto, `IMAGES/`, `TRACKS/` y su `cyd_project.ini`; con los targets `zxv` y `web`, también `SAMPLES/`) y termina. Con `-n NOMBRE`, su nombre; con un target, su target.
- `-smp CARPETA`, `-afb FICHERO` y `--zxv-mode {0,1}`: las muestras, el banco de AYFX y el modo de pantalla de los targets `zxv` y `web`, en lugar de los del proyecto.
- `--describe`: muestra la carpeta del proyecto, el guion principal, el nombre, el target, la carpeta de salida y el ajuste de copia de seguridad como líneas `CLAVE=valor`, y termina (lo usan los scripts `make_adv`).
- `--check`: solo comprueba si el guion tiene errores, sin compilarlo (no necesita SjASMPlus).
- `--sjasmplus RUTA`: el SjASMPlus que se usa; por defecto, el que viene con CYD.
- `--compiler RUTA`: el compilador que se ejecuta en lugar de `dist/cydc_cli.py` (para desarrollo: `src/cydc/cydc/cydc.py`).
- `--lang {en,es}`: idioma de los mensajes (también con la variable de entorno `CYD_LANG`).
- `-n, --name NOMBRE`, `-o, --output-path`, `-img, --images-path`, `-trk, --tracks-path`, `-sfx, --sfx-asm-file`, `-scr, --load-scr-file`, `-tok, --tokens-file`, `-chr, --charset-file`, `-I, --include-path`, `--lib-path`, `--import-path`: en lugar de los del proyecto.
- `-T`, `-t`, `-C`, `-c`: exportan o importan las abreviaturas o el juego de caracteres de otros ficheros, en lugar de los `tokens.json` y `charset.json` del proyecto.
- `-il`, `-l`, `-L`, `-s`, `-S`, `-trim`, `-dce`, `-code`, `--no-strict-colons`, `--max-errors`, `--token-format`, `--no-warn-unused`, `--no-warn-gosub`, `--no-warn-shared-vars`, `--debug-stack`, `--debug-errors`, `--keep-temp`, `-pause`, `-720`, `-autoboot`, `-wyz`, `-v`: las opciones del [compilador](#cydc-compilador).

Lo que se da en la línea de comandos manda sobre el `cyd_project.ini` del proyecto, y este sobre los valores por defecto.

En Windows se ejecuta con el Python que viene con CYD, por ejemplo:

```batch
dist\python\python make_adventure.py --new ..\mi_juego
dist\python\python make_adventure.py ..\mi_juego
dist\python\python make_adventure.py plus3 examples\test
```

Los mensajes del compilador dicen dónde está cada problema, con la ruta del fichero relativa al proyecto: `ERROR [PARSER] capitulos/capitulo 1.cyd:12:5: Error de sintaxis: ...`.

### Windows

El script `make_adv.cmd` compila un proyecto y, si quieres, lo ejecuta en un emulador y hace una copia de seguridad del guion. Dale la carpeta del proyecto (o su guion principal) y, si quieres, un target:

```batch
make_adv.cmd ..\mi_juego
make_adv.cmd examples\test 48k
```

También puedes **arrastrar la carpeta del proyecto (o su `.cyd`) sobre `make_adv.cmd`** en el explorador de archivos.

La configuración del juego está en su `cyd_project.ini`. Las variables de la cabecera del script son las de tu ordenador:

```batch
REM The project to compile when none is given: the folder of the game (or its
REM main .cyd file). Relative to this script's folder, or absolute.
SET PROJECT=

REM Target platform, instead of the project's. Empty: the project's.
SET TARGET=

REM Name of the game, instead of the project's (empty: the project's).
SET GAME=

REM Extra parameters for make_adventure.py (optional)
SET CYDC_EXTRA_PARAMS=

REM Run emulator after successful compilation (none/internal/default)
SET RUN_EMULATOR=none

REM Path to zesarux.exe (internal). Empty: .\tools\zesarux\, the newest .\tools\ZEsarUX*\ or the PATH
SET ZESARUX_PATH=
SET ZXV_PATH=

REM Backup the main .cyd file after compilation, to the project's BACKUP folder
REM (yes/no; empty: the project's "backup" setting)
SET BACKUP_CYD=

REM Maximum number of backup files to keep (0 = unlimited)
SET BACKUP_MAX_FILES=0
```

- La variable `PROJECT` es el proyecto que se compila cuando el script se ejecuta sin indicar ninguno (por ejemplo, con doble clic).
- La variable `TARGET` es el sistema y el formato de salida, si quieres uno distinto del del proyecto:
  -- 48k: Genera un fichero TAP para Spectrum 48K, sin soporte de música AY.
  -- 128k: Genera un fichero TAP para Spectrum 128K.
  -- plus3: Genera un fichero DSK para Spectrum +3, con mayor capacidad y carga dinámica de recursos.
  -- mld (EXPERIMENTAL): Genera un fichero MLD estricto de 48K (sin bancos) para Dandanator.
  -- mld128 (EXPERIMENTAL): Genera un fichero MLD para Dandanator orientado a Spectrum 128K. Los bancos RAM se usan para la música y para los arrays `DIM` (que deben ser escribibles); el resto de datos de la aventura (texto/imágenes/bytecode) se lee directamente de los slots del cartucho.
  -- esxdos: Genera un TAP de arranque y los ficheros para la tarjeta SD de un divMMC/divIDE con esxDOS (ver [cydc](#cydc-compilador)).
- La variable `CYDC_EXTRA_PARAMS` sirve para añadir parámetros extra a [make_adventure.py](#make_adventurepy-helper-cli).
- La variable `RUN_EMULATOR` indica si queremos que se ejecute el programa compilado bajo un emulador con los siguientes valores posibles:
  -- none: Si no queremos que haga esto.
  -- internal: Ejecuta el fichero compilado bajo ZEsarUX (ver `ZESARUX_PATH`). El +3 arranca como un +3 con ROM 4.1, y esxdos como un 128K con divMMC y la carpeta de salida del proyecto como tarjeta SD. ZEsarUX no ejecuta los cartuchos MLD: el script lo avisa y no lanza nada. Con el target `zxv` se lanza el emulador de ZX-V (ver `ZXV_PATH`), con la carpeta de salida como tarjeta SD, y con el target `web` se abre la página en el navegador predeterminado.
  -- default: Si la extensión del fichero está asociada bajo Windows con otro emulador, lo ejecutará con este.
- La variable `ZESARUX_PATH` es la ruta de `zesarux.exe` para `internal`. Si se deja vacía, se busca en `.\tools\zesarux\`, después en la carpeta `.\tools\ZEsarUX*\` de versión más alta (por ejemplo `.\tools\ZEsarUX_windows-13.0\`) y por último en el `PATH`.
- La variable `ZXV_PATH` es la ruta de `zxv.exe`, el emulador de ZX-V, para `internal` con el target `zxv`. Si se deja vacía, se busca en `.\tools\zxv\`, después en una carpeta `.\tools\ZX-V*\` o `.\tools\zxv*\` (el zip de su [versión publicada](https://github.com/cronomantic/ZX-V/releases) descomprimido ahí) y por último en el `PATH`.
- La variable `BACKUP_CYD` con el valor `yes` hace una copia de seguridad del guion principal en la carpeta `BACKUP` del proyecto tras cada compilación. Cada copia añade al nombre la fecha en que se creó. Vacía, se usa el ajuste `backup` del proyecto.
- La variable `BACKUP_MAX_FILES` limita cuántas copias se guardan de cada juego (`0` significa sin límite).

El script producirá un fichero DSK, TAP, MLD o ZXV (dependiendo del target) en la carpeta de salida del proyecto, que podrás ejecutar con tu emulador favorito. Pero si deseas acelerar más el trabajo, si te descargas [ZEsarUX](https://github.com/chernandezba/zesarux) y lo descomprimes dentro de `.\tools\` (queda como `.\tools\ZEsarUX_windows-<versión>\`), con `RUN_EMULATOR=internal` se ejecutará automáticamente tras la compilación con las opciones adecuadas.

### Compilador GUI (make_adventure_gui)

Para aquellos que prefieren una interfaz gráfica en lugar de editar scripts o líneas de comandos, la herramienta **make_adventure_gui** proporciona una GUI multiplataforma para compilar aventuras Choose Your Destiny.

**Características:**
- Soporte multiplataforma (Windows, Linux, macOS con Python 3.11+)
- Python integrado en Windows (sin necesidad de instalar Python por separado)
- Trabaja sobre proyectos: **Nuevo…** crea uno con un juego corto del que partir, **Abrir…** abre la carpeta de un juego y **Recientes** muestra los últimos. Al arrancar vuelve a abrir el último proyecto. Sin un proyecto abierto, explica qué hacer y tiene un botón **Cómo migrarlo** para los juegos hechos con una versión anterior
- 30 opciones configurables incluyendo objetivos de compilación, rutas, formato de las abreviaturas, avisos de símbolos sin usar y de problemas con `GOSUB`/`RETURN`, comprobación de la pila de `GOSUB` al ejecutar (`--debug-stack`) y acciones posteriores a la compilación
- Botón **Comprobar**, que busca errores en el guion sin ensamblarlo (`--check`), en un segundo y sin necesidad de SjASMPlus
- La configuración del proyecto se guarda en su `cyd_project.ini` (solo lo que no es un valor por defecto, conservando tus comentarios), y la de la GUI (SjASMPlus, emulador, apariencia, proyectos recientes) en `cyd_gui_settings.ini`, en la carpeta de CYD. La configuración de versiones anteriores (`cyd_gui_settings.json`) se pasa ahí la primera vez; sus opciones del juego se aplican al primer proyecto creado con **Nuevo…**
- Soporte completo de internacionalización (inglés y español) con cambio de idioma en tiempo real mediante lista desplegable
- Visualización en tiempo real del resultado de la compilación, con los errores en rojo, los avisos en naranja y un resumen al final. Un doble clic sobre un `fichero.cyd:12` del registro abre el fichero en esa línea
- Botón **Ejecutar**, que abre en el emulador el último juego compilado sin volver a compilarlo, y botón **Abrir carpeta**, que abre la carpeta de salida. El emulador interno es ZEsarUX: la GUI lo busca en `tools/zesarux/`, en la carpeta `tools/ZEsarUX-<versión>/` más reciente (donde lo deja `tools/build_emu_tools.sh` en Linux) o en el `PATH`
- Campo **Error del juego**: con un juego compilado con «Mostrar dónde ocurren los errores de sistema» (`--debug-errors`), pega el mensaje de `SYSTEM ERROR` y te dice en qué línea del guion ocurrió (ver [Códigos de error](#códigos-de-error))
- Las opciones del compilador van agrupadas (Optimización, Avisos, Depuración y Compatibilidad) y cada una explica qué hace al dejar el ratón encima
- Ocultar ventana de consola en Windows para un inicio limpio

**Lanzando la GUI:**

**Windows:**
```batch
make_adventure_gui.cmd
```

**Linux/macOS:**
```bash
./make_adventure_gui.sh
```

**Selección de idioma:**

La GUI admite idiomas español e inglés con detección automática de tu configuración regional. Puedes cambiar el idioma en cualquier momento usando la lista desplegable **Idioma** en la cabecera - todo el texto de la interfaz se actualizará inmediatamente. La preferencia de idioma se guarda y se restaura de forma automática.

También puedes preestablecer el idioma con la variable de entorno `CYD_LANG` antes de lanzar la GUI:

```batch
REM Windows
set CYD_LANG=es
make_adventure_gui.cmd
```

```bash
# Linux/macOS
export CYD_LANG=es
./make_adventure_gui.sh
```

**Opciones configurables:**

| Categoría | Opciones |
|-----------|----------|
| **Proyecto** | Carpeta (Nuevo…, Abrir…, Recientes), Fichero principal, Nombre del juego, Objetivo (48k/128k/plus3/mld/mld128/esxdos/zxv/web) |
| **Rutas** | Las del proyecto (relativas a su carpeta): carpeta de salida, imágenes, pistas, archivo SFX, pantalla de carga, archivo de tokens, juego de caracteres, carpetas de INCLUDE / INCLUDE LIB / IMPORT, y las de ZX-V: carpeta de muestras y banco AYFX. Las de este ordenador: ejecutable de SjASMPlus y emulador de ZX-V (vacío: se busca en `tools/` y en el `PATH`) |
| **Compilador** | Líneas de visualización de imagen, Límites de abreviaturas de texto, Límite de superconjunto, Modo detallado, Dividir textos entre bancos, Quitar el código del intérprete que no se usa, Mostrar bytecode, Conservar los ficheros intermedios, Permitir instrucciones sin dos puntos, Pausa tras carga, Soporte WyzTracker, Disco 720KB, Pantalla de 512x384 (ZX-V) |
| **Post-Compilación** | Ejecutar emulador después de compilar (ZEsarUX, el emulador de ZX-V con `zxv`, el navegador con `web`), Copia de seguridad del guion principal |
| **Apariencia** | Tamaño de fuente, Familia/tamaño/colores de fuente de registro |

Todos los ficheros compilados se colocan en la carpeta de salida del proyecto, y la GUI mostrará mensajes de compilación detallados para depuración si es necesario.

### Linux, BSDs

El script `make_adv.sh` funciona como el de Windows: dale la carpeta del proyecto (o su guion principal) y, si quieres, un target:

```bash
./make_adv.sh ../mi_juego
./make_adv.sh examples/test 48k
```

La configuración del juego está en su `cyd_project.ini`. Las variables de la cabecera del script son las de tu ordenador:

```bash
# The project to compile when none is given: the folder of the game (or its
# main .cyd file). Relative to this script's folder, or absolute.
PROJECT=""

# Target platform, instead of the project's. Empty: the project's.
TARGET=""

# Name of the game, instead of the project's (empty: the project's).
GAME=""

# Extra parameters for make_adventure.py (optional)
CYDC_EXTRA_PARAMS=""

# Run emulator after successful compilation (none/internal/custom)
RUN_EMULATOR="none"

# Custom emulator command (used when RUN_EMULATOR=custom)
CUSTOM_EMULATOR_CMD="fuse \${OUTPUT_FILE}"

# Path to ZEsarUX (used when RUN_EMULATOR=internal). Empty: ./tools/zesarux/,
# the newest ./tools/ZEsarUX-<version>/ or the PATH
ZESARUX_PATH=""
ZXV_PATH=""

# Backup the main .cyd file after compilation, to the project's BACKUP folder
# (yes/no; empty: the project's "backup" setting)
BACKUP_CYD=""

# Maximum number of backup files to keep (0 = unlimited)
BACKUP_MAX_FILES=0
```

- `PROJECT`, `TARGET`, `GAME`, `CYDC_EXTRA_PARAMS`, `BACKUP_CYD` y `BACKUP_MAX_FILES` funcionan como en la [versión de Windows](#windows).
- `RUN_EMULATOR` admite `none`, `internal` (ZEsarUX) o `custom`.
- `CUSTOM_EMULATOR_CMD` se usa cuando `RUN_EMULATOR=custom`.
- `ZESARUX_PATH` define la ruta del ejecutable para el modo `internal`. Si se deja vacía, se busca en `./tools/zesarux/`, después en la carpeta `./tools/ZEsarUX-<versión>/` más alta (donde lo deja `tools/build_emu_tools.sh`) y por último en el `PATH`. Como en Windows, el +3 arranca como un +3 con ROM 4.1, y esxdos como un 128K con divMMC y la carpeta de salida del proyecto como tarjeta SD. ZEsarUX no ejecuta los cartuchos MLD: el script lo avisa y no lanza nada. Con el target `zxv` se lanza el emulador de ZX-V (ver `ZXV_PATH`), con la carpeta de salida como tarjeta SD, y con el target `web` se abre la página en el navegador (`xdg-open` u `open`).
- `ZXV_PATH` define la ruta del emulador de ZX-V para el modo `internal` con el target `zxv`. Si se deja vacía, se busca en `./tools/zxv/`, después en una carpeta `./tools/ZX-V*/` o `./tools/zxv*/` (el archivo de su versión publicada descomprimido ahí), después el `./tools/ZX-V-*.AppImage` más reciente y por último en el `PATH`.

### Migrar un juego de una versión anterior

Hasta la versión 1.6.6, los juegos se hacían en la propia carpeta de CYD: su guion, `IMAGES`, `TRACKS` y lo demás estaban junto a `make_adv.cmd`, que se configuraba con las variables `GAME`, `TARGET`, `IMGLINES` y `LOAD_SCR`. Ahora cada juego es un [proyecto](#proyectos) en su propia carpeta, y la de CYD no puede serlo. Para pasar un juego:

1. Crea la carpeta del proyecto, fuera de la de CYD: con `make_adventure.py --new CARPETA`, con el botón **Nuevo…** de la GUI, o simplemente una carpeta nueva. (Si usas `--new` o **Nuevo…**, borra el juego corto que crea.)
2. Copia en ella el guion del juego y los ficheros que incluye, `IMAGES/`, `TRACKS/`, `SFX.ASM`, `tokens.json`, `charset.json` y la pantalla de carga (`IMAGES/LOAD.scr` por defecto).
3. Las librerías se incluyen ahora con [`INCLUDE LIB`](#directiva-include-proyectos-multifichero): cambia `INCLUDE "lib/strings.cyd"` (o `INCLUDE "../../lib/strings.cyd"`) por `INCLUDE LIB "strings.cyd"`. El compilador lo sugiere cuando no encuentra la ruta antigua.
4. Pasa lo que tenía el script `make_adv` al [`cyd_project.ini`](#cyd_projectini) del proyecto: `GAME` a `name` (o `main`, el nombre del guion), `TARGET` a `target`, `IMGLINES` a `image_lines`, `LOAD_SCR` a `load_scr`, y cada opción de `CYDC_EXTRA_PARAMS` a su clave de `[options]`.
5. La configuración de la GUI se pasa sola la primera vez que se abre.
6. Los ficheros compilados están ahora en la carpeta `OUTPUT/` del proyecto.

Después compílalo con `make_adv.cmd CARPETA` (o arrastrando la carpeta sobre `make_adv.cmd`), `./make_adv.sh CARPETA`, o el botón **Abrir…** de la GUI.

Dos cambios de la 1.7.0 se notan en un juego antiguo aunque compile sin errores:

- [`TYPERATE`](#typerate-expression) usaba los dos bytes del valor al revés. Para que el texto salga a la misma velocidad que antes, multiplica el valor por 256: `TYPERATE 100` pasa a ser `TYPERATE 25600`. El compilador avisa de los valores de 1 a 255.
- Los menús ya no seleccionan con la tecla `M`, sino con `SPACE` o `ENTER`. Si tu juego le dice al jugador que use la `M`, cambia ese texto o asígnale esa tecla con [`MENUKEY`](#menukey-varexpression-varexpression).

En la 1.8.0, `PALETTE`, `FADEIN`, `SAMPLE` y `AYFX` pasan a ser palabras reservadas, aunque solo se usen en ZX-V y en la web: si tu juego usaba alguna como nombre de una etiqueta, una variable o una constante, cámbiale el nombre.

## Ejemplos

Dispones de una serie de ejemplos para comprobar las capacidades del motor y aprender de ellos. Cada ejemplo está diseñado para ilustrar características específicas del lenguaje CYD, desde conceptos básicos hasta técnicas avanzadas.

### Ejemplos básicos

#### `examples\test` - Introducción al motor
**Nivel:** Principiante | **Requiere:** ZX Spectrum 128K

Este es el ejemplo perfecto para empezar. Demuestra los conceptos fundamentales del motor:
- **Sistema de opciones y navegación:** Implementa un menú básico con `OPTION` y `CHOOSE`, mostrando cómo crear ramificaciones en la historia.
- **Variables y operaciones:** Usa variables para llevar la cuenta de objetos ("gamusinos") y realizar operaciones aritméticas básicas.
- **Música y sonido:** Incluye una canción de ejemplo en el directorio `TRACKS` y demuestra cómo reproducir música con `PLAY` y `LOOP`.
- **Imágenes:** Carga y muestra imágenes SCR desde el directorio `IMAGES` usando `PICTURE` y `DISPLAY`.
- **Control de flujo:** Ilustra el uso de `GOTO`, `LABEL`, `WAITKEY` y limpieza de pantalla con `CLEAR`.

Este ejemplo es una versión ampliada del código mostrado en la sección de [Sintaxis](#sintaxis-básica) del manual.

#### `examples\multicolumn_menu` - Menús en múltiples columnas
**Nivel:** Principiante

Demuestra cómo organizar opciones en múltiples columnas para crear menús más compactos y visualmente atractivos:
- **Configuración de menú:** Usa `MENUCONFIG 1,2` para definir un menú de 1 fila y 2 columnas.
- **Distribución visual:** Muestra cómo colocar opciones lado a lado en lugar de verticalmente.
- **Casos de uso:** Ideal para juegos con muchas opciones, selección de personajes, inventarios, etc.

#### `examples\guess_the_number` - Juego de adivinanzas
**Nivel:** Principiante-Intermedio

Un juego completo de "adivina el número" que ilustra:
- **Números aleatorios:** Genera un número secreto usando `RANDOM(1, 32)`.
- **Menú de 6 columnas:** Usa `MENUCONFIG 1,6` para crear un menú compacto con 32 opciones (números del 1 al 32).
- **Lógica de juego:** Compara el intento del jugador con el número secreto y da pistas ("más alto"/"más bajo").
- **Gestión de variables:** Demuestra cómo usar variables para almacenar el número secreto y los intentos del jugador.

Este ejemplo es excelente para aprender a crear juegos interactivos simples.

#### `examples\input_test` - Entrada de teclado y arrays
**Nivel:** Intermedio

Ejemplo técnico que muestra características avanzadas de manejo de datos:
- **Lectura de teclado:** Captura de entrada del usuario usando `INKEY()` para leer teclas pulsadas.
- **Simulación de arrays:** Usa indirección con corchetes `[@ptr]` para crear y manipular arrays de caracteres.
- **Gestión de cadenas:** Implementa funciones para imprimir y editar cadenas de texto de hasta 16 caracteres.
- **Subrutinas:** Demuestra el uso de `GOSUB` y `RETURN` para crear funciones reutilizables (`inputStr` y `printStr`).
- **Edición interactiva:** Permite borrar caracteres con DELETE y muestra un cursor parpadeante.

Este ejemplo es fundamental para entender cómo trabajar con datos más complejos y crear interfaces de entrada personalizadas.

#### `examples\menu_keys` - Teclas y joystick de los menús
**Nivel:** Básico

Un programa corto que deja al jugador elegir sus controles:
- **Redefinir las teclas:** pregunta la tecla de cada acción con `INKEY(0)` y la aplica con `MENUKEY`.
- **Elegir el joystick:** Sinclair (puerto 1 o 2) o de cursor con `MENUJOY`; el Kempston funciona siempre.
- **Volver a las teclas originales** con `MENUKEY`.
- **Probar los controles** en una rejilla de 3×3 números (`MENUCONFIG 1, 3`) que dice cuál se ha elegido con `OPTIONVAL()`.

El tutorial lo explica paso a paso, en el capítulo de las teclas y el joystick de los menús. La pantalla de controles de `examples\Delerict` es una versión más completa, que rechaza las teclas repetidas.

#### `examples\math_library` - Aritmética de 16/32 bits
**Nivel:** Intermedio

Muestra el uso de la librería `lib/math16_32.cyd` para trabajar con números que se
salen de 8 (y de 16) bits:
- **Inclusión de librerías:** Incorpora la librería con `INCLUDE LIB` al principio del programa.
- **Multiplicación sin desbordar:** Usa `mul1632` (`C(32) = A(16) * B(16)`) para calcular una puntuación.
- **Suma de 32 bits e impresión:** Combina `add32` y `print32` para mostrar el resultado en decimal.
- **Carga de literales anchos:** Emplea la asignación múltiple `SET reg TO {b0, b1, ...}`.

#### `examples\strings_library` - Cadenas de texto
**Nivel:** Intermedio

Muestra el uso de la librería `lib/strings.cyd` para entrada y manejo de cadenas:
- **Entrada por teclado:** Lee un nombre con `strInput` (cursor, ENTER, DELETE).
- **Impresión y longitud:** Muestra la cadena con `strPrint` y su longitud con `strLen`.
- **Buffer configurable:** El autor elige dónde y de qué tamaño es la cadena (`stBase`, `stLen`).

#### `examples\windows` - Ventanas múltiples
**Nivel:** Principiante-Intermedio

Ilustra el sistema de ventanas para dividir la pantalla en diferentes áreas:
- **Definición de ventanas:** Crea 4 ventanas usando `WINDOW` y `MARGINS`.
- **Áreas independientes:** Cada ventana tiene su propio color de texto (`INK`) y se puede limpiar independientemente.
- **Navegación entre ventanas:** Demuestra cómo cambiar entre ventanas para imprimir texto en diferentes áreas.
- **Casos de uso:** Útil para crear interfaces tipo SCUMM, separar descripción de acciones, mostrar estadísticas permanentes, etc.

### Ejemplos de nivel intermedio

#### `examples\ETPA_ejemplo` - Libro "Elige tu propia aventura"
**Nivel:** Intermedio | **Requiere:** Imágenes en `IMAGES`

Implementación completa de los primeros párrafos de un libro "Elige tu propia aventura" (ETPA):
- **Narrativa ramificada:** Demuestra cómo crear una historia con múltiples caminos y finales usando `OPTION` y `GOTO`.
- **Variables de configuración:** Usa variables para controlar modos de visualización (solo texto vs. con imágenes, posición de imágenes).
- **Sistema de color:** Diferencia entre texto narrativo y opciones usando diferentes colores de tinta.
- **Gestión de imágenes:** Carga imágenes SCR para ilustrar escenas clave de la aventura.
- **Estructura modular:** Organiza el código con etiquetas para cada párrafo/sección (`LABEL s1`, `LABEL s2`, etc.).
- **Subrutinas de pantalla:** Usa `GOSUB Pantalla` para gestionar diferentes modos de presentación.

Este ejemplo es ideal para crear aventuras conversacionales o librojuegos interactivos.

#### `examples\include_demo` - Organización multifichero
**Nivel:** Intermedio

Demuestra el uso del sistema `INCLUDE` para organizar proyectos grandes:
- **Separación de código:** El fichero principal `main.cyd` incluye otros ficheros con `INCLUDE "archivo.cyd"`.
- **Organización modular:**
  - `variables.cyd`: Declaraciones de variables
  - `common.cyd`: Subrutinas compartidas
  - `intro.cyd`: Secuencia de introducción
  - `chapter1.cyd` y `chapter2.cyd`: Capítulos independientes
- **Mantenibilidad:** Facilita el trabajo en equipo y la organización de proyectos complejos.
- **Reutilización:** Las subrutinas comunes pueden compartirse entre múltiples capítulos.

Consulta el fichero `examples\include_demo\README.md` para más detalles.

#### `examples\import_demo` - Rutinas nativas (IMPORT / CALL)
**Nivel:** Avanzado

Muestra cómo llamar a una rutina Z80 desde un guion con `IMPORT` / `CALL`:
- **Código nativo:** un pequeño `peek.asm` lee un byte de una dirección de memoria arbitraria, algo que la máquina virtual no puede hacer por sí sola.
- **ABI:** la rutina entra con `DE = FLAGS` e intercambia datos a través de variables.
- **Avanzado, bajo tu responsabilidad:** consulta la sección "Rutinas nativas (IMPORT / CALL)".

Consulta el fichero `examples\import_demo\README.md` para más detalles.

#### `examples\inline_asm` - Ensamblador inline (ASM / EXPORTS / USES / CYD_CALL)

**Nivel:** Avanzado

Escribe rutinas Z80 nativas **dentro del propio guion** con `ASM … ENDASM` y las
combina en una pequeña "librería":

- **`ASM` / `EXPORTS`:** un bloque con dos entradas que comparten código, sin fichero aparte.
- **Broker de arrays:** las rutinas leen un array `DIM` del guion por nombre (`ARR_stats`) con `CYD_ARR_MAP`, funcionando también si el array está en un banco paginado.
- **`USES` / `CYD_CALL`:** una rutina llama a otras de otro bloque (y otro banco) por el trampolín residente.
- **Código muerto:** las rutinas que nadie alcanza se descartan solas.

Consulta el fichero `examples\inline_asm\README.md` para más detalles.

### Ejemplos avanzados de gráficos

#### `examples\blit` - Introducción a BLIT
**Nivel:** Intermedio | **Requiere:** Imágenes en `IMAGES`

Introducción al comando `BLIT` para copiar sprites y gráficos:
- **Copia básica de gráficos:** Usa `BLIT x, y, width, height AT col, row` para copiar secciones de una imagen.
- **Bucle de dibujado:** Combina `BLIT` con bucles `WHILE` para rellenar la pantalla con un patrón.
- **Concepto fundamental:** Base para entender animaciones y gráficos más complejos.

#### `examples\blit_island` - Gráficos avanzados
**Nivel:** Intermedio-Avanzado

Ejemplo más sofisticado del uso de `BLIT`:
- **Composición de escenas:** Construye escenas complejas combinando múltiples sprites.
- **Optimización:** Demuestra técnicas para dibujar eficientemente.
- **Sprites múltiples:** Gestión de varios elementos gráficos en pantalla.

#### `examples\sprites` - Sprites con máscara
**Nivel:** Intermedio | **Requiere:** Imágenes en `IMAGES`

Muestra el uso de la librería `lib/sprites.cyd`: un personaje que camina y una
pelota que bota sobre un escenario nocturno, sin borrarlo:
- **Máscaras:** Cada sprite tapa solo su silueta (`sprDraw`); el cielo y las estrellas se ven alrededor.
- **Animación:** El personaje tiene 4 fotogramas en la hoja de sprites; en cada paso `sprX` apunta al siguiente.
- **Movimiento por caracteres y por píxeles:** El personaje avanza de carácter en carácter y la pelota sube y baja píxel a píxel (`sprPY`).
- **Varios huecos de guardado:** Cada uno guarda su fondo en su hueco (`sprSlot`) y se restauran en orden inverso, así el fondo queda bien cuando se cruzan.

#### `examples\sprites_px` - Sprites con X al píxel
**Nivel:** Intermedio | **Requiere:** Imágenes en `IMAGES`

El mismo escenario con la librería `lib/sprites_px.cyd`:
- **X al píxel:** El personaje camina 2 píxeles por paso con `sprPX`, en vez de carácter a carácter.
- **Coste:** Muestra la alternativa que ocupa más y pinta más despacio los sprites que no caen en un borde de carácter; si no hace falta la X al píxel, basta `lib/sprites.cyd`.

#### `examples\Rocky_Horror_Show` - Animación de personajes
**Nivel:** Avanzado

Implementa una pantalla de presentación animada:
- **Animación fotograma a fotograma:** Usa `BLIT` para crear animaciones cambiando los fotogramas.
- **Temporización precisa:** Combina `WAIT` con `BLIT` para controlar la velocidad de animación.
- **Sprites grandes:** Manejo de personajes de mayor tamaño en pantalla.

#### `examples\CYD_presents` - Efectos visuales complejos
**Nivel:** Avanzado

Ejemplo de cómo hacer efectos visuales:
- **Efectos de presentación:** Implementa animaciones tipo "demo scene" del Spectrum.
- **Sincronización:** Coordina múltiples elementos visuales con música.
- **Técnicas avanzadas:** Combina `BLIT`, `WAIT`, `PICTURE` y efectos de color.

La serie `blit` → `blit_island` → `Rocky_Horror_Show` → `CYD_presents` forma una progresión natural para dominar los gráficos en CYD.

#### `examples\Golden_Axe_select_character` - Selección dinámica con colores
**Nivel:** Avanzado | **Requiere:** Imágenes en `IMAGES`

Recrea una pantalla de selección de personajes tipo Golden Axe:
- **Detección de cambio de opción:** Usa `CHOOSE IF CHANGED THEN GOSUB` para ejecutar código cuando el jugador mueve el cursor.
- **Efectos de color dinámicos:** Usa `FILLATTR` para cambiar los atributos de color de áreas de la pantalla en tiempo real.
- **Resaltado de selección:** Ilumina el personaje seleccionado con un efecto de parpadeo usando bucles.
- **Efectos de fundido:** Implementa un efecto de desvanecimiento dividiendo la pantalla en 4 secciones con `FADEOUT`.
- **Información contextual:** Muestra texto descriptivo que cambia según el personaje seleccionado.
- **Funciones auxiliares:** `OPTIONSEL()` devuelve el índice de la opción actualmente seleccionada.

Este ejemplo es perfecto para crear menús de selección visualmente atractivos e interactivos.

### Ejemplos de proyectos completos

#### `examples\SCUMM_16` - Interfaz tipo SCUMM/LucasArts
**Nivel:** Avanzado

Implementación completa de una interfaz de aventura gráfica tipo SCUMM (como Monkey Island o Maniac Mansion):
- **Ventanas múltiples:** Divide la pantalla en área de gráficos, área de texto y área de verbos.
- **Menú de verbos:** Implementa un menú de 9 verbos (3x3) en la parte inferior de la pantalla.
- **Sistema de dos niveles:** Primer nivel para seleccionar verbo, segundo nivel para seleccionar objeto/dirección.
- **Visualización de sprites:** Usa `BLIT` para copiar la imagen de localidad y los verbos.
- **Gestión de objetos:** Imprime una lista de objetos visibles en la localidad.
- **Juego de caracteres personalizado:** Carga un juego de caracteres de 4x8 para texto más compacto usando `CHARSET 1`.
- **Retroalimentación visual:** Cambia el color del verbo seleccionado con `FILLATTR`.
- **Organización modular:** Usa subrutinas para imprimir objetos, direcciones y gestionar la selección.

Este ejemplo es una plantilla excelente para crear aventuras gráficas de tipo point-and-click.

#### `examples\Delerict` - Aventura completa con motor propio
**Nivel:** Avanzado-Experto | **Requiere:** Imágenes en `IMAGES` | **Target:** 128K

Una aventura espacial pequeña pero completa, con principio, final y diez localidades ilustradas. Eres el único superviviente de la tripulación de la "Carl Sagan": tienes que entrar en un pecio alienígena, recuperar el artefacto que guarda y volver a tu cápsula antes de que la criatura que lo custodia te alcance. Muestra cómo construir un motor de aventuras completo sobre CYD:
- **Interfaz por menús:** verbos en una rejilla de 3×3 (`MENUCONFIG`) con tres páginas (acciones, más acciones y opciones) y un menú de movimiento con ocho direcciones (N, S, E, O, Subir, Bajar, Entrar, Salir). El objeto se elige en un selector con iconos copiados con `BLIT`.
- **Sistema de objetos:** atributos en máscaras de bits (`0b00000001`) que indican qué verbos admite cada objeto, y localización de cada objeto en una variable (en una localidad, llevado, puesto o fuera del juego).
- **Gráficos de localidades:** una imagen por localidad y variantes que reflejan el estado (puerta forzada, galería a oscuras, consola encendida...), dibujadas con `PICTURE` y `BLIT`.
- **Puzles y estado:** salidas que dependen de lo que has hecho, textos dinámicos, contadores de turnos (radiación, la criatura, la huida final) y varios finales: la huida con el artefacto, la muerte y abandonar la misión.
- **Grabar y cargar:** guarda la partida en memoria con `RAMSAVE` y la recupera con `RAMLOAD`; también permite reiniciar.
- **Controles:** elige un joystick Sinclair o de cursor con `MENUJOY` y redefine las teclas de los menús con `MENUKEY`, preguntándolas con `INKEY(0)`.
- **Gráficos generados:** las imágenes se generan con `make_images.py`, un guion de Python puro que dibuja con perspectiva y tramado respetando los atributos del Spectrum.

Es el ejemplo más complejo y sirve de base para aventuras de texto tradicionales o híbridas (texto y gráficos). El fichero `README.md` del ejemplo describe su estructura y contiene la solución.

### Ejemplo para ZX-V

#### `examples\zxv_demo` - Lo que añade ZX-V
**Nivel:** Principiante | **Requiere:** ZX-V (target `zxv`)

Un menú con cuatro demostraciones de lo que CYD puede hacer en ZX-V (ver [Target ZX-V](#target-zx-v)):
- **Color por píxel:** `INK` y `PAPER` de 0 a 15, con colores brillantes y normales en la misma celda.
- **La paleta:** seis franjas de colores que giran con `PALETTE` y luego vuelven a ser los de siempre.
- **Una imagen PNG con fundidos:** `FADEOUT` y `FADEIN` alrededor de una imagen de 16 colores sin *color clash*.
- **Muestras y efectos:** `SAMPLE` (un trueno y una campana, con panorama) y `AYFX` (un láser, una explosión y una moneda).

Sus recursos los genera `make_assets.py`. Trae su `zxv_demo.zxv` para abrirlo en el emulador de ZX-V.

### Cómo usar los ejemplos

**Para probarlos sin compilar:**
Cada directorio incluye un fichero `.tap` precompilado que puedes cargar directamente en tu emulador de ZX Spectrum favorito.

**Para compilarlos tú mismo:**
Cada ejemplo es un [proyecto](#proyectos): su `cyd_project.ini` indica su guion principal y su target. Compílalo donde está, sin copiar nada:
- Windows: `make_adv.cmd examples\test`, o arrastra la carpeta del ejemplo sobre `make_adv.cmd`.
- Linux/macOS: `./make_adv.sh examples/test`.
- GUI: **Abrir…** y la carpeta del ejemplo.

El fichero compilado queda en la carpeta `OUTPUT/` del ejemplo (y, la primera vez, un `tokens.json` en la carpeta del ejemplo si no lo tiene).

**Recomendación de estudio:**
Se recomienda estudiar los ejemplos en este orden para una curva de aprendizaje gradual:
1. `test` → Conceptos básicos
2. `multicolumn_menu` → `menu_keys` → Menús
3. `guess_the_number` → Lógica de juego
4. `windows` → Interfaz dividida
5. `input_test` → Entrada avanzada
6. `ETPA_ejemplo` → Narrativa ramificada
7. `include_demo` → Organización de código
8. `blit` → `blit_island` → `Rocky_Horror_Show` → `CYD_presents` → Gráficos progresivamente más complejos
9. `Golden_Axe_select_character` → Efectos visuales dinámicos
10. `SCUMM_16` → Interfaz tipo LucasArts
11. `Delerict` → Una aventura completa con su propio motor

---

## Juego de caracteres

El motor soporta un juego de 256 caracteres, con 8 píxeles de altura y tamaño variable de ancho de 1 a 8 píxeles. El juego de caracteres por defecto incluido tiene un tamaño 6x8, junto con un juego alternativo de tamaño 4x8 a partir del carácter 144. Este es el juego de caracteres por defecto, ordenados de izquierda a derecha y de arriba a abajo:

![Juego de caracteres por defecto](assets/default_charset.png)

Los caracteres corresponden con el ASCII estándar, excepto los caracteres propios del castellano, que corresponden a las siguientes posiciones para los dos juegos de caracteres:

| Carácter | Posición 6x8 | Posición 4x8 |
| -------- | ------------ | ------------ |
| 'ª'      | 16           | 144          |
| '¡'      | 17           | 145          |
| '¿'      | 18           | 146          |
| '«'      | 19           | 147          |
| '»'      | 20           | 148          |
| 'á'      | 21           | 149          |
| 'é'      | 22           | 150          |
| 'í'      | 23           | 151          |
| 'ó'      | 24           | 152          |
| 'ú'      | 25           | 153          |
| 'ñ'      | 26           | 154          |
| 'Ñ'      | 27           | 155          |
| 'ç'      | 28           | 156          |
| 'Ç'      | 29           | 157          |
| 'ü'      | 30           | 158          |
| 'Ü'      | 31           | 159          |

Los caracteres del 127 al 143 (empezando desde cero, ambos incluidos) son especiales. Son utilizados como iconos en las opciones, es decir, en donde aparece una opción cuando se procesa el comando `OPTION`, y como indicadores de espera con un `WAITKEY` o al cambiar de página si el comando `PAGEPAUSE` está activo.

- El carácter 127 es el carácter usado cuando una opción no está seleccionada en un menú. (En rojo en la captura inferior)
- Los caracteres del 128 al 135 forman el ciclo de animación de una opción seleccionada en un menú. (En verde en la captura inferior)
- Los caracteres del 136 al 143 forman el ciclo de animación del indicador de espera. (En azul en la captura inferior)

![Caracteres especiales](assets/special_characters.png)

El compilador dispone de dos parámetros, `-c` para importar un juego de caracteres nuevo, y `-C` para exportar el juego de caracteres actualmente empleado, por si puede servir de plantilla o realizar personalizaciones.

Este es el formato de importación/exportación del juego de caracteres:

```python
[{"Id": 0, "Character": [255, 128, ...], "Width":8}, {"Id": 1, "Character": [0, 1, ...], "Width":6}, ...]
```

Es un JSON con un array de registros de tres campos:

- _Id_: número del carácter de 0 a 255, que no se puede repetir.
- _Character_: un array de 8 números que corresponde con el valor de los bytes del carácter y, por tanto, no puede haber valores mayores de 255. Cada byte corresponde con los píxeles de cada línea del carácter.
- _Width_: el ancho en píxeles del carácter (los valores no pueden ser menores que 1 ni mayores que 8). Dado que el tamaño de cada línea del carácter del campo anterior es 8, los píxeles que sobren por la derecha serán descartados.

Para facilitar la tarea de creación de un juego de caracteres alternativo, se ha incluido la herramienta [CYD Character Set Converter](#cyd-character-set-converter) o cyd_chr_conv. Esta herramienta permite convertir fuentes en formato `.chr`, `.ch8`, `.ch6` y `.ch4` creadas con ZxPaintbrush en el formato JSON anteriormente mencionado. Además, en el directorio `assets` de la distribución podrás encontrar el fichero `default_charset.chr` con la fuente por defecto para que puedas editarla y personalizarla con dicho programa.

---

## Códigos de error

La aplicación puede generar errores en tiempo de ejecución. Los errores son de dos tipos, de disco y del motor.

Los errores de motor son, como su nombre indica, los errores propios del motor cuando detecta una situación anómala. Son los siguientes:

- System Error 1: El recurso accedido no existe. Es debido a que se ejecuta PICTURE o TRACK con un índice que no existe en la aventura, debido a que no se ha cargado la imagen o pista correspondiente al compilar. Sin `--debug-stack`, un `RETURN` sin `GOSUB` previo también suele acabar en este error.
- System Error 2: Se han creado demasiadas opciones, se ha superado el límite de opciones posibles.
- System Error 3: No hay opciones disponibles, se ha lanzado un comando `CHOOSE` sin tener antes ninguna `OPTION` declarada.
- System Error 4: Un carácter del juego de caracteres mide más de 8 píxeles de ancho.
- System Error 5: No hay un módulo de música cargado para reproducir.
- System Error 6: Código de instrucción inválido.
- System Error 7: Acceso a posición del array fuera del rango.
- System Error 8: Opción perdida. Al desplazarse el texto, las opciones declaradas se desplazan hacia arriba, si una de ellas sale por el límite superior de los márgenes, se genera este error.
- System Error 9: `RETURN` sin ningún `GOSUB` pendiente. Solo se comprueba al compilar con `--debug-stack`.
- System Error 10: Demasiados `GOSUB` anidados: se ha llenado la pila de llamadas, normalmente porque una subrutina sale con `GOTO` en lugar de `RETURN` y se repite. Solo se comprueba al compilar con `--debug-stack`.

Para saber dónde se produjo un error de sistema, compila con `--debug-errors`. El mensaje añade la posición de la instrucción que lo produjo, por ejemplo `SYSTEM ERROR No:7 at 0:42582` (bloque 0, dirección 42582), y el compilador escribe junto al juego un fichero `.map` con la posición de cada sentencia del guion:

```
0:42577	aventura.cyd:12	SET_D	1
0:42580	aventura.cyd:13	PUSH_I	15
0:42582	aventura.cyd:13	PUSH_VAL_ARRAY	15
0:42586	aventura.cyd:13	POP_SET	15
```

La sentencia que buscas es la última de ese bloque cuya dirección no es mayor que la del mensaje. La última columna es dónde empieza la sentencia dentro de su línea. En la GUI no hace falta buscarla: pega el mensaje, o solo `0:42582`, en el campo **Error del juego** y te dice la línea y abre el fichero en ella. Los errores 9 y 10 solo existen con `--debug-stack`, así que para ellos hay que usar las dos opciones.

Sin `--debug-errors` el intérprete no cambia. Con ella, cada instrucción que puede dar un error de sistema y que usa el juego (las que imprimen texto, `GOSUB`/`RETURN`, `OPTION`/`CHOOSE`, `PICTURE`, `TRACK`/`PLAY`/`LOOP` y los arrays) apunta dónde está, lo que le añade 3 bytes, y el mensaje de error ocupa unos 43 más; el resto de instrucciones no se hace más lento. Como la tabla de instrucciones del intérprete va alineada, esos bytes a veces caben en el hueco de alineación y otras hacen crecer el intérprete 256 bytes.

Los errores de disco son los errores que pudiesen ocasionarse cuando el motor del juego accede al disco o a la tarjeta de almacenamiento. Se muestran en pantalla como `DISK ERROR No:` seguido del código, y detienen la ejecución del juego (a diferencia de los errores recuperables de `SAVE`/`LOAD`, que se consultan con `SAVERESULT()`).

En el target **plus3** corresponden con los errores de +3DOS:

- Disk Error 0: Drive not ready
- Disk Error 1: Disk is write protected
- Disk Error 2: Seek fail
- Disk Error 3: CRC data error
- Disk Error 4: No data
- Disk Error 5: Missing address mark
- Disk Error 6: Unrecognised disk format
- Disk Error 7: Unknown disk error
- Disk Error 8: Disk changed whilst +3DOS was using it
- Disk Error 9: Unsuitable media for drive
- Disk Error 20: Bad filename
- Disk Error 21: Bad parameter
- Disk Error 22: Drive not found
- Disk Error 23: File not found
- Disk Error 24: File already exists
- Disk Error 25: End of file
- Disk Error 26: Disk full
- Disk Error 27: Directory full
- Disk Error 28: Read-only file
- Disk Error 29: File number not open (or open with wrong access)
- Disk Error 30: Access denied (file is in use already)
- Disk Error 31: Cannot rename between drives
- Disk Error 32: Extent missing (which should be there)
- Disk Error 33: Uncached (software error)
- Disk Error 34: File too big (trying to read or write past 8 megabytes)
- Disk Error 35: Disk not bootable (boot sector is not acceptable to DOS BOOT)
- Disk Error 36: Drive in use (trying to re-map or remove a drive with files open)

La aparición de estos errores ocurre cuando se accede al disco, al buscar más trozos de texto, imágenes, etc. Si aparece el error 23 (File not found), suele ser que se haya olvidado incluir algún fichero necesario en el disco. Otros errores ya suponen algún error de la unidad de disco o del propio disco.

En el target **esxdos** (interfaces divMMC/divIDE con tarjeta SD) corresponden con los códigos de error de esxDOS:

- Disk Error 1: O.K. (sin error)
- Disk Error 2: Nonsense in esxDOS (operación sin sentido)
- Disk Error 3: Statement end error
- Disk Error 4: Wrong file type (tipo de fichero incorrecto)
- Disk Error 5: No such file or directory (fichero o directorio no encontrado)
- Disk Error 6: I/O error (error de entrada/salida)
- Disk Error 7: Invalid filename (nombre de fichero inválido)
- Disk Error 8: Access denied (acceso denegado)
- Disk Error 9: Drive full (tarjeta/disco lleno)
- Disk Error 10: Invalid I/O request (petición de E/S inválida)
- Disk Error 11: No such drive (unidad no encontrada)
- Disk Error 12: Too many open files (demasiados ficheros abiertos)
- Disk Error 13: Bad file descriptor (descriptor de fichero inválido)
- Disk Error 14: No such device (dispositivo no encontrado)
- Disk Error 15: File pointer overflow (desbordamiento del puntero de fichero)
- Disk Error 16: Is a directory (es un directorio)
- Disk Error 17: Not a directory (no es un directorio)
- Disk Error 18: File already exists (el fichero ya existe)
- Disk Error 19: Invalid path (ruta inválida)
- Disk Error 20: No SYS (falta el sistema)
- Disk Error 21: Path too long (ruta demasiado larga)
- Disk Error 22: No such command (comando no encontrado)
- Disk Error 23: File in use (fichero en uso)
- Disk Error 24: File is read only (fichero de solo lectura)
- Disk Error 25: Verify failed (fallo de verificación)
- Disk Error 26: Loading .KO failed (fallo de carga)
- Disk Error 27: Directory not empty (directorio no vacío)
- Disk Error 28: MAPRAM is active
- Disk Error 29: Drive is busy (unidad ocupada)
- Disk Error 30: Unknown filesystem (sistema de ficheros desconocido)
- Disk Error 31: Device is busy (dispositivo ocupado)

En el caso de esxDOS, el error más habitual es el 5 (No such file or directory), que suele indicar que se ha olvidado copiar en la tarjeta SD algún fichero necesario (la imagen `.CSC`, la música `.BIN`, la partida `.SAV` o el propio fichero de datos `.DAT` del juego).

---

## Herramientas externas

Herramientas de otros autores para crear aventuras con CYD y para jugarlas. No forman parte de CYD: cada una tiene su autor, su licencia y su forma de uso.

### CYD Studio

Editor visual de librojuegos para CYD que funciona en el navegador, también sin conexión. La historia se dibuja como un grafo de escenas, con los enlaces rotos en rojo; cada escena se escribe con la sintaxis de CYD y se puede probar en un simulador de Spectrum integrado. Exporta el guion `.cyd`, o un proyecto `.zip` listo para compilar con su `cyd_project.ini`, las imágenes y los scripts de compilación, y convierte imágenes PNG o JPG en pantallas `.scr`.

- Autor: Tranqui69
- Para usarlo: [casioriginal.com/cyd/cyd-editor](https://casioriginal.com/cyd/cyd-editor/)
- Código fuente: [github.com/hadessoft/cyd-editor](https://github.com/hadessoft/cyd-editor)

### CYD Player

Biblioteca de aventuras hechas con CYD que se juegan en el navegador, sin instalar nada, con un emulador de Spectrum integrado. Cada juego tiene su ficha, su portada y sus controles, y se puede jugar con el teclado o con un joystick Kempston.

- Autor: Tranqui69
- Para jugar: [casioriginal.com/cyd/cyd-games](https://casioriginal.com/cyd/cyd-games/)

### ZX Story Flow

Editor visual de aventuras por opciones que funciona en el navegador. Cada pantalla de la historia es un nodo y sus opciones se conectan, arrastrando con el ratón, con las pantallas a las que llevan, así que se ve de un vistazo el mapa entero de la aventura. Puede exportar la aventura como guion de CYD y, además, como un TAP en BASIC listo para jugar o como guion para el motor MuCho.

- Autor: rtorralba (Juntelart en itch.io)
- Para usarlo: [juntelart.itch.io/zx-story-flow](https://juntelart.itch.io/zx-story-flow)
- Código fuente: [github.com/rtorralba/zx-story-flow](https://github.com/rtorralba/zx-story-flow)

---

## Referencias y agradecimientos

- David Beazley por [PLY](https://github.com/dabeaz/ply)
- Einar Saukas por el compresor [ZX0](https://github.com/einar-saukas/ZX0) y ZX7.
- Mokona por su versión del [compresor ZX0 para Python](https://gitea.zaclys.com/Mokona/pyZX0.git).
- Sylvain Glaize por la versión del descompresor [ZX0 para Python](https://gitea.zaclys.com/Mokona/pyZX0).
- DjMorgul por el buscador de abreviaturas, adaptado de [Daad Reborn Tokenizer](https://github.com/daad-adventure-writer/DRT)
- Shiru por [BeepFx](http://shiru.untergrund.net).
- Seasip por mkp3fs de [Taptools](http://www.seasip.info/ZX/unix.html).
- [Sergey.V.Bulba](http://bulba.untergrund.net) por el reproductor de Vortex Tracker.
- Augusto Ruiz por el [reproductor de WyzTracker](https://github.com/AugustoRuiz/WYZPlayer).
- Al equipo responsable del ensamblador [SjASMPlus](https://github.com/z00m128/sjasmplus).
- [Tranqui69](https://mastodon.social/@tranqui69) por el logotipo, el editor [CYD Studio](#cyd-studio), el [CYD Player](#cyd-player) y su apoyo.
- XimoKom, Javier Fopiani y Fran Kapilla por su inestimable ayuda en las pruebas del motor.
- Pablo Martínez Merino por la ayuda con el testeo en Linux y ejemplos.
- Sergio ThePoPe por meterme el gusanillo del +3.
- [El_Mesías](https://twitter.com/El__Mesias__), [Arnau Jess](https://twitter.com/arnauballe) y [Javi Ortiz](https://twitter.com/tbrazil_speccy) por la difusión.
- Al Club de Aventuras AD [CAAD](https://caad.club) por el apoyo.
- A todos los miembros del [grupo de Telegram de `Choose your Destiny`](https://t.me/+aUfKiqBUc2FiNDhk).

---

## Licencias

Este paquete de software está sometido a diferentes licencias dependiendo de sus componentes:

- El compilador está bajo licencia [GNU Affero General Public License v3.0](https://www.gnu.org/licenses/agpl-3.0.en.html).

- El intérprete (la parte ejecutable en la máquina objetivo) se encuentra bajo la siguiente licencia:

```text
Choose Your Destiny 

Copyright (c) 2025 Sergio Chico (Cronomantic)

Por la presente se concede permiso, libre de cargos, a cualquier persona que obtenga una copia de este software y de los archivos de documentación asociados (el "Software"), a utilizar el Software sin restricción, incluyendo sin limitación los derechos a usar, copiar, modificar, fusionar, publicar, distribuir, y/o vender copias del Software, y a permitir a las personas a las que se les proporcione el Software a hacer lo mismo, sujeto a las siguientes condiciones:

- El aviso de copyright anterior y este aviso de permiso se incluirán en todas las copias o partes sustanciales del Software.

- El aviso del copyright anterior y/o uno de los logotipos del proyecto deben estar indicados de forma visible tanto en la pantalla de carga y/o dentro de los propios programas que incluyan este Software, así como en la web de descarga en caso de copia digital y/o en la portada en caso de copia física.

- EL SOFTWARE SE PROPORCIONA "COMO ESTÁ", SIN GARANTÍA DE NINGÚN TIPO, EXPRESA O IMPLÍCITA, INCLUYENDO PERO NO LIMITADO A GARANTÍAS DE COMERCIALIZACIÓN, IDONEIDAD PARA UN PROPÓSITO PARTICULAR E INCUMPLIMIENTO. EN NINGÚN CASO LOS AUTORES O PROPIETARIOS DE LOS DERECHOS DE AUTOR SERÁN RESPONSABLES DE NINGUNA RECLAMACIÓN, DAÑOS U OTRAS RESPONSABILIDADES, YA SEA EN UNA ACCIÓN DE CONTRATO, AGRAVIO O CUALQUIER OTRO MOTIVO, DERIVADAS DE, FUERA DE O EN CONEXIÓN CON EL SOFTWARE O SU USO U OTRO TIPO DE ACCIONES EN EL SOFTWARE.
```

- [PyZX0](https://gitea.zaclys.com/Mokona/pyZX0) está sometido a licencia [BSD-3](https://github.com/cronomantic/ChooseYourDestiny/blob/main/src/cydc/cydc/pyZX0/LICENSE).

- El [reproductor de WyzTracker](https://github.com/AugustoRuiz/WYZPlayer) está bajo licencia [MIT](https://github.com/AugustoRuiz/WYZPlayer/blob/main/LICENSE)

- [PLY](https://github.com/dabeaz/ply) está sometido a licencia [BSD-3](https://github.com/cronomantic/ChooseYourDestiny/blob/main/src/cydc/cydc/ply/yacc.py).

- [BeepFx](http://shiru.untergrund.net) está bajo licencia [WTFPL v.2](https://wtfpl2.com).

En términos sencillos, significa que si usas este motor para hacer un juego, siempre tienes que indicar en la pantalla de carga o dentro del propio juego que se ha realizado con `CYD` o usar alguno de los logotipos de proyecto (incluidos en el directorio `assets`). También debes hacerlo en la web de descarga si distribuyes el juego online, y en la caja o recipiente del medio si lo distribuyes de forma física. Aparte de la anterior condición, el juego realizado **SIEMPRE** será de tu propiedad y autoría; puedes venderlo o distribuirlo sin necesidad de publicar el código fuente ni recursos artísticos.
Sin embargo, la herramienta está bajo licencia AGPL, lo que significa que si la modificas o haces una versión propia, tienes obligación de publicar el código e indicar que está basado en este proyecto.
