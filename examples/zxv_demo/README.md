# `examples/zxv_demo` — Lo que añade ZX-V

Un menú con cuatro demostraciones de lo que CYD puede hacer en
[ZX-V](https://github.com/cronomantic/ZX-V) y no en el Spectrum. Solo
funciona con el target `zxv`.

![Captura en el emulador de ZX-V](screenshot.png)

## Qué demuestra

- **Color por píxel**: `INK` y `PAPER` de 0 a 15, y cada letra con sus
  colores aunque comparta celda con otra: rojo brillante y rojo normal en la
  misma línea, o tinta brillante sobre papel normal.
- **La paleta**: seis franjas de papel con los colores 9 a 14, a los que
  `PALETTE` va dando los de un arcoíris que gira; al acabar vuelven a ser los
  de siempre.
- **Una imagen PNG con fundidos**: `FADEOUT 25` funde la pantalla a negro, la
  imagen se carga y se dibuja sin que se vea, y `FADEIN 25` la descubre. La
  imagen, una puesta de sol de 256x144, lleva cada píxel de su color, sin
  *color clash*.
- **Muestras y efectos AYFX**: `SAMPLE` toca un trueno y una campana (por la
  izquierda o por la derecha, con `SAMPLE n, volumen, panorama`), sin esperar a
  que acaben; `AYFX` toca un láser, una explosión y una moneda en el segundo
  AY.

## Los recursos

- `IMAGES/000.png`: la puesta de sol, con los 16 colores de siempre.
- `SAMPLES/000.wav` y `SAMPLES/001.wav`: el trueno y la campana.
- `AYFX.afb`: el banco con los tres efectos.

Todos los genera `make_assets.py`, en Python y sin librerías; para cambiarlos,
edítalo y vuelve a ejecutarlo (`python make_assets.py`).

## Compilar y probar

El ejemplo es un proyecto (su `cyd_project.ini` dice el fichero principal,
`zxv_demo.cyd`, el target, `zxv`, y dónde están las muestras y el banco AYFX)
y se compila donde está, desde la carpeta de CYD:

```
make_adv.cmd examples\zxv_demo        (Windows; o arrastra la carpeta sobre make_adv.cmd)
./make_adv.sh examples/zxv_demo       (Linux, macOS)
```

o con *Abrir…* en la GUI. Lo compilado queda en `examples/zxv_demo/OUTPUT/`.

Para verlo, el emulador de ZX-V (de sus
[*releases*](https://github.com/cronomantic/ZX-V/releases)) descomprimido en
`tools/`: la GUI con el emulador interno, o `make_adv` con
`RUN_EMULATOR=internal`, lo abren con la carpeta de salida como tarjeta. En la
máquina, copia el `.zxv` a la tarjeta y cárgalo con `LOAD "zxv_demo"`.
