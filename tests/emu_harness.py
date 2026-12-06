"""Headless emulator harness for automated runtime verification.

Compiles a ``.cyd`` source, runs the resulting program in **ZEsarUX** with no
window (``--vo null --ao null``) and reads the engine's ``FLAGS`` variable array
back over the **ZRCP** remote protocol. This lets tests check *runtime* behaviour
(not just that things compile) with no human loading the program by hand.

Why this exists: untested runtime changes are what silently broke the Dandanator
support. This closes that loop — anything that runs on the Spectrum can now be
asserted automatically.

Requirements (all under ``tools/``): ``sjasmplus`` and a ``ZEsarUX_*`` build.
``find_*`` return ``None`` when a tool is missing so callers can skip gracefully.

Typical use (put every test case in ONE program to amortise the ~5s emulator
start, storing each result in a distinct variable, then read them all at once):

    from emu_harness import run_cyd, emulator_available
    flags = run_cyd(SOURCE, n_bytes=16)   # bytes of FLAGS[0..15]
    assert flags[4] == 42
"""

import glob
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
CYDC = REPO / "src" / "cydc" / "cydc" / "cydc.py"
MLD2ROM = REPO / "mld2rom.py"
_PROMPT = b"command> "

# ZEsarUX machine id per CYD target (run_cyd starts 48k; pass this to run_in_zesarux
# to actually exercise the banked / disk / Dandanator paths).
MACHINE_BY_MODEL = {
    "48k": "48k",
    "128k": "128k",
    "plus3": "p3",
    "mld": "48k",       # strict 48K Dandanator
    "mld128": "128k",   # banked Dandanator
    "esxdos": "128k",   # divMMC/esxDOS on a 128K machine (F1: resident)
}


def find_sjasmplus():
    exe = "sjasmplus.exe" if os.name == "nt" else "sjasmplus"
    p = REPO / "tools" / exe
    if p.is_file():
        return str(p)
    from shutil import which
    return which("sjasmplus")


def find_zesarux():
    """Newest ZEsarUX build under tools/ (or on PATH)."""
    exe = "zesarux.exe" if os.name == "nt" else "zesarux"
    cands = sorted(glob.glob(str(REPO / "tools" / "ZEsarUX*" / exe)))
    if cands:
        return cands[-1]  # highest version dir sorts last
    from shutil import which
    return which("zesarux")


def emulator_available():
    return bool(find_sjasmplus() and find_zesarux())


