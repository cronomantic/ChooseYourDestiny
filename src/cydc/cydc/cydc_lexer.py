#
# Choose Your Destiny.
#
# Copyright (C) 2024 Sergio Chico <cronomantic@gmail.com>
#
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU Affero General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU Affero General Public License for more details.
#
# You should have received a copy of the GNU Affero General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.
#

import re

from ply import lex as lex


class CydcLexer(object):
    def __init__(self):
        self.lexer = None
        self.txt_pos = 0
        # True after an ASM keyword until the header-ending newline switches the
        # lexer into verbatim body capture (see _capture_asm_body).
        self.asm_pending = False
        self.errors = []
        self.special_chars = [
            c.decode("iso-8859-15")
            for c in (
                b"\xaa",
                b"\xa1",
                b"\xbf",
                b"\xab",
                b"\xbb",
                b"\xe1",
                b"\xe9",
                b"\xed",
                b"\xf3",
                b"\xfa",
                b"\xf1",
                b"\xd1",
                b"\xe7",
                b"\xc7",
                b"\xfc",
                b"\xdc",
            )
        ]

        subtitute_chars_keys = [
            c.decode("iso-8859-15")
            for c in (
                b"\xc1",
                b"\xc9",
                b"\xcd",
                b"\xd3",
                b"\xda",
                b"\xab",
                b"\xbb",
            )
        ]
        subtitute_chars_values = [
            c.decode("iso-8859-15")
            for c in (
                b"\x41",
                b"\x45",
                b"\x49",
                b"\x4f",
                b"\x55",
                b"\x22",
                b"\x22",
            )
        ]
        self.subtitute_chars = {
            k: v for (k, v) in zip(subtitute_chars_keys, subtitute_chars_values)
        }
        subtitute_chars_keys = [
            8212,
            8216,
            8217,
            0x02F5,
            0x02F6,
            0x030B,
            0x030F,
            0x00FD,
            0x00DD,
        ]
        subtitute_chars_values = [
            c.decode("iso-8859-15")
            for c in (
                b"\x2d",
                b"\x27",
                b"\x27",
                b"\x22",
                b"\x22",
                b"\x22",
                b"\x22",
                b"\x79",
                b"\x59",
            )
        ]
        self.unicode_subtitute_chars = {
            k: v for (k, v) in zip(subtitute_chars_keys, subtitute_chars_values)
        }

    states = (("rawtext", "exclusive"),)

    reserved = {
        "END": "END",
        "GOTO": "GOTO",
        "GOSUB": "GOSUB",
        "RETURN": "RETURN",
        "LABEL": "LABEL",
        "IF": "IF",
        "THEN": "THEN",
        "ELSE": "ELSE",
        "ENDIF": "ENDIF",
        "LET": "LET",
        "CONST": "CONST",
        "DIM": "DIM",
        "ELSEIF": "ELSEIF",
        "SET": "SET",
        "TO": "TO",
        "DECLARE": "DECLARE",
        "AS": "AS",
        "NEWLINE": "NEWLINE",
        "WHILE": "WHILE",
        "WEND": "WEND",
        "DO": "DO",
        "UNTIL": "UNTIL",
        "AND": "AND",
        "OR": "OR",
        "NOT": "NOT",
        "INK": "INK",
        "PAPER": "PAPER",
        "BORDER": "BORDER",
        "AT": "AT",
        "PRINT": "PRINT",
        "MARGINS": "MARGINS",
        "PICTURE": "PICTURE",
        "DISPLAY": "DISPLAY",
        "RANDOM": "RANDOM",
        "RANDOMIZE": "RANDOMIZE",
        "CENTER": "CENTER",
        "OPTION": "OPTION",
        "WAITKEY": "WAITKEY",
        "INKEY": "INKEY",
        "WAIT": "WAIT",
        "PAUSE": "PAUSE",
        "CHOOSE": "CHOOSE",
        "TYPERATE": "TYPERATE",
        "CLEAR": "CLEAR",
        "PAGEPAUSE": "PAGEPAUSE",
        "CHAR": "CHAR",
        "TAB": "TAB",
        "BRIGHT": "BRIGHT",
        "FLASH": "FLASH",
        "SFX": "SFX",
        "TRACK": "TRACK",
        "PLAY": "PLAY",
        "LOOP": "LOOP",
        "REPCHAR": "REPCHAR",
        "XPOS": "XPOS",
        "YPOS": "YPOS",
        "MIN": "MIN",
        "MAX": "MAX",
        "BLIT": "BLIT",
        "MENUCONFIG": "MENUCONFIG",
        "MENUKEY": "MENUKEY",
        "MENUJOY": "MENUJOY",
        "ISDISK": "ISDISK",
        "BACKSPACE": "BACKSPACE",
        "LOAD": "LOAD",
        "SAVE": "SAVE",
        "RAMLOAD": "RAMLOAD",
        "RAMSAVE": "RAMSAVE",
        "SAVERESULT": "SAVERESULT",
        "FADEOUT": "FADEOUT",
        "FADEIN": "FADEIN",
        "PALETTE": "PALETTE",
        "SAMPLE": "SAMPLE",
        "AYFX": "AYFX",
        "FILLATTR": "FILLATTR",
        "PUTATTR": "PUTATTR",
        "ATTRVAL": "ATTRVAL",
        "ATTRMASK": "ATTRMASK",
        "CHANGED": "CHANGED",
        "OPTIONVAL": "OPTIONVAL",
        "OPTIONSEL": "OPTIONSEL",
        "NUMOPTIONS": "NUMOPTIONS",
        "CLEAROPTIONS": "CLEAROPTIONS",
        "GETATTR": "GETATTR",
        "VALUE": "VALUE",
        "WINDOW": "WINDOW",
        "CHARSET": "CHARSET",
        "LASTPOS": "LASTPOS",
        "KEMPSTON": "KEMPSTON",
        "IMPORT": "IMPORT",
        "FROM": "FROM",
        "CALL": "CALL",
        "ASM": "ASM",
        "EXPORTS": "EXPORTS",
        "USES": "USES",
        "DATA": "DATA",
        "READ": "READ",
        "RESTORE": "RESTORE",
        "DATAEND": "DATAEND",
        "FOR": "FOR",
        "NEXT": "NEXT",
        "STEP": "STEP",
        "WORD": "WORD",
        "DWORD": "DWORD",
        "SWAP": "SWAP",
        "ENUM": "ENUM",
        "SELECT": "SELECT",
        "CASE": "CASE",
        "ENDSELECT": "ENDSELECT",
        "REPEAT": "REPEAT",
    }

    # token_list
    tokens = [
        "TEXT",
        "COLON",
        "CODE_BLOCK_END",
        "ERROR_CLOSE_TEXT",
        "NEWLINE_CHAR",
        "ERROR_TEXT",
        # "END_OF_FILE",
    ]
    tokens += [
        "SHORT_LABEL",
        "BIN_NUMBER",
        "DEC_NUMBER",
        "HEX_NUMBER",
        "CHAR_NUMBER",
        "ID",
        "AT_CHAR",
        "COMMA",
    ]
    tokens += ["PLUS", "MINUS", "EQUALS", "SHIFT_L", "SHIFT_R"]
    tokens += ["INCREMENT", "DECREMENT"]
    tokens += ["NOT_EQUALS", "LESS_EQUALS", "MORE_EQUALS", "LESS_THAN", "MORE_THAN"]
    tokens += ["LPAREN", "RPAREN", "LCARET", "RCARET", "LCURLY", "RCURLY"]
    tokens += ["DOTDOT"]
    tokens += ["AND_B", "OR_B", "NOT_B"]
    tokens += ["STRING"]
    # Verbatim body of an ASM ... ENDASM inline native-routine block.
    tokens += ["ASM_BODY"]
    tokens += list(reserved.values())

    @property
    def lineno(self):
        if self.lexer is None:
            return 1
        return self.lexer.lineno

    @lineno.setter
    def lineno(self, value):
        if self.lexer is not None:
            self.lexer.lineno = value

    @property
    def lexpos(self):
        if self.lexer is None:
            return 0
        return self.lexer.lexpos

    @lexpos.setter
    def lexpos(self, value):
        if self.lexer is not None:
            self.lexer.lexpos = value

    def t_close_code(self, t):
        r"\]\]"
        self.txt_pos = t.lexer.lexpos
        t.type = "CODE_BLOCK_END"
        t.lexer.begin("rawtext")
        return t

    def t_ERROR_CLOSE_TEXT(self, t):
        r"\[\["
        # Found [[ while in INITIAL (code) state - this is an error
        # Should only see [[ in rawtext state
        t.type = "ERROR_CLOSE_TEXT"
        t.value = t.lexer.lineno
        return t

    def t_rawtext_open_code(self, t):
        r"\[\["
        # Extract raw text that was between the previous ]] and this [[
        string = t.lexer.lexdata[self.txt_pos : t.lexer.lexpos - 2]
        if len(string) > 0:
            t.type, t.value = self._parse_string(string, t.lexer.lineno)
            t.lexpos = self.txt_pos  # where the text starts (its column in the map)
            t.lineno = t.lexer.lineno - string.count("\n")  # and its line
            t.lexer.begin("INITIAL")  # Enter code state
            return t
        else:
            t.lexer.begin("INITIAL")  # Enter code state, no text to emit
            return None

    def t_comment(self, t):
        r"/\*(.|\n|\r|\r\n)*?\*/"
        t.lexer.lineno += self._count_newlines(t.value.count("\r"), t.value.count("\n"))
        return None

    # --- RAWTEXT state: accumulate raw text, ignore code keywords ---
    t_rawtext_ignore = " \t"

    def t_rawtext_NEWLINE_CHAR(self, t):
        r"(\n|\r|\r\n)+"
        t.lexer.lineno += self._count_newlines(t.value.count("\r"), t.value.count("\n"))
        return None

    def t_rawtext_error(self, t):
        t.lexer.skip(1)

    # ---- CODE state (INITIAL): tokenize statements ---

    t_COLON = r":"
    t_AT_CHAR = r"@"
    t_INCREMENT = r"\+="
    t_DECREMENT = r"-="
    t_NOT_EQUALS = r"<>"
    t_LESS_EQUALS = r"<="
    t_MORE_EQUALS = r">="
    t_SHIFT_L = r"<<"
    t_SHIFT_R = r">>"
    t_LESS_THAN = r"<"
    t_MORE_THAN = r">"
    t_NOT_B = r"!"
    t_AND_B = r"&"
    t_OR_B = r"\|"
    t_PLUS = r"\+"
    t_MINUS = r"-"
    t_EQUALS = r"="
    t_LPAREN = r"\("
    t_RPAREN = r"\)"
    t_COMMA = r","
    t_LCARET = r"\["
    t_RCARET = r"\]"
    t_LCURLY = r"\{"
    t_RCURLY = r"\}"
    t_DOTDOT = r"\.\."

    # Ignored characters in code mode
    t_INITIAL_ignore = " \t"

    def t_INITIAL_NEWLINE_CHAR(self, t):
        r"(\n|\r|\r\n)+"
        t.lexer.lineno += self._count_newlines(t.value.count("\r"), t.value.count("\n"))
        if self.asm_pending:
            # The newline that ends the `ASM name ...` header line: from here to
            # `ENDASM` is the verbatim routine body, not CYD code.
            self.asm_pending = False
            return self._capture_asm_body(t)
        return t

    def _capture_asm_body(self, t):
        """Capture the verbatim body of an ``ASM ... ENDASM`` inline block.

        Called from the newline that ends the ASM header line. Scans lexdata from
        the current position to a line whose only content is ``ENDASM`` (optionally
        indented; anything after it on that line is ignored), emits an ``ASM_BODY``
        token holding the raw body text, and advances the lexer past the ``ENDASM``
        line. The body is NOT tokenised as CYD (it is Z80 assembler).
        """
        data = t.lexer.lexdata
        start = t.lexer.lexpos  # first char of the body (a line start)
        body_line = t.lexer.lineno  # .cyd line where the body begins
        m = re.compile(r"(?m)^[ \t]*ENDASM\b[^\r\n]*").search(data, start)
        if m is None:
            self.errors.append(
                {
                    "line": t.lexer.lineno,
                    "column": 0,
                    "char": "",
                    "message": "Unterminated ASM block (missing ENDASM)",
                }
            )
            body = data[start:]
            t.lexer.lineno += self._count_newlines(
                body.count("\r"), body.count("\n")
            )
            t.lexer.lexpos = len(data)
        else:
            body = data[start : m.start()]
            consumed = data[start : m.end()]
            t.lexer.lineno += self._count_newlines(
                consumed.count("\r"), consumed.count("\n")
            )
            t.lexer.lexpos = m.end()
        t.type = "ASM_BODY"
        t.value = body
        t.lineno = body_line
        return t

    def t_STRING(self, t):
        r'"(?:[^"\n\]]|\](?!\]))*"'
        # A string ends on its own line and cannot contain ]]: otherwise an
        # unclosed quote would swallow the block close and the text up to the
        # next quote on the line.
        t.value = t.value[1:-1]  # strip the surrounding quotes
        return t

    def t_UNTERMINATED_STRING(self, t):
        r'"(?:[^"\n\]]|\](?!\]))*'
        # A quote not closed before the end of the line or a ]]: discard up to
        # there without consuming the ]], so the block still closes where it should.
        self.errors.append(
            {
                "line": t.lexer.lineno,
                "column": 0,
                "char": "",
                "message": "Unterminated string (missing closing quote)",
            }
        )
        return None

    def t_CHAR_NUMBER(self, t):
        r"'[^'\n]'"
        # Character literal 'A' -> its glyph code (same charset mapping as text),
        # usable anywhere a numeric literal is (DATA, DIM, LET, expressions).
        mapped = self._replace_chars(t.value[1])
        t.value = (ord(mapped[0]) & 0xFF) if mapped else 0
        return t

    def t_SHORT_LABEL(self, t):
        r"\#[a-zA-Z_][a-zA-Z0-9_]*"
        t.value = t.value[1:]
        t.type = self.reserved.get(
            t.value.upper(), "SHORT_LABEL"
        )  # Check for reserved words
        return t

    def t_BIN_NUMBER(self, t):
        r"0[bB][01]+"
        try:
            t.value = int(t.value, 0)
        except ValueError:
            print(f"Integer value too large: {t.value}")
            t.value = 0
        return t

    def t_HEX_NUMBER(self, t):
        r"0[xX][0-9a-fA-F]+"
        try:
            t.value = int(t.value, 0)
        except ValueError:
            print(f"Integer value too large: {t.value}")
            t.value = 0
        return t

    def t_DEC_NUMBER(self, t):
        r"\d+"
        try:
            t.value = int(t.value)
        except ValueError:
            print(f"Integer value too large: {t.value}")
            t.value = 0
        return t

    def t_ID(self, t):
        r"[a-zA-Z_][a-zA-Z0-9_]*"
        t.type = self.reserved.get(t.value.upper(), "ID")  # Check for reserved words
        if t.type == "ASM":
            # Arm verbatim body capture at the next newline (see _capture_asm_body).
            self.asm_pending = True
        return t

    def t_INITIAL_error(self, t):
        self.errors.append(
            {
                "line": t.lexer.lineno,
                "column": 0,
                "char": t.value[0],
                "message": "Illegal character",
            }
        )
        t.lexer.skip(1)

    # EOF handling in rawtext state - emit remaining text
    def t_rawtext_eof(self, t):
        string = t.lexer.lexdata[self.txt_pos : t.lexer.lexpos]
        if len(string) > 0:
            t.type, t.value = self._parse_string(string, t.lexer.lineno)
            t.lexpos = self.txt_pos  # where the text starts
            t.lineno = t.lexer.lineno - string.count("\n")  # and its line
            self.txt_pos = t.lexer.lexpos
            return t
        else:
            return None

    def t_error(self, t):
        self.errors.append(
            {
                "line": t.lexer.lineno,
                "column": 0,
                "char": t.value[0],
                "message": "Illegal character",
            }
        )
        t.lexer.skip(1)  # just skip chars

    # Build the lexer
    def build(self, **kwargs):
        self.lexer = lex.lex(module=self, **kwargs)

    def input(self, data):
        self.txt_pos = 0
        self.asm_pending = False
        self.texts = []
        self.errors = []
        self.lexer.input(data)
        self.lexer.lineno = 1  # ply keeps counting across inputs otherwise
        # Always start in rawtext state (JSP/PHP style - code inside [[ ]])
        self.lexer.begin("rawtext")

    def token(self):
        return self.lexer.token()

    def get_tokens(self):
        return [
            i for i in self.tokens if i not in ("OPEN_TEXT", "COMMENT", "CLOSE_TEXT")
        ]

    def test(self, data):
        # Test it output
        self.input(data)
        while True:
            tok = self.token()
            if not tok:
                break
            print(tok)

    def _replace_chars(self, old_string):
        """Replace carriage returns and special characters"""
        new_string = ""
        for char in old_string:
            if ord(char) > 127:
                try:
                    char = self.special_chars.index(char) + 16
                except ValueError:
                    if char in self.subtitute_chars:
                        char = self.subtitute_chars[char]
                    elif ord(char) in self.unicode_subtitute_chars:
                        char = self.unicode_subtitute_chars[ord(char)]
                    else:
                        char = ord(char)
            elif char == "\n":
                char = ord("\r")
            if not isinstance(char, int):
                char = ord(char)
            new_string += chr(char)
        return new_string

    def _parse_string(self, old_string, current_line):
        """parse to check if string is correct"""
        new_string = self._replace_chars(old_string)
        pos = 0
        line = current_line
        errors = []
        for char in new_string:
            if ord(char) == ord("\r"):
                pos = 0
                line += 1
            elif ord(char) > 127:
                errors.append((line, pos, char))
                self.errors.append(
                    {
                        "line": line,
                        "column": pos,
                        "char": char,
                        "message": "Undefined codification error",
                    }
                )
                pos += 1
            else:
                pos += 1
        if len(errors) > 0:
            token_type = "ERROR_TEXT"
            token_value = ("ERROR_TEXT", errors)
        else:
            token_type = "TEXT"
            token_value = ("TEXT", new_string)
        return token_type, token_value

    def _count_newlines(self, num_r, num_n):
        if num_n == 0 and num_r == 0:
            return 0
        elif num_n == 0 and num_r > 0:
            return num_r
        return num_n
