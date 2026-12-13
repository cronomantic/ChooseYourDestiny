# -- coding: utf-8 -*-
#
# Choose Your Destiny.
#
# Copyright (C) 2024 Sergio Chico <cronomantic@gmail.com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.

from __future__ import print_function
from operator import itemgetter, attrgetter

import sys, os, argparse, json, re, copy, math, gettext, traceback, shutil
import multiprocessing

# Run as a script by the embedded Python (dist/python), whose ._pth leaves the
# script's own folder out of sys.path, the modules next to it must still load.
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from cydc_txt_compress import CydcTextCompressor, NUM_TOKENS
from cydc_parser import CydcParser
from cydc_codegen import CydcCodegen
from cydc_font import CydcFont
from cydc_music import compress_track_data, create_wyz_player_bank, add_size_header
from cydc_preprocessor import CydcPreprocessor, PreprocessorError, find_cyd_home

from cyd import *
from cydc_utils import *
from cyd_i18n import setup_i18n

try:
    import asciibars

    abarAvailable = True
except ImportError:
    abarAvailable = False


def dir_path(string):
    """_summary_

    Args:
        string (_type_): _description_

    Raises:
        NotADirectoryError: _description_

    Returns:
        _type_: _description_
    """
    if os.path.isdir(string):
        return string
    else:
        raise NotADirectoryError(string)


def file_path(string):
    """_summary_

    Args:
        string (_type_): _description_

    Raises:
        FileNotFoundError: _description_

    Returns:
        _type_: _description_
    """
    if os.path.isfile(string):
        return string
    else:
        raise FileNotFoundError(string)


def pause_value(value):
    val = int(value)
    val *= 50
    if (val < 0) or (val >= (64 * 1024)):
        raise argparse.ArgumentTypeError("%s is an invalid value" % value)
    return val


def max_errors_value(value):
    val = int(value)
    if val <= 0:
        raise argparse.ArgumentTypeError("%s is an invalid value" % value)
    return val


# A message that starts with its place in the script: "file.cyd:12: ..." or
# "file.cyd:12:5: ..." (the path, relative to the project, can have spaces).
_LOCATED = re.compile(r"^(\S[^\n]*?\.cyd:\d+(?::\d+)?): ", re.IGNORECASE)


def _message_line(level, stage, message):
    """ "LEVEL [STAGE] file.cyd:12: message" for a message with its place,
    as compilers write them (and editors read them); "LEVEL [STAGE]: message"
    for one without."""
    message = str(message)
    if _LOCATED.match(message):
        return f"{level} [{stage}] {message}"
    return f"{level} [{stage}]: {message}"


def emit_error(stage, message):
    print(_message_line("ERROR", stage, message))


def emit_warning(stage, message):
    print(_message_line("WARNING", stage, message))


def emit_codegen_warnings(codegen, args):
    if not args.no_warn_gosub:
        for w in codegen.call_stack_warnings or ():
            emit_warning("CODEGEN", w)
    if not args.no_warn_shared_vars:
        for w in codegen.shared_var_warnings or ():
            emit_warning("CODEGEN", w)
    for w in codegen.typerate_warnings or ():
        emit_warning("CODEGEN", w)


def write_debug_map(codegen, path):
    """--debug-errors: the map from where a system error stopped ("at 0:42583")
    to the statement in the script."""
    _ = codegen._
    with open(path, "w", encoding="utf-8") as f:
        f.write(_(
            "# --debug-errors map. A system error shows 'at chunk:address': its\n"
            "# statement is the last line of that chunk with an address not greater.\n"
        ))
        for line in codegen.debug_map():
            f.write(line + "\n")
    print(_("Debug map written to {path}").format(path=path))


def plan_mld128_array_banks(array_lengths, ram_banks_full):
    """Assign each mld128 DIM array to a dedicated RAM bank at $C000+offset.

    On mld128 the array's inline bytecode lives in a read-only Dandanator flash
    slot, so arrays are relocated to writable 128K RAM banks (paged at $C000 by
    the array opcodes). To guarantee they never overlap the music (which the block
    allocator packs into the remaining RAM banks), we reserve dedicated banks here,
    peeled from the top of the pool (never bank 0, the special resident region),
    and bin-pack the arrays into them (first-fit-decreasing, each array wholly in
    one bank).

    Returns ``(array_bank_map, arr_banks)`` where ``array_bank_map[name] =
    (bank, $C000+offset)`` and ``arr_banks`` are the reserved banks (to remove
    from the pool the allocator sees).
    """
    BANK = 0x4000  # 16 KB paged window $C000-$FFFF
    items = sorted(array_lengths.items(), key=lambda kv: -(kv[1] + 1))
    candidates = [b for b in ram_banks_full if b != 0][::-1]  # highest id first
    bank_used = {}   # bank id -> bytes used so far
    order = []       # reserved banks, in fill order
    array_bank_map = {}
    for name, length in items:
        nbytes = length + 1  # [len-1] byte + data bytes
        if nbytes > BANK:
            sys.exit(_("ERROR: Array {name} too big for an MLD RAM bank.").format(name=name))
        placed = False
        for b in order:  # first-fit into an already-opened bank
            if bank_used[b] + nbytes <= BANK:
                array_bank_map[name] = (b, 0xC000 + bank_used[b])
                bank_used[b] += nbytes
                placed = True
                break
        if not placed:
            if not candidates:
                sys.exit(
                    _("ERROR: Not enough RAM banks for writable arrays (mld128).")
                )
            b = candidates.pop(0)
            order.append(b)
            array_bank_map[name] = (b, 0xC000)
            bank_used[b] = nbytes
    return array_bank_map, order


# The build's work folder (<output>/cyd_tmp) while it is being built: kept
# if the build fails, so cli() can say where it is.
_WORK = {"path": None}

# The intermediate files of a build go to this folder inside the output one.
WORK_FOLDER = "cyd_tmp"
# The compressed pictures, kept between builds, go to this one.
CACHE_FOLDER = "cyd_cache"


def collect_deliverables(work_path, output_path):
    """Move what a build delivers from its work folder to the output folder:
    the tape, the esxdos .DAT and its autoboot files, and the Dandanator .MLD.
    The rest is intermediate: cyd.asm, cyd.sym, the listing, the __ files, and
    the +3 DISK and .BIN, which are already inside the .DSK."""
    for name in os.listdir(work_path):
        if name.startswith("__"):
            continue
        ext = os.path.splitext(name)[1].lower()
        if ext in (".tap", ".dat", ".mld") or name.upper() in ("AUTOBOOT.BAS", "ESXDOS.CFG"):
            os.replace(os.path.join(work_path, name), os.path.join(output_path, name))


def find_file_any_case(folder, name):
    """folder/name, whatever the case of the name on the disk: Windows ignores
    it and Linux/macOS do not, and a game must build the same everywhere (the
    test example has TRACKS/000.pt3, the compiler asks for 000.PT3). The path
    as asked for if there is no such file."""
    path = os.path.join(folder, name)
    if os.path.isfile(path):
        return path
    try:
        entries = os.listdir(folder)
    except OSError:
        return path
    for entry in entries:
        if entry.lower() == name.lower() and os.path.isfile(os.path.join(folder, entry)):
            return os.path.join(folder, entry)
    return path


