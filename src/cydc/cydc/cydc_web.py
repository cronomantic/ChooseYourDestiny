# ==============================================================================
# Choose Your Destiny
#
# Copyright (c) 2026 Sergio Chico (Cronomantic)
#
# Same license as the rest of CYD (see LICENSE).
# ==============================================================================
"""The web target: an adventure as one web page.

The page carries the CYD interpreter written in JavaScript (the .js files of
web/, next to this module) and the adventure: the same banks as the zxv target
(cydc_zxv.zxv_items), packed in the ZXVBANK1 format and written in base64.
The interpreter is a port of the ZX-V runtime (src/zxv): it reads the banks
the same way. doc/dev/WEB_TARGET_DESIGN.md has the design.

Banks besides those of zxv:
    load    the loading screen, the .scr as it is (6912 bytes)
"""

import base64
import html
import os

from cydc_zxv import pack_banks, zxv_items

# The interpreter's files, in the order they go in the page: plain scripts
# (no import or export) that share one scope.
RUNTIME_FILES = (
    "platform.js",
    "zx0.js",
    "screen.js",
    "input.js",
    "text.js",
    "save.js",
    "natives.js",
    "music.js",
    "wyz.js",
    "sound.js",
    "vm.js",
    "main.js",
)


def web_dir():
    """The folder with the interpreter and the page template."""
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")


def runtime_js(folder=None):
    """The interpreter: function cyd_engine(PLAT), its files one after the
    other inside it (platform.js says what PLAT is)."""
    folder = folder or web_dir()
    parts = ["function cyd_engine(PLAT) {"]
    for name in RUNTIME_FILES:
        with open(os.path.join(folder, name), encoding="utf-8") as f:
            parts.append(f"// ---- {name}\n" + f.read())
    parts.append("return cyd_api;\n}")
    return "\n".join(parts)


def page(title, banks, folder=None):
    """The page: the template with the title, the interpreter and the banks
    (bytes of pack_banks)."""
    folder = folder or web_dir()
    with open(os.path.join(folder, "page.html"), encoding="utf-8") as f:
        template = f.read()
    js = runtime_js(folder)
    # Nothing in a <script> may close it.
    js = js.replace("</script", "<\\/script")
    # The synthesizer runs apart, in an AudioWorklet: the page takes its text.
    with open(os.path.join(folder, "synth.js"), encoding="utf-8") as f:
        synth = f.read().replace("</script", "<\\/script")
    game = base64.b64encode(banks).decode("ascii")
    game = "\n".join(game[i : i + 120] for i in range(0, len(game), 120))
    return (
        template.replace("{{TITLE}}", html.escape(title))
        .replace("{{GAME}}", game)
        .replace("{{SYNTH}}", synth)
        .replace("{{RUNTIME}}", js)
    )


def build_web(codegen, code, tokens, font, output_file, name, slice_text, pause_start,
              show_bytecode=False, mode=0, load_scr=None, title=None, **resources):
    """Generate the bytecode and write the page. Takes the resources of
    cydc_zxv.zxv_items. Returns a summary dict (chunks, sizes)."""
    items, info = zxv_items(codegen, code, tokens, font, name, slice_text, pause_start,
                            show_bytecode=show_bytecode, mode=mode, load_scr=load_scr,
                            **resources)
    if load_scr is not None:
        items.append(("load", bytes(load_scr)))
    banks = pack_banks(items, 0, 0, 0)
    out = page(title or name or "CYD", banks).encode("utf-8")
    with open(output_file, "wb") as f:
        f.write(out)
    info["size"] = len(out)
    return info