def _parse_label_addr(lst_path, label):
    """Extract the address of ``label`` from a sjasmplus listing.

    Listing rows look like ``  307  5D00              FLAGS:``. Used for FLAGS and
    also for VTR_START (the Vortex player state block) in the media tests.
    """
    pat = re.compile(r"^\s*\d+\s+([0-9A-Fa-f]{4})\s+" + re.escape(label) + r":")
    with open(lst_path, "r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            m = pat.search(line)
            if m:
                return int(m.group(1), 16)
    return None


def _parse_flags_addr(lst_path):
    """Address of the FLAGS variable array (interpreter state)."""
    return _parse_label_addr(lst_path, "FLAGS")


def compile_cyd(source, model, workdir, images=None, tracks=None, extra_args=()):
    """Compile ``source`` under ``workdir``; return (image_path, flags_addr).

    The image is a TAP for tape targets and a DSK for the +3 (disk) target;
    ZEsarUX ``smartload`` loads either.

    ``images`` / ``tracks`` are lists of asset files (``NNN.scr`` / ``NNN.pt3``)
    to drop into ``IMAGES/`` / ``TRACKS/`` under ``workdir`` and expose to the
    compiler via ``-img`` / ``-trk``. On esxdos the compiled media (``NNN.CSC`` /
    ``NNN.BIN``) is emitted into the output dir, which the caller uses as the SD
    root, so the streaming disk path can serve them.

    ``extra_args`` are passed to the compiler before the positional arguments;
    relative paths in them resolve against ``workdir``.
    """
    sj = find_sjasmplus()
    if not sj:
        raise RuntimeError("sjasmplus not found under tools/")
    src = Path(workdir) / "test.cyd"
    src.write_text(source, encoding="utf-8")
    # -v makes run_assembler keep the .lst listing (we parse FLAGS from it);
    # --keep-temp keeps it, in cyd_tmp/ of the output folder.
    cmd = [sys.executable, str(CYDC), "-v", "--keep-temp"]
    if images:
        idir = Path(workdir) / "IMAGES"
        idir.mkdir(exist_ok=True)
        for f in images:
            shutil.copy(f, idir / Path(f).name)  # NNN.scr (lowercase ext)
        cmd += ["-img", str(idir)]
    if tracks:
        tdir = Path(workdir) / "TRACKS"
        tdir.mkdir(exist_ok=True)
        for f in tracks:
            # the compiler globs NNN.PT3 uppercase (cydc.py:738)
            shutil.copy(f, tdir / (Path(f).stem + ".PT3"))
        cmd += ["-trk", str(tdir)]
    cmd += list(extra_args)
    cmd += [model, "test.cyd", sj, "."]
    proc = subprocess.run(
        cmd, cwd=workdir, capture_output=True, text=True, timeout=120,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"compilation failed:\n{proc.stdout[-1500:]}\n{proc.stderr[-1500:]}"
        )
    if model == "plus3":
        image = next(iter(Path(workdir).glob("*.DSK")), None)
        if image is None:
            raise RuntimeError("no DSK produced")
    else:
        image = Path(workdir) / "test.tap"
        if not image.is_file():
            raise RuntimeError("no TAP produced")
    lst = Path(workdir) / "cyd_tmp" / "cyd.lst"
    flags_addr = _parse_flags_addr(lst) if lst.is_file() else None
    if flags_addr is None:
        raise RuntimeError("could not determine FLAGS address from listing")
    return str(image), flags_addr


def _recv_until_prompt(s, timeout):
    s.settimeout(timeout)
    buf = b""
    try:
        while _PROMPT not in buf:
            chunk = s.recv(8192)
            if not chunk:
                break
            buf += chunk
    except socket.timeout:
        pass
    return buf


def _cmd(s, c, timeout=8.0):
    s.sendall(c.encode() + b"\n")
    return _recv_until_prompt(s, timeout)


def _read_mem(s, addr, length):
    r = _cmd(s, f"read-memory {addr} {length}", timeout=12.0)
    h = b"".join(ln.strip() for ln in r.split(b"\n") if _PROMPT not in ln)
    h = h.replace(b"command>", b"").strip()
    try:
        return bytes.fromhex(h.decode(errors="ignore"))
    except ValueError:
        return b""


def _pc(s):
    r = _cmd(s, "get-registers")
    i = r.find(b"PC=")
    if i < 0:
        return None
    try:
        return int(r[i + 3 : i + 7], 16)
    except ValueError:
        return None


# ZRCP port of the emulator. Another session running its own tests at the same
# time sets CYD_ZRCP_PORT to another port, so they don't share the emulator.
ZRCP_PORT = int(os.environ.get("CYD_ZRCP_PORT", "10000"))


def run_in_zesarux(tap_path, flags_addr, n_bytes=16, port=ZRCP_PORT, max_wait=25.0,
                   machine="48k", dandanator_rom=None, esxdos_root=None,
                   extra_reads=(), keys=(), joystick=None):
    """Load+run headless, return FLAGS[0:n_bytes] once the run is stable.

    ``machine`` picks the ZEsarUX model ("48k", "128k", "p3", ...); use it to
    exercise the banked / disk runtime paths.

    ``dandanator_rom`` (a 512 KB ROM from ``mld2rom.py``) runs the MLD/Dandanator
    path instead of smartloading a tape: it enables Dandanator emulation and
    presses the cartridge button (**required** — without the press ZEsarUX stays
    in the menu/ROM and FLAGS reads all zeros). See build_mld_rom / run_cyd.

    ``esxdos_root`` (a directory) runs the ESXDOS path: it enables divMMC + the
    esxDOS traps handler with that directory as the SD root, then smartloads the
    .tap bootstrap (whose BASIC does RANDOMIZE USR into the RST $08 loader, which
    F_READs the .DAT sitting in ``esxdos_root``). ``--enable-esxdos-handler``
    requires divmmc paging, so both flags are emitted.

    ``keys`` is a sequence of ``(delay_seconds, ascii_code)``: once the program is
    running, wait each delay and press that key (e.g. ``(4, 13)`` to pick a menu
    option with ENTER), before FLAGS starts being polled. "Running" means the
    interpreter is executing and the program has written some FLAG, so a program
    that presses keys must SET a flag before its menu. Without that wait the delay
    counted from the load, and on a slow run the key arrived before the menu.
    The key can also be ``("joy", mask)``: the emulated joystick held for a moment
    (mask FUDLR: 16 fire, 8 up, 4 down, 2 left, 1 right).
    Or ``("ports", "18 hex digits")``: keys held together, as ZRCP's
    set-ui-io-ports takes them (8 keyboard rows, 0 = pressed, then the joystick).

    ``joystick`` is ZEsarUX's ``--joystickemulated`` type ("Kempston",
    "Sinclair 1", "Sinclair 2", "Cursor", ...); its default is "Cursor&Shift".
    """
    zes = find_zesarux()
    if not zes:
        raise RuntimeError("ZEsarUX not found under tools/")
    args = [zes, "--noconfigfile", "--machine", machine, "--vo", "null", "--ao", "null",
            "--enable-remoteprotocol", "--remoteprotocol-port", str(port)]
    if dandanator_rom is not None:
        args += ["--enable-dandanator", "--dandanator-rom",
                 os.path.abspath(dandanator_rom), "--dandanator-press-button"]
    if esxdos_root is not None:
        args += ["--enable-divmmc", "--enable-esxdos-handler",
                 "--esxdos-root-dir", os.path.abspath(esxdos_root)]
    if joystick is not None:
        args += ["--joystickemulated", joystick]
    proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        s = None
        for _ in range(40):
            try:
                s = socket.create_connection(("127.0.0.1", port), timeout=1.0)
                break
            except OSError:
                time.sleep(0.25)
        if s is None:
            raise RuntimeError("ZRCP port never opened")
        _recv_until_prompt(s, 5.0)
        time.sleep(2.5)  # let the ROM / Dandanator autoboot reach the interpreter
        if dandanator_rom is None:
            _cmd(s, f"smartload {os.path.abspath(tap_path)}", timeout=12.0)
        if keys:
            # Wait for the program to start before timing the first key press.
            deadline = time.time() + max_wait
            while time.time() < deadline:
                pc = _pc(s)
                if pc is not None and pc >= 0x8000 and any(_read_mem(s, flags_addr, n_bytes)):
                    break
                time.sleep(0.25)
        for delay, key in keys:
            time.sleep(delay)
            if isinstance(key, tuple) and key[0] in ("joy", "ports"):
                ports = (f"ffffffffffffffff{key[1]:02x}" if key[0] == "joy" else key[1])
                _cmd(s, f"set-ui-io-ports {ports}")
                time.sleep(0.4)
                _cmd(s, "set-ui-io-ports ffffffffffffffff00")
            else:
                _cmd(s, f"send-keys-ascii 300 {key}")

        # Poll until the interpreter is running (PC in $8000+) and FLAGS is stable.
        prev = None
        deadline = time.time() + max_wait
        result = b"\x00" * n_bytes
        while time.time() < deadline:
            time.sleep(0.7)
            pc = _pc(s)
            cur = _read_mem(s, flags_addr, n_bytes)
            if pc is not None and pc >= 0x8000 and cur == prev and any(cur):
                result = cur
                break
            prev = cur
        else:
            result = prev or result
        # Sample any extra memory (screen, VTR_STAT) at the same stable point,
        # before quitting while the emulator is still live.
        extra = [_read_mem(s, addr, ln) for (addr, ln) in extra_reads]
        try:
            _cmd(s, "quit", 2.0)
            s.close()
        except OSError:
            pass
        return (result, extra) if extra_reads else result
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except Exception:
            proc.kill()


def build_mld_rom(source, model, workdir, extra_args=()):
    """Compile ``source`` to a ``.MLD`` (``model`` = "mld" or "mld128") and pack it
    into a 512 KB Dandanator ROM with ``mld2rom.py`` (Python-pure; the firmware is
    vendored under external/dandanator-mini/, no base ROM needed). Returns
    ``(rom_path, flags_addr)``."""
    sj = find_sjasmplus()
    if not sj:
        raise RuntimeError("sjasmplus not found under tools/")
    (Path(workdir) / "test.cyd").write_text(source, encoding="utf-8")
    proc = subprocess.run(
        [sys.executable, str(CYDC), "-v", "--keep-temp", *extra_args, model, "test.cyd", sj, "."],
        cwd=workdir, capture_output=True, text=True, timeout=180,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"compilation failed:\n{proc.stdout[-1500:]}\n{proc.stderr[-1500:]}"
        )
    if not (Path(workdir) / "test.MLD").is_file():
        raise RuntimeError("no MLD produced")
    lst = Path(workdir) / "cyd_tmp" / "cyd.lst"
    flags_addr = _parse_flags_addr(lst) if lst.is_file() else None
    if flags_addr is None:
        raise RuntimeError("could not determine FLAGS address from listing")
    rom = Path(workdir) / "test.rom"
    p2 = subprocess.run(
        [sys.executable, str(MLD2ROM), "-o", "test.rom", "-a", "test.MLD"],
        cwd=workdir, capture_output=True, text=True, timeout=120,
    )
    if p2.returncode != 0:
        raise RuntimeError(
            f"mld2rom failed:\n{p2.stdout[-1500:]}\n{p2.stderr[-1500:]}"
        )
    size = rom.stat().st_size if rom.is_file() else -1
    if size != 524288:
        raise RuntimeError(f"bad Dandanator ROM size: {size} (expected 524288)")
    return str(rom), flags_addr


def run_cyd(source, model="48k", n_bytes=16, max_wait=None, keys=(), joystick=None,
            port=ZRCP_PORT, extra_args=()):
    """Compile ``source`` for ``model``, run it headless in ZEsarUX, return the
    first ``n_bytes`` of FLAGS.

    Handles all five targets: tape (48k/128k), disk (plus3) and Dandanator
    (mld/mld128, packed to a ROM via ``mld2rom.py``). The ZEsarUX machine and boot
    method are picked from ``MACHINE_BY_MODEL``."""
    machine = MACHINE_BY_MODEL.get(model, "48k")
    with tempfile.TemporaryDirectory(prefix="cyd_emu_") as wd:
        if model in ("mld", "mld128"):
            rom, flags_addr = build_mld_rom(source, model, wd, extra_args)
            return run_in_zesarux(None, flags_addr, n_bytes=n_bytes,
                                  max_wait=max_wait or 35.0, machine=machine,
                                  dandanator_rom=rom, keys=keys, joystick=joystick,
                                  port=port)
        tap, flags_addr = compile_cyd(source, model, wd, extra_args=extra_args)
        esxdos_root = wd if model == "esxdos" else None
        return run_in_zesarux(tap, flags_addr, n_bytes=n_bytes,
                              max_wait=max_wait or 25.0, machine=machine,
                              esxdos_root=esxdos_root, keys=keys, joystick=joystick,
                              port=port)


def run_cyd_ex(source, model="esxdos", n_bytes=16, max_wait=None,
               images=None, tracks=None, reads=(), extra_args=(), files=None,
               keys=()):
    """Extended ``run_cyd`` for the disk-media tests: supply ``-img``/``-trk``
    asset dirs and sample extra memory after the run stabilises.

    ``reads`` is a sequence of either ``(addr, length)`` (absolute) or
    ``(label, offset, length)`` where ``label`` is resolved from the ``.lst``
    (e.g. ``("VTR_START", 10, 1)`` for VTR_STAT). Returns ``(flags, [bytes,...])``
    with one entry per read. Tape/esxdos boot path only (no MLD).

    ``files`` ({name: text}) are written into the work dir before compiling, so
    ``extra_args`` can refer to them (e.g. a ``-t`` tokens file). ``keys`` are
    pressed after loading (see ``run_in_zesarux``)."""
    machine = MACHINE_BY_MODEL.get(model, "48k")
    with tempfile.TemporaryDirectory(prefix="cyd_emu_") as wd:
        for name, content in (files or {}).items():
            (Path(wd) / name).write_text(content, encoding="utf-8")
        tap, flags_addr = compile_cyd(source, model, wd, images=images, tracks=tracks,
                                      extra_args=extra_args)
        lst = Path(wd) / "cyd_tmp" / "cyd.lst"
        abs_reads = []
        for r in reads:
            if len(r) == 2:
                abs_reads.append((r[0], r[1]))
            else:
                label, off, ln = r
                addr = _parse_label_addr(lst, label)
                if addr is None:
                    raise RuntimeError(f"label {label} not found in listing")
                abs_reads.append((addr + off, ln))
        esxdos_root = wd if model == "esxdos" else None
        return run_in_zesarux(tap, flags_addr, n_bytes=n_bytes,
                              max_wait=max_wait or 30.0, machine=machine,
                              esxdos_root=esxdos_root, extra_reads=tuple(abs_reads),
                              keys=keys)