def interpreter_too_big_message(model, size, limit, trimmed, parts):
    """The error for an interpreter that does not fit in its target, with what
    takes the room: the optional parts (sound effects, music player, text
    abbreviations, character set) and the rest, so the message tells a bank of
    effects that is too big from an interpreter that has grown too much."""
    _ = gettext.gettext
    lines = [_(
        "ERROR: The interpreter takes {size} bytes and on {model} it must fit "
        "in {limit} ({kb} KB):"
    ).format(size=size, model=model, limit=limit, kb=limit // 1024)]
    if parts is None:
        return "\n".join(lines)
    labels = (
        ("sfx", _("Sound effects (-sfx)")),
        ("music", _("Music player")),
        ("tokens", _("Text abbreviations")),
        ("charset", _("Character set")),
    )
    rest = size - sum(parts.values())
    shown = [(label, parts[key]) for key, label in labels if parts[key]]
    shown.append((_("Rest of the interpreter"), rest))
    width = max(len(label) for label, _n in shown)
    for label, n in shown:
        lines.append("  " + _("{label}: {n} bytes").format(
            label=label.ljust(width), n=str(n).rjust(5)))
    if rest > limit:
        lines.append("  " + _(
            "The rest of the interpreter alone does not fit on {model}."
        ).format(model=model))
    if not trimmed:
        lines.append("  " + _(
            "With -trim, the code of the commands the game does not use is left out."
        ))
    return "\n".join(lines)


def main():
    """Main function"""

    if sys.version_info[0] < 3:  # Python 2
        sys.exit(_("ERROR: Invalid python version"))

    version = "1.8.0"
    program = "Choose Your Destiny Compiler " + version
    exec = "cydc"

    gettext.bindtextdomain(
        exec, os.path.join(os.path.abspath(os.path.dirname(__file__)), "locale")
    )
    gettext.textdomain(exec)
    _ = gettext.gettext

    timer = Timer()
    tmp_timer = Timer()

    arg_parser = argparse.ArgumentParser(sys.argv[0], description=program)

    arg_parser.add_argument(
        "-l",
        "--min-length",
        metavar=_("MIN_LENGTH"),
        type=int,
        help=_("minimum abbreviation length (default: %(default)d)"),
        default=3,
    )
    arg_parser.add_argument(
        "-L",
        "--max-length",
        metavar=_("MAX_LENGTH"),
        type=int,
        help=_("maximum abbreviation length (default: %(default)d)"),
        default=30,
    )
    arg_parser.add_argument(
        "-s",
        "--superset-limit",
        metavar=_("SUPERSET_LIMIT"),
        type=int,
        help=_("limit for the superset search heuristic (default: %(default)d)"),
        default=100,
    )
    # token_group = arg_parser.add_mutually_exclusive_group()
    arg_parser.add_argument(
        "-T",
        "--export-tokens-file",
        metavar=_("EXPORT-TOKENS_FILE"),
        help=_("file to export the found tokens"),
    )
    arg_parser.add_argument(
        "-t",
        "--import-tokens-file",
        metavar=_("IMPORT-TOKENS-FILE"),
        help=_("file with the tokens to use"),
    )
    ###
    arg_parser.add_argument(
        "-C",
        "--export-charset",
        metavar=_("EXPORT-CHARSET"),
        help=_("file to export the current character set"),
    )
    arg_parser.add_argument(
        "-c",
        "--import-charset",
        metavar=_("IMPORT-CHARSET"),
        help=_("file with the character set to use"),
    )
    ###
    arg_parser.add_argument(
        "-S",
        "--slice-texts",
        action="store_true",
        default=False,
        help=_("The text string will be sliced between two banks"),
    )
    arg_parser.add_argument(
        "-n",
        "--name",
        metavar=_("NAME"),
        help=_("Name of the output file"),
    )
    # Options that only apply to a specific target are grouped so that --help shows
    # them under one titled section, each tagged with the target it belongs to. The
    # runtime check (target_only_options in main) rejects using them with any other
    # target.
    target_opts = arg_parser.add_argument_group(
        _("Target-specific options"),
        _(
            "Each option below is only valid with the target shown in [brackets]; "
            "using it with any other target is an error."
        ),
    )
    target_opts.add_argument(
        "-720",
        "--disk-720",
        action="store_true",
        default=False,
        help=_("[plus3] Use 720 Kb disk images"),
    )
    target_opts.add_argument(
        "-autoboot",
        "--autoboot",
        action="store_true",
        default=False,
        help=_(
            "[esxdos] Also emit AUTOBOOT.BAS + ESXDOS.CFG so the game "
            "cold-boots from the SD card."
        ),
    )
    target_opts.add_argument(
        "--zxv-mode",
        type=int,
        choices=[0, 1],
        default=None,
        help=_("[zxv, web] Screen mode: 0 = 256x192, 32x24 characters (default); 1 = 512x384, 64x48 characters"),
    )
    target_opts.add_argument(
        "-smp",
        "--samples-path",
        type=str,
        dest="samples_path",
        default=None,
        metavar="SAMPLES_PATH",
        help=_("[zxv, web] Folder with the samples for SAMPLE: NNN.wav"),
    )
    target_opts.add_argument(
        "-afb",
        "--ayfx-bank",
        type=str,
        dest="ayfx_bank",
        default=None,
        metavar="AFB_FILE",
        help=_("[zxv, web] AYFX bank (.afb) for AYFX"),
    )
    arg_parser.add_argument(
        "-il",
        "--image-lines",
        metavar=_("NUM_IMAGE_LINES"),
        type=int,
        help=_("Number of lines of the image to use (default: %(default)d)"),
        default=192,
    )
    #####################################
    arg_parser.add_argument(
        "-wyz",
        "--use-wyz-tracker",
        action="store_true",
        default=False,
        help=_("Use WYZ tracker instead of Vortex tracker"),
    )
    arg_parser.add_argument(
        "-img",
        "--images-path",
        type=dir_path,
        help=_("path to the directory with the Spectrum screens"),
    )
    arg_parser.add_argument(
        "-trk",
        "--tracks-path",
        type=dir_path,
        help=_("path to the directory with the music tracks"),
    )
    arg_parser.add_argument(
        "-sfx",
        "--sfx-asm-file",
        type=file_path,
        help=_("path to the asm file generated by beepfx"),
    )
    arg_parser.add_argument(
        "-scr",
        "--load-scr-file",
        type=file_path,
        help=_("path to the SCR file used as Loading screen"),
    )
    arg_parser.add_argument(
        "--project-root",
        type=dir_path,
        metavar=_("FOLDER"),
        help=_(
            "the project's root folder (default: the script's folder): an INCLUDE "
            "not found next to its file is looked for here"
        ),
    )
    arg_parser.add_argument(
        "-I",
        "--include-path",
        type=dir_path,
        action="append",
        default=[],
        metavar=_("FOLDER"),
        help=_("another folder for INCLUDE, after the project root (can be repeated)"),
    )
    arg_parser.add_argument(
        "--lib-path",
        type=dir_path,
        action="append",
        default=[],
        metavar=_("FOLDER"),
        help=_("a folder for INCLUDE LIB, before the bundled lib/ (can be repeated)"),
    )
    arg_parser.add_argument(
        "--import-path",
        type=dir_path,
        action="append",
        default=[],
        metavar=_("FOLDER"),
        help=_("another folder for IMPORT, after the script's folder (can be repeated)"),
    )
    ###
    arg_parser.add_argument(
        "-v",
        "--verbose",
        action="count",
        default=0,
        help=_("show additional information (-v for level 1, -vv for level 2, etc.)"),
    )
    arg_parser.add_argument(
        "-trim",
        "--trim-interpreter",
        action="store_true",
        help=_("exclude code of unused commands"),
    )
    arg_parser.add_argument(
        "-dce",
        "--dead-code-elimination",
        action="store_true",
        help=_(
            "remove bytecode that can never be reached (e.g. unused library "
            "routines), following jumps and sequential fall-through"
        ),
    )
    arg_parser.add_argument(
        "-code",
        "--show-bytecode",
        action="store_true",
        help=_("show the generated bytecode"),
    )
    arg_parser.add_argument(
        "--no-strict-colons",
        action="store_true",
        default=False,
        help=_("allow statements without colon separator (backwards compatibility mode)"),
    )
    arg_parser.add_argument(
        "--max-errors",
        metavar=_("MAX_ERRORS"),
        type=max_errors_value,
        default=20,
        help=_("maximum number of parser errors to report before stopping (default: %(default)d)"),
    )
    arg_parser.add_argument(
        "--token-format",
        choices=["auto", "flat", "nested"],
        default="auto",
        help=_(
            "abbreviation format: nested ones can contain other abbreviations (the "
            "interpreter is then built with their decoder); auto uses whichever "
            "takes less memory (default: %(default)s)"
        ),
    )
    arg_parser.add_argument(
        "--check",
        action="store_true",
        help=_(
            "only check the script for errors, without assembling it "
            "(SJASMPLUS_PATH and OUTPUT_PATH are not needed)"
        ),
    )
    arg_parser.add_argument(
        "--no-warn-unused",
        action="store_true",
        help=_("don't warn about labels, variables and data arrays that are never used"),
    )
    arg_parser.add_argument(
        "--no-warn-gosub",
        action="store_true",
        help=_("don't warn about RETURNs reached without a GOSUB and subroutines left without RETURN"),
    )
    arg_parser.add_argument(
        "--no-warn-shared-vars",
        action="store_true",
        help=_(
            "don't warn when a variable declared in one file (such as a library's) "
            "is used from another file under another name or by its number"
        ),
    )
    arg_parser.add_argument(
        "--keep-temp",
        action="store_true",
        default=False,
        help=_(
            "keep the intermediate files (cyd.asm, cyd.sym, the listing...) in the "
            "cyd_tmp folder of the output folder; without it they are removed "
            "when the build ends well"
        ),
    )
    arg_parser.add_argument(
        "--debug-errors",
        action="store_true",
        help=_(
            "make system errors show where they happened, and write a .map file "
            "that turns that into a file and a line (for debugging, adds some bytes)"
        ),
    )
    arg_parser.add_argument(
        "--debug-stack",
        action="store_true",
        help=_(
            "make GOSUB and RETURN check the call stack at runtime and stop with a "
            "system error when it overflows or is empty (for debugging, adds a few bytes)"
        ),
    )
    arg_parser.add_argument(
        "-pause",
        "--pause-after-load",
        type=pause_value,
        help=_(
            "Number of seconds of pause after finishing the loading process, can be aborted with any keypress."
        ),
    )
    arg_parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=program,
        help=_("show program's version number and exit"),
    )
    #####################################################
    arg_parser.add_argument(
        "model",
        default="plus3",
        choices=["48k", "128k", "plus3", "mld", "mld128", "esxdos", "zxv", "web"],
        help=_("Model of spectrum to target (mld/mld128 are EXPERIMENTAL; zxv is the ZX-V machine; web, a web page)"),
        type=str.lower,
    )
    arg_parser.add_argument(
        "input",
        metavar=_("input.cyd"),
        type=file_path,
        help=_("input filename, the script for the adventure"),
    )
    arg_parser.add_argument(
        "sjasmplus_path",
        nargs="?",
        default=None,
        metavar=_("SJASMPLUS_PATH"),
        type=file_path,
        help=_("path to sjasmplus executable"),
    )
    # arg_parser.add_argument(
    #     "mkp3fs_path",
    #     default="mkp3fs",
    #     type=file_path,
    #     metavar=_("MKP3FS_PATH"),
    #     help=_("path to mkp3fs executable"),
    # )
    arg_parser.add_argument(
        "output_path",
        nargs="?",
        default=None,
        type=dir_path,
        metavar=_("OUTPUT_PATH"),
        help=_("Output path to files"),
    )

    try:
        args = arg_parser.parse_args()
    except FileNotFoundError as f1:
        sys.exit(_("ERROR: File not found:") + f"{f1}")
    except NotADirectoryError as f2:
        sys.exit(_("ERROR: Not a valid path:") + f"{f2}")
    if not args.check and (args.sjasmplus_path is None or args.output_path is None):
        arg_parser.error(
            _("SJASMPLUS_PATH and OUTPUT_PATH are required (only --check can do without them).")
        )

    verbose = 3 if args.verbose > 3 else args.verbose
    model = args.model
    output_name = args.name

    if model in ("mld", "mld128"):
        print(
            _(
                "WARNING: the MLD/Dandanator target is EXPERIMENTAL. It boots and "
                "runs in emulator but is not yet verified on real hardware."
            )
        )

    # Compiler options restricted to specific targets, kept declarative in one place
    # so a new target-specific option (or a new target) is a one-line addition instead
    # of another scattered `if model != ...` check.
    target_only_options = {
        # arg attribute: (flag name for the message, allowed models)
        "disk_720": ("-720", ("plus3",)),
        "autoboot": ("-autoboot", ("esxdos",)),
        "zxv_mode": ("--zxv-mode", ("zxv", "web")),
        "samples_path": ("-smp", ("zxv", "web")),
        "ayfx_bank": ("-afb", ("zxv", "web")),
    }
    for attr, (flag, allowed) in target_only_options.items():
        if getattr(args, attr) and model not in allowed:
            sys.exit(
                _("ERROR: {flag} is only valid for the {models} target.").format(
                    flag=flag, models="/".join(allowed)
                )
            )

    if not os.path.isfile(args.input):
        sys.exit(_("ERROR: Path to input file does not exist."))

    # Preprocess the input file to handle #include directives
    if verbose > 0:
        print(_("Preprocessing includes..."))
    tmp_timer.reset()
    
    # The project root (INCLUDE looks here after the file's own folder) and
    # the library folders INCLUDE LIB looks in: the user's, then CYD_HOME/lib.
    project_root = os.path.abspath(args.project_root or os.path.dirname(os.path.abspath(args.input)))
    cyd_home = find_cyd_home()
    lib_paths = [os.path.abspath(d) for d in args.lib_path]
    if cyd_home and os.path.isdir(os.path.join(cyd_home, "lib")):
        lib_paths.append(os.path.join(cyd_home, "lib"))

    try:
        preprocessor = CydcPreprocessor(
            max_depth=20, 
            base_path=os.path.dirname(os.path.abspath(args.input)),
            max_errors=args.max_errors,
            project_root=project_root,
            include_paths=args.include_path,
            lib_paths=lib_paths,
        )
        # Absolute: a relative path would be joined onto base_path a second time.
        text, line_map = preprocessor.preprocess(os.path.abspath(args.input))
        
        if verbose >= 1:
            included_count = len(preprocessor.included_files) - 1  # -1 for main file
            if included_count > 0:
                print(_("Preprocessed {included_count} include file(s) in {tmp_timer}").format(included_count=included_count, tmp_timer=tmp_timer))
            else:
                print(_("Preprocessing completed in {tmp_timer}").format(tmp_timer=tmp_timer))
    except PreprocessorError as e:
        if len(preprocessor.errors) > 0:
            for prep_error in preprocessor.errors:
                emit_error("PREPROCESSOR", str(prep_error))
            if preprocessor.max_errors_reached:
                emit_error("COMPILER", _("Maximum error limit reached ({args.max_errors}).").format(args=args))
        else:
            emit_error("PREPROCESSOR", str(e))
        sys.exit(1)

    if output_name is None:
        output_name = os.path.splitext(os.path.basename(args.input))
        output_name = output_name[0]

    if verbose >= 1:
        print(_("Parameters parsed in {tmp_timer}").format(tmp_timer=tmp_timer))

    ######################################################################

    tokens = None
    if args.import_tokens_file is not None:
        tmp_timer.reset()
        input_token_file = args.import_tokens_file
        if not os.path.isfile(input_token_file):
            sys.exit(_("Path to token file does not exist."))
        with open(input_token_file, "r", encoding="utf-8") as fti:
            try:
                jsonToken = json.load(fti)
            except json.JSONDecodeError:
                sys.exit(_("ERROR: The token import file has not a valid format."))
            if not isinstance(jsonToken, list):
                sys.exit(_("ERROR: The token import file has not a valid format."))
            if len(jsonToken) > NUM_TOKENS:
                sys.exit(
                    _(
                        "ERROR: Number of tokens must be equal o less to %(NUM_TOKENS)d."
                    )
                    % {"NUM_TOKENS": NUM_TOKENS}
                )
            for t in jsonToken:
                if not isinstance(t, str):
                    sys.exit(_("ERROR: The token import file has not a valid format."))
            tokens = jsonToken
        if verbose >= 1:
            print(_("Tokens imported in {tmp_timer}").format(tmp_timer=tmp_timer))

    ######################################################################
    # Importing Font
    font = CydcFont()
    if args.import_charset is not None:
        tmp_timer.reset()
        input_charset_file = args.import_charset
        jsonCharset = None
        if not os.path.isfile(input_charset_file):
            sys.exit(_("Path to charset file does not exist."))
        with open(input_charset_file, "r", encoding="utf-8") as fci:
            try:
                jsonCharset = json.load(fci)
            except json.JSONDecodeError:
                sys.exit(_("ERROR: The charset import file has not a valid format."))
            if not isinstance(jsonCharset, list):
                sys.exit(_("ERROR: The charset import file has not a valid format."))
            if len(jsonCharset) > 256:
                sys.exit(_("ERROR: Too many characters!"))
            for c in jsonCharset:
                if not isinstance(c, dict):
                    sys.exit(
                        _("ERROR: The charset import file has not a valid format.")
                    )
                if set(c.keys()) != set(["Character", "Width", "Id"]):
                    sys.exit(
                        _("ERROR: The charset import file has not a valid format.")
                    )
                pxl = c["Character"]
                if len(pxl) != 8:
                    sys.exit(
                        _("ERROR: The charset import file has not a valid format.")
                    )
                for l in pxl:
                    if not isinstance(l, int):
                        sys.exit(
                            _("ERROR: The charset import file has not a valid format.")
                        )
                    if l < 0 or l > 255:
                        sys.exit(
                            _("ERROR: The charset import file has not a valid format.")
                        )
                w = c["Width"]
                if not isinstance(w, int):
                    sys.exit(
                        _("ERROR: The charset import file has not a valid format.")
                    )
                if w < 1 or w > 8:
                    sys.exit(
                        _("ERROR: The charset import file has not a valid format.")
                    )
                i = c["Id"]
                if not isinstance(w, int):
                    sys.exit(
                        _("ERROR: The charset import file has not a valid format.")
                    )
                if w < 0 or w > 255:
                    sys.exit(
                        _("ERROR: The charset import file has not a valid format.")
                    )
        font.loadCharset(jsonCharset)
        if verbose >= 1:
            print(_("Character set loaded in {tmp_timer}").format(tmp_timer=tmp_timer))

    ######################################################################

    if verbose > 0:
        print(_("Parsing code..."))

    tmp_timer.reset()
    parser = CydcParser(
        gettext,
        strict_colon_mode=not args.no_strict_colons,
        max_errors=args.max_errors,
    )
    parser.set_line_map(line_map)  # Set line map for better error reporting
    parser.project_root = project_root  # messages name files relative to it
    parser.build()
    code = parser.parse(input=text, verbose=(verbose >= 3))
    if verbose >= 2:
        print(_("Symbols:"))
        parser.print_symbols()
    if len(parser.errors) > 0:
        for e in parser.errors:
            emit_error("PARSER", e)
        if parser.max_errors_reached:
            emit_error("COMPILER", _("Maximum error limit reached ({args.max_errors}).").format(args=args))
        sys.exit(1)
    CydcCodegen(gettext).check_text_words(code)
    print(_("Code parsing completed ({tmp_timer})").format(tmp_timer=tmp_timer))

    # The commands of the zxv target alone (ZX-V): an error on the others, here
    # already (and with --check), not when the bytecode is laid out.
    if args.model not in ("zxv", "web"):
        wrong = [t for t in code if isinstance(t, tuple) and t and t[0] in CydcCodegen.ZXV_OPCODES]
        for t in wrong:
            loc = getattr(t, "loc", None)
            msg = _("{command} only exists on the zxv and web targets.").format(
                command=CydcCodegen.ZXV_OPCODES[t[0]][1])
            emit_error("PARSER", f"{loc}: {msg}" if loc else msg)
        if wrong:
            sys.exit(1)

    if not args.no_warn_unused:
        # Symbols of the library folders don't warn, even inside the project.
        for w in parser.unused_symbol_warnings(project_root, exclude_dirs=lib_paths):
            emit_warning("PARSER", w)

    if args.check:
        # Everything the code generator can reject, without the assembler. Texts
        # go in uncompressed (the token search is the slow part and doesn't
        # change what compiles) and sliced, so a long one can't overflow a bank
        # only because it isn't compressed. Memory layout isn't checked: it
        # needs the assembled interpreter.
        checked = [
            CydcCodegen._keep_loc(("TEXT", [ord(c) ^ 255 for c in s[1]] + [0x0A ^ 255]), s)
            if s[0] == "TEXT"
            else s
            for s in code
        ]
        codegen = CydcCodegen(gettext)
        codegen.target = args.model
        codegen.import_base_dir = os.path.dirname(os.path.abspath(args.input))
        codegen.import_paths = [os.path.abspath(d) for d in args.import_path]
        codegen.set_bank_offset_list([0xC000])
        codegen.set_bank_size_list([16 * 1024])
        codegen.generate_code(code=checked, slice_text=True)
        emit_codegen_warnings(codegen, args)
        print(_("No errors found in {input}.").format(input=args.input))
        sys.exit(0)

    # The build works in <output>/cyd_tmp: only what it delivers ends up in the
    # output folder (collect_deliverables). The work folder is removed when the
    # build ends well, unless --keep-temp; if it fails, it stays.
    final_output = os.path.abspath(args.output_path)
    work_path = os.path.join(final_output, WORK_FOLDER)
    shutil.rmtree(work_path, ignore_errors=True)
    os.makedirs(work_path, exist_ok=True)
    _WORK["path"] = work_path
    args.output_path = work_path

    ######################################################################

    if verbose > 0:
        print(_("Compressing texts..."))
    tmp_timer.reset()

    # Recollecting strings for tokenization
    strings = []
    positions = []
    for pos, value in enumerate(code):
        opcode = value[0]
        if opcode == "TEXT":
            text = value[1]
            strings.append(text)
            positions.append(pos)

    if args.min_length > args.max_length:
        sys.exit(_("ERROR: min-length can't be greather than max-length."))

    txtComp = CydcTextCompressor(
        gettext, args.superset_limit, verbose=(verbose >= 1), token_format=args.token_format
    )
    try:
        (textBytes, tokenBytes, tokens) = txtComp.compress(
            strings, args.min_length, args.max_length, tokens
        )
    except ValueError:  # an imported nested table with bad references or too deep
        sys.exit(_("ERROR: The token import file has not a valid format."))
    nested_tokens = txtComp.nested

    # Exporting tokens
    if args.export_tokens_file is not None:
        output_token_file = args.export_tokens_file
        with open(output_token_file, "w", encoding="utf-8") as fto:
            fto.write(json.dumps(tokens))

    # Set text to compressed bytes format
    force_slice_texts = args.slice_texts
    for posT, posC in enumerate(positions):
        code[posC] = CydcCodegen._keep_loc(("TEXT", textBytes[posT]), code[posC])
        # If any of the texts are bigger than 16Kb (size of bank), we enforce text slicing
        if not force_slice_texts and ((len(textBytes[posT]) + 1) >= (16 * 1024)):
            force_slice_texts = True

    del txtComp

    print(_("Text compression completed ({tmp_timer})").format(tmp_timer=tmp_timer))

    ######################################################################

    # Exporting current font
    if args.export_charset is not None:
        output_charset_file = args.export_charset
        with open(output_charset_file, "w", encoding="utf-8") as fco:
            fco.write(font.getJson())

    ######################################################################
    if verbose > 0:
        print(_("Reading external files..."))

    if args.image_lines not in range(1, 193):
        sys.exit(_("ERROR: Invalid number of image lines {args.image_lines}.").format(args=args))

    sfx = None
    if args.sfx_asm_file is not None:
        with open(args.sfx_asm_file, "r", encoding="utf-8") as f:
            sfx = f.read()
            sfx = re.sub(r"org\s+\d{1,6}", "", sfx, flags=re.IGNORECASE)

    blocks = []
    if args.images_path is not None:
        images_json_path = find_file_any_case(args.images_path, "images.json")
        result, images_json, error_txt = get_image_config(images_json_path)
        if not result:
            sys.exit(_(error_txt))
        tmp_timer.reset()
        # The compressed pictures are kept in <output>/cyd_cache, named after
        # what they were compressed with (lines and symmetry): changing them
        # compresses the picture again. A .csc in the images folder without its
        # .scr is a picture already compressed, used as it is.
        cache_path = os.path.join(final_output, CACHE_FOLDER)
        os.makedirs(cache_path, exist_ok=True)
        for i in range(256):
            fpath = find_file_any_case(args.images_path, f"{i:03d}.scr")
            given_csc = find_file_any_case(args.images_path, f"{i:03d}.csc")
            if os.path.isfile(fpath):
                scr_num_lines = args.image_lines
                scr_force_mirror = False
                if images_json is not None:
                    for image_json in images_json:
                        if image_json["id"] == i:
                            scr_num_lines = image_json["num_lines"]
                            scr_force_mirror = image_json["force_mirror"]
                            if verbose >= 1:
                                print(_("{fpath} is set with {scr_num_lines} lines.").format(fpath=fpath, scr_num_lines=scr_num_lines))
                                if scr_force_mirror:
                                    print(_("{fpath} has forced simmetry.").format(fpath=fpath))
                # Before 1.7.1 the lines left out of a cropped picture were
                # compressed anyway: those pictures get a new name to be redone.
                dpath = os.path.join(
                    cache_path,
                    f"{i:03d}_{scr_num_lines}_{'m' if scr_force_mirror else 'n'}"
                    f"{'_2' if scr_num_lines < 192 else ''}.csc",
                )
                if file_must_be_generated(fpath, dpath):
                    b = compress_screen_file(
                        fpath,
                        num_lines=scr_num_lines,
                        force_mirror=scr_force_mirror,
                        verbose=(verbose >= 1),
                    )
                    with open(dpath, "wb") as f:
                        f.write(bytearray(b))
                else:
                    with open(dpath, "rb") as f:
                        b = list(f.read())
            elif os.path.isfile(given_csc):
                dpath = given_csc
                with open(dpath, "rb") as f:
                    b = list(f.read())
            else:
                continue
            if (model in ("plus3", "esxdos")) and (len(b) > (7 * 1024)):
                sys.exit(_("ERROR: Invalid SCR file, it is too big"))
            blocks.append(("SCR", i, len(b), b, dpath))
        print(_("Images processing completed ({tmp_timer})").format(tmp_timer=tmp_timer))

    has_tracks = False
    wyz_instruments = ""
    wyz_tracks = dict()
    wyz_tracks_sizes = dict()
    if model == "mld" and args.tracks_path is not None:
        if verbose > 0:
            print(_("Ignoring tracks for strict MLD 48K target."))
    elif args.tracks_path is not None and model != "48k":
        tmp_timer.reset()
        if args.use_wyz_tracker:
            # Using WYZ tracker
            if verbose > 0:
                print(_("Reading WyzTracker files..."))
            fpath1 = find_file_any_case(args.tracks_path, "instruments.asm")
            if os.path.isfile(fpath1):
                with open(fpath1, "r") as f:  # Load instruments data
                    wyz_instruments += f.read()
            for i in range(256):
                fpath = find_file_any_case(args.tracks_path, f"{i:03d}.mus")
                if os.path.isfile(fpath):
                    b = None
                    with open(fpath, "rb") as f:  # Load track data
                        b = list(f.read())
                    if b is not None:
                        b2, delta = compress_track_data(b)
                        wyz_tracks[i] = b2
                        wyz_tracks_sizes[i] = len(b)
                        if verbose >= 1:
                            print(
                                _(
                                    "Track {i:03d} compressed: {size} bytes to {compressed_size} bytes (delta={delta})."
                                ).format(i=i, size=len(b), compressed_size=len(b2), delta=delta)
                            )
                        # test
                        t = ("WYZ", i, 0, [], fpath)
                        blocks.append(t)
            if len(wyz_instruments) == 0 and len(wyz_tracks.keys()) > 0:
                sys.exit(_("ERROR: File {fpath1} not found.").format(fpath1=fpath1))
            has_tracks = len(wyz_instruments) > 0 and len(wyz_tracks.keys()) > 0
        else:
            # PT3 tracks
            if verbose > 0:
                print(_("Reading PT3 files..."))
            for i in range(256):
                fpath = find_file_any_case(args.tracks_path, f"{i:03d}.PT3")
                if model in ("zxv", "web") and not os.path.isfile(fpath):
                    # ZX-V also plays its own modules, with samples (.zxm).
                    fpath = find_file_any_case(args.tracks_path, f"{i:03d}.ZXM")
                if os.path.isfile(fpath):
                    with open(fpath, "rb") as f:
                        b = list(f.read())
                        if fpath.lower().endswith(".zxm") and bytes(b[:8]) != b"ZXVMUS02":
                            # The SDK's player only plays ZXVMUS02: an older .zxm
                            # (ZXVMUS01) or another file would not sound.
                            emit_warning("COMPILER", _(
                                "{fpath} is not a .zxm the player can play (it wants "
                                "ZXVMUS02; save it again with zxv-music): it won't sound."
                            ).format(fpath=fpath))
                        if (model in ("plus3", "esxdos")) and (len(b) > (8 * 1024)):
                            sys.exit(
                                _("ERROR: Invalid PT3 file {fpath}, it is too big").format(fpath=fpath)
                            )
                        t = ("TRK", i, len(b), b, fpath)
                        blocks.append(t)
                        if not has_tracks:
                            has_tracks = True
        print(_("Tracks processing completed ({tmp_timer})").format(tmp_timer=tmp_timer))

    loading_scr = None
    if args.load_scr_file is not None:
        if verbose > 0:
            print(_("Reading loading screen..."))
        if os.path.isfile(args.load_scr_file):
            with open(args.load_scr_file, "rb") as f:
                loading_scr = list(f.read())
            if len(loading_scr) != 32 * (192 + 24):
                sys.exit(_("ERROR: Invalid SCR file"))
        else:
            sys.exit(_("ERROR: Can't open load SCR file."))

    ######################################################################
    tmp_timer.reset()
    ######################################################################
    use_wyz_tracker = has_tracks and args.use_wyz_tracker

    wyz_player_bin = None
    if use_wyz_tracker:
        if verbose > 0:
            print(_("Assembling WyzTracker bank..."))
        res, wyz_player_bin = create_wyz_player_bank(
            track_path=args.output_path,  # its temporary files: the work folder
            sjasmplus_path=args.sjasmplus_path,
            tracks=wyz_tracks,
            instruments=wyz_instruments,
            verbose=(verbose >= 1),
            # zxv: the C player needs the addresses of its tables and variables
            sym=os.path.join(args.output_path, "wyz.sym") if model in ("zxv", "web") else None,
        )
        if not res:
            sys.exit(_("ERROR: Invalid WyzTracker code generation."))
        else:
            for k in wyz_tracks_sizes.keys():
                if wyz_tracks_sizes[k] > (16 * 1024 - len(wyz_player_bin)):
                    sys.exit(
                        _("ERROR: Track {k} doens't fit on available space in bank 1!").format(k=k)
                    )

    ######################################################################

    codegen = CydcCodegen(gettext)
    codegen.target = args.model
    codegen.import_base_dir = os.path.dirname(os.path.abspath(args.input))
    codegen.import_paths = [os.path.abspath(d) for d in args.import_path]
    codegen.eliminate_dead_code = args.dead_code_elimination

    if model in ("zxv", "web"):
        build_zxv_target(
            args=args,
            codegen=codegen,
            code=code,
            tokens=tokens,
            font=font,
            blocks=blocks,
            sfx=sfx,
            loading_scr=loading_scr,
            use_wyz_tracker=args.use_wyz_tracker,
            wyz_player_bin=wyz_player_bin,
            wyz_tracks=wyz_tracks,
            force_slice_texts=force_slice_texts,
            final_output=final_output,
            work_path=work_path,
            output_name=output_name,
            verbose=verbose,
            timer=timer,
            tmp_timer=tmp_timer,
        )

    chunks = []
    l_tokens = []
    l_chars = []
    l_charw = []

    if args.trim_interpreter:
        unused_opcodes = codegen.get_unused_opcodes(code)
    else:
        unused_opcodes = set()

    # Strip resident native-call machinery that no routine references, so a
    # program doesn't pay its cost: the array broker (CYD_PEEK/POKE/ARR_MAP/
    # ARR_FLUSH -> UNUSED_ARR_BROKER) and the cross-block call trampoline +
    # dispatch table (CYD_CALL -> UNUSED_CYD_CALL). Detection is an undefined-
    # symbol probe (assemble each block against a service-less ABI); it must be
    # decided before the size pass so the interpreter is measured at its stripped
    # size and the dispatch table is reserved only when used. Populate
    # codegen.externs first (generate_code re-does this harmlessly later).
    codegen.code_extract_declarations(code)
    unused_opcodes = set(unused_opcodes)
    used_services = extern_probe_used(
        codegen,
        code,
        args.sjasmplus_path,
        args.output_path,
        os.path.dirname(os.path.abspath(args.input)),
    )
    if len(codegen.externs) > 0 and not (used_services & set(BROKER_SERVICES)):
        unused_opcodes |= {"UNUSED_ARR_BROKER"}
    cyd_call_used = CYD_CALL_SERVICE in used_services
    if not cyd_call_used:
        unused_opcodes |= {"UNUSED_CYD_CALL"}
    if CYD_SYSCALL_SERVICE not in used_services:
        unused_opcodes |= {"UNUSED_SYSCALL"}
    if nested_tokens:
        unused_opcodes |= {"NESTED_TOKENS"}  # EXPAND_TOKEN instead of the flat decoder
    if args.debug_stack:
        unused_opcodes |= {"STACK_CHECK"}
    if args.debug_errors:
        unused_opcodes |= {"DEBUG_ERRORS"}
    # route_names / route_index / dispatch_size are computed after the first
    # generate_code below, once native-block DCE has settled which blocks (and
    # therefore which callables) survive (they get a dispatch slot each).

    if font is None:
        font = CydcFont()
    l_chars = font.font_chars
    l_charw = font.font_sizes
    l_tokens = tokenBytes

    ######################################################################

    asm_size = 0
    try:
        if model == "plus3":
            if verbose > 0:
                print(_("Assembling interpreter for size..."))
            asm_size = get_asm_plus3_size(
                sjasmplus_path=args.sjasmplus_path,
                output_path=args.output_path,
                verbose=(verbose >= 1),
                sfx_asm=sfx,
                tokens=l_tokens,
                chars=l_chars,
                charw=l_charw,
                has_tracks=has_tracks,
                unused_opcodes=unused_opcodes,
                pause_start_value=args.pause_after_load,
                use_wyz_tracker=use_wyz_tracker,
            )
        elif model == "128k":
            if verbose > 0:
                print(_("Assembling interpreter for size..."))
            asm_size = get_asm_128_size(
                sjasmplus_path=args.sjasmplus_path,
                output_path=args.output_path,
                verbose=(verbose >= 1),
                sfx_asm=sfx,
                tokens=l_tokens,
                chars=l_chars,
                charw=l_charw,
                has_tracks=has_tracks,
                unused_opcodes=unused_opcodes,
                pause_start_value=args.pause_after_load,
                use_wyz_tracker=use_wyz_tracker,
            )
        elif model == "esxdos":
            if verbose > 0:
                print(_("Assembling interpreter for size..."))
            asm_size = get_asm_esxdos_size(
                sjasmplus_path=args.sjasmplus_path,
                output_path=args.output_path,
                verbose=(verbose >= 1),
                sfx_asm=sfx,
                tokens=l_tokens,
                chars=l_chars,
                charw=l_charw,
                has_tracks=has_tracks,
                unused_opcodes=unused_opcodes,
                pause_start_value=args.pause_after_load,
                use_wyz_tracker=use_wyz_tracker,
            )
        elif model == "mld" or model == "mld128":
            if verbose > 0:
                print(_("Assembling interpreter for size..."))
            asm_size = get_asm_mld_size(
                sjasmplus_path=args.sjasmplus_path,
                output_path=args.output_path,
                verbose=(verbose >= 1),
                sfx_asm=sfx,
                tokens=l_tokens,
                chars=l_chars,
                charw=l_charw,
                has_tracks=has_tracks,
                unused_opcodes=unused_opcodes,
                pause_start_value=args.pause_after_load,
                use_wyz_tracker=use_wyz_tracker,
                mld_is_128=(model == "mld128"),
            )
        else:
            if verbose > 0:
                print(_("Assembling interpreter for size..."))
            asm_size = get_asm_48_size(
                sjasmplus_path=args.sjasmplus_path,
                output_path=args.output_path,
                verbose=(verbose >= 1),
                sfx_asm=sfx,
                tokens=l_tokens,
                chars=l_chars,
                charw=l_charw,
                unused_opcodes=unused_opcodes,
                pause_start_value=args.pause_after_load,
            )

    except ValueError as e1:
        sys.exit(f"{_('ERROR: Error assembling interpreter.')}\n{e1}")
    except OSError as e2:
        sys.exit(f"{_('ERROR: Error assembling interpreter.')}\n{e2}")

    if verbose:
        print(f"Interpreter size: {asm_size}")

    # On 48k the interpreter has $8000-$FFFF; elsewhere $8000-$BFFF, as the
    # banks are paged in at $C000.
    size_limit = 32 * 1024 if model == "48k" else 16 * 1024
    if asm_size > size_limit:
        sys.exit(interpreter_too_big_message(
            model, asm_size, size_limit, args.trim_interpreter,
            interpreter_size_parts(os.path.join(args.output_path, "cyd.sym"))))

    ######################################################################

    if model == "plus3" and verbose > 0:
        print(_("Memory organization for disk version..."))
    elif (model == "mld" or model == "mld128") and verbose > 0:
        print(_("Memory organization for MLD version..."))
    elif verbose > 0:
        print(_("Memory organization for tape version..."))

    # We do this to get an rounded-up approximation of the number of blocks
    codegen.set_bank_offset_list([0xC000])
    codegen.set_bank_size_list([16 * 1024])
    chunks = codegen.generate_code(
        code=code, slice_text=force_slice_texts, show_debug=False
    )
    emit_codegen_warnings(codegen, args)

    # Native-block DCE: now that codegen.extern_calls lists the reachable CALLs,
    # drop IMPORT/ASM blocks that nothing calls (see extern_live_blocks). Only the
    # surviving callables get a dispatch-table slot / RT_ index.
    kept_blocks, route_names = extern_live_blocks(codegen)
    route_index = {n: i for i, n in enumerate(route_names)}
    dispatch_size = 3 * len(route_names) if cyd_call_used else 0

    # mld128 writable arrays: plan the dedicated RAM banks now (array_lengths is
    # populated by the first generate_code above). array_bank_map feeds the second
    # generate_code; arr_banks are removed from the pool the allocator sees.
    array_bank_map = None
    arr_banks = []
    mld128_arr_table_bytes = 0
    if model == "mld128" and codegen.array_lengths:
        ram_banks_full = [0, 3, 4, 6, 7] if use_wyz_tracker else [0, 1, 3, 4, 6, 7]
        array_bank_map, arr_banks = plan_mld128_array_banks(
            codegen.array_lengths, ram_banks_full
        )
        # The 8-byte ARR_INIT_TABLE entries live inside the saved interpreter image
        # but are absent from the size probe (it emits a 1-byte stub), so grow
        # bank0_offset by their real size or the block-0 RAM preload lands inside
        # them and corrupts the table.
        mld128_arr_table_bytes = 8 * len(codegen.array_lengths)

    # To calculate the offset
    if model == "plus3":
        num_blocks = len(chunks)
    else:
        num_blocks = len(blocks) + len(chunks)
    # The immutable DATA blob (if any) is one extra TYPE_DATA block in the index,
    # placed by best-fit like SCR/music (on every target, including plus3, where it
    # lives in a RAM bank rather than a streamed disk file).
    has_data = codegen.data_len > 0
    if has_data:
        num_blocks += 1
    # The resident image also carries the CYD_CALL dispatch table (dispatch_size
    # bytes) right after the block index, so reserve room for it too.
    bank0_offset = (
        (5 * num_blocks) + dispatch_size + asm_size + mld128_arr_table_bytes + 0x8000
    )
    bank0_size_available = (16 * 1024) + (0xC000 - bank0_offset)

    # generate block again
    if model == "mld" or model == "mld128":
        # MLD (both strict mld and mld128): TXT/SCR/bytecode chunks are read from
        # Dandanator slots (IS_MLD_DAN); LOAD_CHUNK maps the chunk's slot at
        # $0000-$3FFF and HL is a 0-based offset inside it. So the jump addresses
        # embedded in the bytecode must be SLOT-RELATIVE (0-based), not resident,
        # and every slot is a full 16 KB (no resident $8000 sharing like the tape
        # 128k target). mld128 differs from strict mld only in having several
        # slots (spectrum_banks) and RAM-banked music, not in how bytecode is
        # addressed. (The RAM preload done by do_asm_mld for mld128 serves the
        # music managers, per cyd.py get_asm_mld128.)
        codegen.set_bank_offset_list([0, 0])
        codegen.set_bank_size_list([16 * 1024, 16 * 1024])
    elif model == "plus3" and use_wyz_tracker:
        codegen.set_bank_offset_list([bank0_offset, 0xC000])
        codegen.set_bank_size_list(
            [bank0_size_available, 16 * 1024, 16 * 1024, 8 * 1024]
        )
    else:
        codegen.set_bank_offset_list([bank0_offset, 0xC000])
        codegen.set_bank_size_list([bank0_size_available, 16 * 1024])
    chunks = codegen.generate_code(
        code=code,
        slice_text=force_slice_texts,
        show_debug=args.show_bytecode,
        # DIM arrays live in read-only flash on MLD, so relocate them to writable
        # RAM. strict mld: a resident pool (operand -> [0xFE, pool_off]). mld128:
        # dedicated RAM banks via array_bank_map (operand -> [bank, $C000+off]), the
        # array opcodes paging the bank in per access. 48k/128k/+3 keep arrays in
        # place (already writable RAM).
        relocate_arrays_resident=(model == "mld"),
        array_bank_map=array_bank_map,
    )
    if args.debug_errors:
        write_debug_map(codegen, os.path.join(final_output, f"{output_name}.map"))

    if model == "mld128":
        # mld128 reads TXT/SCR/bytecode from Dandanator slots (IS_MLD_DAN), so
        # those chunks need only a slot, not a scarce 128K RAM bank. Only music
        # (TRK/WYZ) is preloaded to a RAM bank (played from $C000 by the ISR).
        # So keep the real RAM banks for music and append extra "slot-only" banks
        # (ids >= 8: not valid $7FFD banks, never preloaded) for everything else,
        # lifting the old ~96 KB / 6-bank cap up towards the 32-slot Dandanator.
        if use_wyz_tracker:
            ram_banks = [0, 3, 4, 6, 7]
        else:
            ram_banks = [0, 1, 3, 4, 6, 7]
        # Writable arrays reserve dedicated RAM banks (see plan_mld128_array_banks);
        # remove them so the allocator never places music/bytecode there.
        if arr_banks:
            ram_banks = [b for b in ram_banks if b not in arr_banks]
        # loader (slot 0) + interpreter (slot 1) take two of the 32 Dandanator
        # banks; leave the rest as data slots.
        slot_only = list(range(8, 8 + (30 - len(ram_banks))))
        spectrum_banks = ram_banks + slot_only
    elif model == "128k":
        if use_wyz_tracker:
            spectrum_banks = [0, 3, 4, 6, 7]
        else:
            spectrum_banks = [0, 1, 3, 4, 6, 7]
    elif model == "esxdos":
        # ESXDOS streams images from SD into PIC_BUFFER ($E000), which lives in the
        # HIGH half of the staging bank IMG_BANK=6; its LOW half ($C000-$DFFF, 8 KB)
        # stays allocatable (capped below). Bank 6 is placed LAST so text chunks
        # fill the full-size banks first and only spill into the 8 KB staging bank
        # for large adventures (a clean "Block too big" error if a chunk > 8 KB).
        # No banks are reserved for a disk OS (no +3DOS): 6 content banks.
        if use_wyz_tracker:
            spectrum_banks = [0, 3, 4, 7, 6]
        elif has_tracks:
            # Vortex (PT3) music streams into bank 6's low half ($C000), sharing the
            # bank with PIC_BUFFER ($E000). So bank 6 is fully reserved (out of
            # content allocation) whenever there is Vortex music.
            spectrum_banks = [0, 1, 3, 4, 7]
        else:
            spectrum_banks = [0, 1, 3, 4, 7, 6]
    elif model == "plus3":
        if use_wyz_tracker:
            spectrum_banks = [0, 3, 4, 6]
        else:
            spectrum_banks = [0, 1, 3, 4]
    elif model == "mld":
        # Strict MLD (48K) reads data from Dandanator slots via SET_DAN_BANK (no
        # RAM banking, works in 48K mode), so it can span several slots — unlike a
        # real 48K machine it is not capped at one bank. The numbers are just
        # distinct slot indices; do_asm_mld maps them to slots 2..N and unused ones
        # are trimmed. 16 data slots (~256 KB) leaves room in the 32-bank
        # Dandanator Mini for the loader/interpreter and other games.
        spectrum_banks = list(range(0, 16))
    else:
        spectrum_banks = [0]

    tmp_blocks = []
    tmp_index = []
    tmp_available_bank_size = []
    # Make sure that the TXT blocks are first!
    for i, chunk in enumerate(chunks):
        # tmp_blocks.insert(i, ("TXT", i, len(chunk), chunk, ""))
        if i == 0:
            offset = bank0_offset
            # MLD chunk 0 lives in its own full 16 KB slot (mapped at $0000-$3FFF),
            # not sharing the resident $8000 window, so it must be capped at 16 KB.
            # (offset stays bank0_offset: do_asm_mld remaps the index by
            # subtracting it, yielding the slot-relative 0.)
            size = (
                16 * 1024 if model in ("mld", "mld128") else bank0_size_available
            )
        elif i == 3 and model == "plus3" and use_wyz_tracker:
            offset = 0xC000
            size = 8 * 1024
        elif model == "esxdos" and spectrum_banks[i] == 6:
            # esxdos staging bank: only the 8 KB low half ($C000-$DFFF) is usable;
            # $E000+ is PIC_BUFFER for the streamed image.
            offset = 0xC000
            size = 8 * 1024
        else:
            offset = 0xC000
            size = 16 * 1024
        if size < len(chunk):
            sys.exit(_("ERROR: Block too big."))
        tmp_blocks.insert(i, chunk)
        tmp_index.insert(i, (0, i, i, offset))
        tmp_available_bank_size.insert(i, size - len(chunk))

    max_banks = len(spectrum_banks)
    num_banks = len(tmp_blocks)

    if num_banks > max_banks:
        sys.exit(_("ERROR: Not enough memory available"))

    # Blocks placed by best-fit: media (SCR/TRK/WYZ) only on non-plus3 (on plus3
    # they are streamed from disk, not banked), plus the immutable DATA blob on
    # EVERY target (it is read-only data, so on plus3 it goes in a RAM bank too).
    # esxdos (F2) streams images too, so SCR are excluded from residency (opened as
    # SD files by name); music (TRK/WYZ) stays resident in F2a.
    if model == "plus3":
        place_blocks = []
    elif model == "esxdos":
        # SCR images and TRK (Vortex/PT3) music stream from SD files; WYZ music
        # stays resident (its own bank 1).
        place_blocks = [b for b in blocks if b[0] not in ("SCR", "TRK")]
    else:
        place_blocks = list(blocks)
    if has_data:
        place_blocks.append(("DATA", 0, codegen.data_len, list(codegen.data_blob), ""))

    fits = False
    while not fits:
        index = copy.deepcopy(tmp_index)
        available_banks = copy.deepcopy(tmp_blocks)
        available_banks.extend([[] for x in range(num_banks - len(tmp_blocks))])
        available_bank_size = copy.deepcopy(tmp_available_bank_size)
        for j in range(len(tmp_available_bank_size), num_banks):
            # esxdos staging bank (id 6) only exposes its 8 KB low half to the
            # allocator; the rest of the banks are full 16 KB.
            if model == "esxdos" and spectrum_banks[j] == 6:
                available_bank_size.append(8 * 1024)
            else:
                available_bank_size.append(16 * 1024)
        fits = True
        if place_blocks:
            for i, block in enumerate(place_blocks):
                btype, bidx, bsize, bdata, bpath = block
                # Music (TRK/WYZ) is played from a RAM bank at $C000, so on mld128
                # it can only live in a real 128K RAM bank (id < 8), never in a
                # slot-only Dandanator bank (id >= 8). DATA (read-only, from flash)
                # has no such restriction.
                music_ram_only = model == "mld128" and btype in ("TRK", "WYZ")
                best_fit_index = -1
                min_leftover = sys.maxsize
                for j, b in enumerate(available_banks):
                    if music_ram_only and spectrum_banks[j] >= 8:
                        continue
                    available = available_bank_size[j]
                    if available >= bsize:
                        leftover = available - bsize
                        if min_leftover > leftover:
                            min_leftover = leftover
                            best_fit_index = j
                if best_fit_index != -1:
                    offset = len(available_banks[best_fit_index])
                    if best_fit_index == 0:
                        offset += bank0_offset
                    else:
                        offset += 0xC000
                    if btype == "TRK":
                        b = 2
                    elif btype == "SCR":
                        b = 1
                    elif btype == "WYZ":
                        b = 3
                    elif btype == "DATA":
                        b = 4
                    else:  # btype == "TXT"
                        sys.exit(_("ERROR: Unexpected data"))
                    index.append((b, bidx, best_fit_index, offset))
                    available_banks[best_fit_index] += bdata
                    available_bank_size[best_fit_index] -= bsize
                else:
                    del available_bank_size
                    del available_banks
                    del index
                    num_banks += 1
                    fits = False
                    break
            if num_banks > max_banks:
                sys.exit(_("ERROR: Not enough memory available"))

    index = [
        (b, bidx, spectrum_banks[bank], (offset & 0xFFFF))
        for (b, bidx, bank, offset) in index
    ]

    ######################################################################
    # Native routines (IMPORT / CALL -> OP_EXTERN).
    #
    # A routine's final address depends on the memory layout, which is only
    # known here (the allocator runs after generate_code). So we assemble each
    # routine at its final ORG, place it, and late-patch the [bank, addr_lo,
    # addr_hi] operand of every CALL that references it.
    extern_dispatch_asm = ""  # CYD_CALL dispatch table (filled after placement)
    # ARR_POOL base used to place strict-mld native routines; passed to do_asm_mld so
    # it can assert the assembled image ends exactly there (anti-collision). None when
    # there are no strict-mld native routines.
    mld_resident_pool_base = None
    if kept_blocks:
        # 48k = resident; 128k/+3/mld128/esxdos = paged bank at $C000 ($7FFD).
        # Strict mld (single Dandanator-slot bank) is not supported yet.
        if model not in ("48k", "128k", "plus3", "mld128", "mld", "esxdos"):
            sys.exit(
                _(
                    "ERROR: IMPORT/CALL native routines are not supported on the "
                    "{model} target."
                ).format(model=model)
            )
        # USES declares the cross-block callees a routine reaches via CYD_CALL:
        # each name must be a known callable (an IMPORT/ASM export). The compiler
        # injects an RT_<name> index per USES entry (build_uses_inc).
        for n, d in codegen.externs.items():
            for u in d["uses"]:
                if u not in codegen.extern_exports:
                    sys.exit(
                        _("ERROR: Block {n} USES unknown native routine: {u}").format(n=n, u=u)
                    )

        # Deterministic placement order over the blocks that survived DCE.
        routine_names = sorted(kept_blocks)

        # IMPORT "file.asm" paths are relative to the .cyd script's directory.
        extern_base_dir = os.path.dirname(os.path.abspath(args.input))

        # Resident ABI symbols (FLAGS, image buffer, video) a native routine may
        # reference by name, from the engine's --sym dump written by the size pass.
        extern_abi_inc = build_abi_inc(os.path.join(args.output_path, "cyd.sym"))
        # Plus the author's CYD arrays, reachable by name through the broker.
        extern_abi_inc += build_arrays_inc(codegen, spectrum_banks)

        def _assemble_block(r, org, with_syms):
            """Assemble block r at ORG; return (data, {export: addr}). Symbols are
            only resolved (via --sym) for EXPORTS blocks on the placement pass."""
            d = codegen.externs[r]
            exports = d["exports"] if (with_syms and d["explicit"]) else None
            # Shared ABI plus this block's RT_<name> indices (its USES callees).
            block_abi = extern_abi_inc + build_uses_inc(d["uses"], route_index)
            try:
                return assemble_extern_routine(
                    args.sjasmplus_path,
                    args.output_path,
                    r,
                    d["source"],
                    org,
                    exports=exports,
                    base_dir=extern_base_dir,
                    cyd_line=d.get("line"),
                    abi_inc=block_abi,
                    verbose=(verbose >= 1),
                )
            except OSError as e:
                sys.exit(f"{_('ERROR: Error assembling native routine.')}\n{e}")

        # extern_addr[callable] = (bank_byte, address). A block may expose several
        # callables (EXPORTS); a plain block/IMPORT exposes one, at its start. On
        # 48k the routine is resident and the bank byte is ignored; on 128k it is
        # the RAM bank the OP_EXTERN handler pages in before calling $C000+offset.
        extern_addr = {}

        def _place_block(r, org, bank_idx, bank_byte):
            """Re-assemble block r at its final ORG, append it to bank_idx (checking
            its size is stable vs. the measurement pass), and register the resolved
            address of every callable it exposes."""
            data, addrs = _assemble_block(r, org, True)
            if len(data) != sizes[r]:
                sys.exit(
                    _(
                        "ERROR: Native routine {r} changed size between passes "
                        "({old_size} -> {new_size}); its size must not depend "
                        "on its load address."
                    ).format(r=r, old_size=sizes[r], new_size=len(data))
                )
            available_banks[bank_idx] += data
            available_bank_size[bank_idx] -= len(data)
            d = codegen.externs[r]
            for callable_name in d["exports"]:
                # EXPORTS -> the label's own address; plain block -> the start.
                addr = addrs[callable_name] if d["explicit"] else org
                extern_addr[callable_name] = (bank_byte, addr)

        # Pass 1: measure every block at a provisional ORG (no symbols needed).
        sizes = {r: len(_assemble_block(r, 0xC000, False)[0]) for r in routine_names}
        for r in routine_names:
            if sizes[r] > 16 * 1024:
                sys.exit(
                    _("ERROR: Native routine {r} is too big for a bank.").format(r=r)
                    + f" ({sizes[r]} bytes)"
                )

        if model == "48k":
            total = sum(sizes.values())
            if total > available_bank_size[0]:
                sys.exit(
                    _("ERROR: Not enough memory for native routines.")
                    + f" ({total} > {available_bank_size[0]} bytes)"
                )
            # Place resident, at the end of bank 0.
            cursor = bank0_offset + len(available_banks[0])
            for r in routine_names:
                _place_block(r, cursor, 0, 0)
                cursor += sizes[r]
        elif model == "mld":
            # Strict mld (48K Dandanator): no $7FFD banks; code/data stream from
            # READ-ONLY flash slots. A native routine can be self-modifying or use
            # DEFS as scratch, so it must run from WRITABLE RAM -- exactly the
            # DIM-array problem. Reuse the resident pool ARR_POOL + ARR_INIT (copied
            # from flash at boot); no new runtime. Each routine is assembled at its
            # final ORG in the pool, its bytes ride in chunk 0's flash slot, and an
            # ARR_INIT_TABLE entry copies them into the pool at boot. CALL uses
            # [0, ORG] -> the direct-call handler (like 48k; strict mld does not
            # define OP_EXTERN_BANKED). ARR_POOL sits right after the interpreter
            # image, whose size is bank0_offset + the 7-byte-per-entry copy table.
            num_entries = len(codegen.arr_init_table) + len(routine_names)
            # ARR_POOL sits right after the saved interpreter image. Its size beyond
            # bank0_offset is the 7-byte-per-entry copy table PLUS the intro/loading
            # screen (also inside the image, before the block index, but stubbed out
            # in the size probe). Missing either shifts the routines' load address.
            arr_pool = (
                bank0_offset + 7 * num_entries + mld_intro_scr_size(loading_scr)
            )
            mld_resident_pool_base = arr_pool  # do_asm_mld asserts the image ends here
            pool_ceiling = 0xF000  # DAN_SAVE_BUFFER starts here; keep the pool below
            need = arr_pool + codegen.arr_pool_size + sum(sizes.values())
            if need > pool_ceiling:
                sys.exit(
                    _("ERROR: Not enough resident RAM for native routines on mld.")
                    + f" (needs up to ${need:04X}, ceiling ${pool_ceiling:04X})"
                )
            pool_off = codegen.arr_pool_size  # externs go after the arrays
            for r in routine_names:
                org = arr_pool + pool_off
                data, addrs = _assemble_block(r, org, True)
                if len(data) != sizes[r]:
                    sys.exit(
                        _(
                            "ERROR: Native routine {r} changed size between passes "
                            "({old_size} -> {new_size})."
                        ).format(r=r, old_size=sizes[r], new_size=len(data))
                    )
                src_off = len(available_banks[0])  # slot-relative pos in chunk 0
                available_banks[0] += data
                codegen.arr_init_table.append(
                    (f"__ext_{r}", 0, src_off, pool_off, len(data))
                )
                d = codegen.externs[r]
                for callable_name in d["exports"]:
                    addr = addrs[callable_name] if d["explicit"] else org
                    extern_addr[callable_name] = (0, addr)  # bank 0 -> direct call
                pool_off += len(data)
            codegen.arr_pool_size = pool_off
        else:  # 128k / +3 / mld128: place each block in a paged bank (>= 1).
            for r in routine_names:
                # Best-fit among the already-used paged banks; add a new bank
                # from spectrum_banks if none has room.
                best_j = -1
                min_leftover = sys.maxsize
                for j in range(1, len(available_banks)):
                    leftover = available_bank_size[j] - sizes[r]
                    if leftover >= 0 and leftover < min_leftover:
                        min_leftover = leftover
                        best_j = j
                if best_j == -1:
                    if len(available_banks) < len(spectrum_banks):
                        available_banks.append([])
                        available_bank_size.append(16 * 1024)
                        best_j = len(available_banks) - 1
                    else:
                        sys.exit(
                            _("ERROR: Not enough memory for native routines.")
                            + f" ({r})"
                        )
                addr = 0xC000 + len(available_banks[best_j])
                _place_block(r, addr, best_j, spectrum_banks[best_j])

        # Late-patch every CALL operand with the resolved [bank, addr_lo, addr_hi].
        for (rname, chunk_idx, pos) in codegen.extern_calls:
            bank_byte, addr = extern_addr[rname]
            available_banks[chunk_idx][pos] = bank_byte
            available_banks[chunk_idx][pos + 1] = addr & 0xFF
            available_banks[chunk_idx][pos + 2] = (addr >> 8) & 0xFF

        # Build the resident CYD_CALL dispatch table now that every callable's
        # (bank, address) is known. Emitted into the engine (see EXTERN_DISPATCH);
        # its size was reserved in bank0_offset. Only when CYD_CALL is used.
        if cyd_call_used:
            extern_dispatch_asm = build_dispatch_table(route_names, extern_addr)

    ######################################################################

    print("\nRAM usage:\n-----------------")
    total_bytes = 0
    bars_data = []
    for i, v in enumerate(available_banks):
        total_bytes += len(v)
        if abarAvailable:
            bars_data.append(
                (
                    f"Bank [{spectrum_banks[i]}]: {len(v)} / {available_bank_size[i]} bytes",
                    math.ceil(
                        (len(v) * 100.0) / (len(v) + available_bank_size[i]) * 100.0
                    )
                    / 100.0,
                )
            )
        else:
            print(
                f"Bank [{spectrum_banks[i]}]: {len(v)} Bytes / Free: {available_bank_size[i]} bytes."
            )
    if abarAvailable:
        asciibars.plot(
            bars_data,
            sep_lc=" -> ",
            count_pf="%",
            max_length=20,
            unit="▓",
            neg_unit="░",
            neg_max=100,
        )

    if use_wyz_tracker:
        print(_("Bank [1]: Reserved for WyzTracker."))

    available_bytes = 0
    for v in spectrum_banks:
        if v == 0:
            available_bytes += bank0_size_available
        elif v == 6 and model == "plus3" and use_wyz_tracker:
            available_bytes += 8 * 1024
        else:
            available_bytes += 16 * 1024

    print("\nSummary:")
    print(f"- {available_bytes} bytes available.")
    print(f"- {total_bytes} bytes used.")
    print(f"- {available_bytes-total_bytes} bytes free.")
    if abarAvailable:
        bars_data = [
            (
                "- RAM usage",
                math.ceil(((total_bytes * 100.0) / available_bytes) * 100.0) / 100.0,
            )
        ]
        asciibars.plot(
            bars_data,
            sep_lc=": ",
            count_pf="%",
            max_length=40,
            unit="▓",
            neg_unit="░",
            neg_max=100,
        )

    if verbose >= 1:
        print("\nIndex:\n-----------------")
        for i, v in enumerate(index):
            print(f"Type={v[0]} Index={v[1]} Bank={v[2]} Start Address=${v[3]:04X}")

    print()

    # Cutting the spectrum banks not used from the list
    spectrum_banks = spectrum_banks[0 : len(available_banks)]

    # In case we use WyzTracker, add bank 1
    if use_wyz_tracker:
        spectrum_banks.append(1)
        available_banks.append(wyz_player_bin)

    try:
        if model == "128k":
            if verbose > 0:
                print(_("Assembling Spectrum 128k TAP..."))
            output_name = output_name[:10]
            do_asm_128(
                data_len=codegen.data_len,
                sjasmplus_path=args.sjasmplus_path,
                output_path=args.output_path,
                verbose=(verbose >= 1),
                tap_name=output_name,
                index=index,
                blocks=available_banks,
                banks=spectrum_banks,
                size_interpreter=asm_size,
                bank0_offset=bank0_offset,
                sfx_asm=sfx,
                tokens=l_tokens,
                chars=l_chars,
                charw=l_charw,
                loading_scr=loading_scr,
                has_tracks=has_tracks,
                unused_opcodes=unused_opcodes,
                pause_start_value=args.pause_after_load,
                use_wyz_tracker=use_wyz_tracker,
                name=output_name,
                extern_dispatch=extern_dispatch_asm,
            )
        elif model == "esxdos":
            if verbose > 0:
                print(_("Assembling ESXDOS data file and loader..."))
            output_name = output_name[:8]
            do_asm_esxdos(
                data_len=codegen.data_len,
                sjasmplus_path=args.sjasmplus_path,
                output_path=args.output_path,
                verbose=(verbose >= 1),
                dat_name=output_name,
                index=index,
                blocks=available_banks,
                banks=spectrum_banks,
                size_interpreter=asm_size,
                bank0_offset=bank0_offset,
                sfx_asm=sfx,
                tokens=l_tokens,
                chars=l_chars,
                charw=l_charw,
                loading_scr=loading_scr,
                has_tracks=has_tracks,
                unused_opcodes=unused_opcodes,
                pause_start_value=args.pause_after_load,
                use_wyz_tracker=use_wyz_tracker,
                name=output_name,
                extern_dispatch=extern_dispatch_asm,
                autoboot=args.autoboot,
            )
        elif model == "plus3":
            if verbose > 0:
                print(_("Assembling Spectrum PLUS3 binary files..."))
            output_name = output_name[:8]
            do_asm_plus3(
                data_len=codegen.data_len,
                sjasmplus_path=args.sjasmplus_path,
                output_path=args.output_path,
                verbose=(verbose >= 1),
                dsk_name=output_name,
                index=index,
                blocks=available_banks,
                banks=spectrum_banks,
                size_interpreter=asm_size,
                bank0_offset=bank0_offset,
                sfx_asm=sfx,
                tokens=l_tokens,
                chars=l_chars,
                charw=l_charw,
                loading_scr=loading_scr,
                has_tracks=has_tracks,
                unused_opcodes=unused_opcodes,
                pause_start_value=args.pause_after_load,
                use_wyz_tracker=use_wyz_tracker,
                name=output_name,
                extern_dispatch=extern_dispatch_asm,
            )
        elif model == "mld" or model == "mld128":
            if verbose > 0:
                print(_("Assembling Spectrum {model}...").format(model=model.upper()))
            output_name = output_name[:8]
            do_asm_mld(
                data_len=codegen.data_len,
                sjasmplus_path=args.sjasmplus_path,
                output_path=args.output_path,
                verbose=(verbose >= 1),
                mld_name=output_name,
                index=index,
                blocks=available_banks,
                banks=spectrum_banks,
                size_interpreter=asm_size,
                bank0_offset=bank0_offset,
                sfx_asm=sfx,
                tokens=l_tokens,
                chars=l_chars,
                charw=l_charw,
                loading_scr=loading_scr,
                has_tracks=has_tracks,
                unused_opcodes=unused_opcodes,
                pause_start_value=args.pause_after_load,
                use_wyz_tracker=use_wyz_tracker,
                mld_type="$88" if model == "mld128" else "$83",
                mld_is_128=(model == "mld128"),
                name=output_name,
                extern_dispatch=extern_dispatch_asm,
                arr_init_table=codegen.arr_init_table,
                resident_pool_base=mld_resident_pool_base,
            )
        else:
            if verbose > 0:
                print(_("Assembling Spectrum 48k TAP..."))
            output_name = output_name[:10]
            do_asm_48(
                data_len=codegen.data_len,
                sjasmplus_path=args.sjasmplus_path,
                output_path=args.output_path,
                verbose=(verbose >= 1),
                tap_name=output_name,
                index=index,
                blocks=available_banks,
                banks=spectrum_banks,
                size_interpreter=asm_size,
                bank0_offset=bank0_offset,
                sfx_asm=sfx,
                tokens=l_tokens,
                chars=l_chars,
                charw=l_charw,
                loading_scr=loading_scr,
                unused_opcodes=unused_opcodes,
                pause_start_value=args.pause_after_load,
                name=output_name,
                extern_dispatch=extern_dispatch_asm,
            )
    except ValueError as e1:
        sys.exit(f"{_('ERROR: Error assembling source.')}\n{e1}")
    except OSError as e2:
        sys.exit(f"{_('ERROR: Error assembling source.')}\n{e2}")

    ######################################################################
    if model == "plus3":
        if verbose > 0:
            print(_("Assembling PLUS3 disk..."))
        files = [
            os.path.join(args.output_path, "DISK"),
            os.path.join(args.output_path, f"{output_name}.BIN"),
        ]
        track_list = []
        for b in blocks:
            btype = b[0]
            bpath = b[4]
            if btype == "SCR":
                # On the disk as NNN.csc, the name the engine opens: the cached
                # file's name also says how it was compressed.
                disk_csc = os.path.join(args.output_path, f"{b[1]:03d}.csc")
                shutil.copyfile(bpath, disk_csc)
                files.append(disk_csc)
            elif btype == "TRK":
                track_list.append(bpath)

        track_list_aux = []
        res = True
        try:
            for t in track_list:
                # NNN.BIN, in the work folder (not next to the .PT3)
                tb = os.path.join(args.output_path, os.path.splitext(os.path.basename(t))[0] + ".BIN")
                add_size_header(t, tb)
                track_list_aux.append(tb)

            files += track_list_aux

            make_plus3_dsk(
                filename=os.path.join(final_output, output_name + ".DSK"),
                filelist=files,
                label=output_name,
                disk_720=args.disk_720,
                verbose=(verbose >= 1),
            )
        except OSError:
            res = False

        try:
            for t in track_list_aux:
                if os.path.exists(t):
                    os.remove(t)
        except OSError:
            sys.exit("ERROR: could not create DSK file")
        finally:
            if not res:
                sys.exit("ERROR: could not create DSK file")

    ######################################################################
    if model == "esxdos":
        # ESXDOS distributes streamed media as loose files on the SD card root
        # (same folder as the .DAT); screen_manager_esxdos opens them by "NNN.CSC".
        if verbose > 0:
            print(_("Copying ESXDOS media files..."))
        for b in blocks:
            try:
                if b[0] == "SCR":
                    src = b[4]
                    dst = os.path.join(final_output, f"{b[1]:03d}.CSC")
                    with open(src, "rb") as fi, open(dst, "wb") as fo:
                        fo.write(fi.read())
                elif b[0] == "TRK":
                    # Vortex PT3: prepend the 2-byte size header music_manager_esxdos
                    # expects, writing "NNN.BIN" (mirrors the +3 track packaging).
                    dst = os.path.join(final_output, f"{b[1]:03d}.BIN")
                    add_size_header(b[4], dst)
            except OSError:
                sys.exit("ERROR: could not copy ESXDOS media file")

    ######################################################################
    collect_deliverables(work_path, final_output)
    if args.keep_temp:
        print(_("Intermediate files kept in {path}").format(path=work_path))
    else:
        shutil.rmtree(work_path, ignore_errors=True)
    _WORK["path"] = None

    if model == "mld" or model == "mld128":
        print(_("{model} generation completed ({tmp_timer})").format(model=model.upper(), tmp_timer=tmp_timer))
    else:
        print(_("TAP/DSK generation completed ({tmp_timer})").format(tmp_timer=tmp_timer))
    print(_("Compilation successful in {timer}").format(timer=timer))
    sys.exit(0)


def build_zxv_target(args, codegen, code, tokens, font, blocks, sfx, loading_scr,
                     use_wyz_tracker, wyz_player_bin, wyz_tracks, force_slice_texts,
                     final_output, work_path, output_name, verbose, timer, tmp_timer):
    """The zxv target: the bytecode packed onto the prebuilt CYD runtime for
    ZX-V (cydc_zxv.py). No assembler involved. Ends the program. The web
    target too: the same banks, in a web page with the JavaScript
    interpreter (cydc_web.py)."""
    _ = gettext.gettext
    from cydc_zxv import build_zxv, ZxvError
    from cydc_web import build_web
    web = args.model == "web"

    mode = args.zxv_mode or 0
    from cydc_zxv import image_from_png

    # Pictures: the Spectrum ones are the engine's .csc as they are (made
    # with images.json's lines and mirror); the runtime decompresses them
    # like IMG_LOAD. PNGs without colour clash for the numbers without one.
    csc_images = [(b[1], b[3]) for b in blocks if b[0] == "SCR"]
    images = []
    try:
        if args.images_path is not None:
            have = {n for n, _c in csc_images}
            for i in range(256):
                if i in have:
                    continue
                png = find_file_any_case(args.images_path, f"{i:03d}.png")
                if os.path.isfile(png):
                    with open(png, "rb") as f:
                        head, body = image_from_png(f.read(), mode, name=os.path.basename(png))
                    images.append((i, head, body))
    except (ZxvError, ValueError, OSError) as e:
        sys.exit(_("ERROR: {e}").format(e=e))

    from cydc_zxv import assemble_sfx, wyz_bank

    # Music: the PT3 modules as they are, or the engine's WyzTracker bank.
    tracks = [(b[1], b[3]) for b in blocks if b[0] == "TRK"]
    wyz = None
    if wyz_player_bin is not None:
        try:
            wyz = wyz_bank(wyz_player_bin, os.path.join(work_path, "wyz.sym"))
        except (ZxvError, OSError) as e:
            sys.exit(_("ERROR: {e}").format(e=e))
    sfx_bank = None
    if sfx is not None:
        try:
            sfx_bank = assemble_sfx(sfx, args.sjasmplus_path, work_path)
        except (ZxvError, OSError) as e:
            sys.exit(_("ERROR: {e}").format(e=e))

    # SAMPLE n: NNN.wav, to 8-bit PCM or ADPCM; AYFX n: the .afb as it is.
    from cydc_zxv import read_wav, sample_banks
    samples = {}
    if args.samples_path is not None:
        for i in range(256):
            wav = find_file_any_case(args.samples_path, f"{i:03d}.wav")
            if os.path.isfile(wav):
                try:
                    samples[i] = read_wav(wav)
                except ZxvError as e:
                    sys.exit(_("ERROR: {e}").format(e=e))
    try:
        smp_banks = sample_banks(samples)
    except ZxvError as e:
        sys.exit(_("ERROR: {e}").format(e=e))
    afb = None
    if args.ayfx_bank is not None:
        try:
            with open(args.ayfx_bank, "rb") as f:
                afb = f.read()
        except OSError as e:
            sys.exit(_("ERROR: {e}").format(e=e))

    if verbose > 0:
        print(_("Packing the adventure for the web...") if web else _("Packing the adventure for ZX-V..."))
    tmp_timer.reset()
    output_file = os.path.join(final_output, output_name + (".html" if web else ".zxv"))
    try:
        info = (build_web if web else build_zxv)(
            codegen=codegen,
            code=code,
            tokens=tokens,
            font=font,
            output_file=output_file,
            name=output_name,
            slice_text=force_slice_texts,
            pause_start=args.pause_after_load,
            show_bytecode=args.show_bytecode,
            mode=mode,
            images=images,
            csc_images=csc_images,
            load_scr=loading_scr,
            tracks=tracks,
            sfx=sfx_bank,
            wyz=wyz,
            wyz_tracks=list(wyz_tracks.keys()),
            samples=smp_banks,
            afb=afb,
        )
    except ZxvError as e:
        sys.exit(_("ERROR: {e}").format(e=e))
    except OSError as e:
        if web:
            sys.exit(_("ERROR: could not write the web page: {e}").format(e=e))
        sys.exit(_("ERROR: could not write the ZX-V program: {e}").format(e=e))
    emit_codegen_warnings(codegen, args)
    if args.debug_errors:
        write_debug_map(codegen, os.path.join(final_output, f"{output_name}.map"))

    if not args.keep_temp:
        shutil.rmtree(work_path, ignore_errors=True)
    _WORK["path"] = None
    print(_("{file}: {chunks} block(s), {bytecode} bytes of bytecode, {size} bytes ({tmp_timer})").format(
        file=os.path.basename(output_file), tmp_timer=tmp_timer, **info))
    print(_("Compilation successful in {timer}").format(timer=timer))
    sys.exit(0)


def _say_work_kept(failed):
    """After a failed build, where its intermediate files are."""
    path = _WORK["path"]
    if failed and path and os.path.isdir(path):
        sys.stderr.write(gettext.gettext("Intermediate files kept in {path}").format(path=path) + "\n")


def cli():
    """Top-level entry point: turn any unexpected exception into a clean
    message instead of dumping a Python traceback on the author.

    Intentional ``sys.exit(...)`` calls raise ``SystemExit`` (a ``BaseException``),
    so they pass through untouched; only genuine bugs are caught here.
    """
    # The text compressor runs worker processes; in a frozen (PyInstaller)
    # executable each worker re-runs the program unless this intercepts it.
    multiprocessing.freeze_support()
    try:
        main()
    except SystemExit as e:
        _say_work_kept(e.code not in (0, None))
        raise
    except Exception as e:
        _say_work_kept(True)
        sys.stderr.write(f"\nERROR [INTERNAL]: {type(e).__name__}: {e}\n")
        sys.stderr.write(
            "Unexpected compiler error. Re-run with -v for the full traceback "
            "and please report it together with your .cyd source.\n"
        )
        if "-v" in sys.argv:
            traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    cli()
