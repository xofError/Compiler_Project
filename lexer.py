#!/usr/bin/env python3
"""TesLang lexical analyzer.

Reads TesLang source from stdin, removes nested </ ... /> comments, and reports
tokens with Line, Column, Token, and Value columns.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from typing import List, Optional, Tuple


KEYWORDS = {
    "funk": "FUNK",
    "int": "INT",
    "vector": "VECTOR",
    "str": "STR",
    "mstr": "MSTR",
    "bool": "BOOL",
    "null": "NULL",
    "as": "AS",
    "AS": "AS",
    "for": "FOR",
    "FOR": "FOR",
    "to": "TO",
    "TO": "TO",
    "begin": "BEGIN",
    "BEGIN": "BEGIN",
    "end": "END",
    "END": "END",
    "endfor": "ENDFOR",
    "ENDFOR": "ENDFOR",
    "if": "IF",
    "IF": "IF",
    "else": "ELSE",
    "ELSE": "ELSE",
    "endif": "ENDIF",
    "ENDIF": "ENDIF",
    "while": "WHILE",
    "WHILE": "WHILE",
    "endwhile": "ENDWHILE",
    "ENDWHILE": "ENDWHILE",
    "do": "DO",
    "DO": "DO",
    "return": "RETURN",
    "RETURN": "RETURN",
    "print": "PRINT",
    "list": "LIST",
    "length": "LEN",
    "true": "BOOL_LITERAL",
    "false": "BOOL_LITERAL",
}

SINGLE_CHAR_SYMBOLS = {
    "<": "LT",
    ">": "GT",
    "(": "LPAREN",
    ")": "RPAREN",
    "{": "LBRACE",
    "}": "RBRACE",
    "[": "LBRACKET",
    "]": "RBRACKET",
    "=": "ASSIGN",
    "+": "PLUS",
    "-": "MINUS",
    "*": "STAR",
    "/": "SLASH",
    "!": "NOT",
    ";": "SEMI",
    ",": "COMMA",
    "?": "QUESTION",
    ":": "COLON",
}

TWO_CHAR_SYMBOLS = {
    "::": "DCOLON",
    "==": "EQ",
    "!=": "NE",
    "<=": "LE",
    ">=": "GE",
    "&&": "AND",
    "||": "OR",
    "=>": "ARROW",
}

COMMENT_START = "</"
COMMENT_END = "/>"
STRING_QUOTES = {
    "'": "'",
    '"': '"',
    "‘": "’",
    "“": "”",
}


@dataclass(frozen=True)
class Token:
    line: int
    column: int
    type: str
    value: str


class Lexer:
    def __init__(self, code: str):
        self.code = code
        self.i = 0
        self.line = 1
        self.col = 1
        self.tokens: List[Token] = []
        self.errors: List[str] = []

    def current(self) -> Optional[str]:
        return None if self.i >= len(self.code) else self.code[self.i]

    def peek(self, offset: int = 1) -> Optional[str]:
        index = self.i + offset
        return None if index >= len(self.code) else self.code[index]

    def starts_with(self, text: str) -> bool:
        return self.code.startswith(text, self.i)

    def advance(self) -> str:
        ch = self.code[self.i]
        self.i += 1
        if ch == "\n":
            self.line += 1
            self.col = 1
        else:
            self.col += 1
        return ch

    def add_token(self, line: int, column: int, token_type: str, value: str) -> None:
        self.tokens.append(Token(line, column, token_type, value))

    def add_error(self, message: str) -> None:
        self.errors.append(message)

    def skip_comment(self) -> bool:
        start_line = self.line
        start_col = self.col
        depth = 1

        for _ in COMMENT_START:
            self.advance()

        while self.current() is not None:
            if self.starts_with(COMMENT_START):
                for _ in COMMENT_START:
                    self.advance()
                depth += 1
                continue

            if self.starts_with(COMMENT_END):
                for _ in COMMENT_END:
                    self.advance()
                depth -= 1
                if depth == 0:
                    return True
                continue

            self.advance()

        self.add_error(f"ERROR at line {start_line}, column {start_col}: unclosed comment")
        return False

    def tokenize_identifier_or_keyword(self) -> None:
        start_line = self.line
        start_col = self.col
        value = ""
        while self.current() is not None and (self.current().isalnum() or self.current() == "_"):
            value += self.advance()
        token_type = KEYWORDS.get(value, "IDENT")
        self.add_token(start_line, start_col, token_type, value)

    def tokenize_number(self) -> None:
        start_line = self.line
        start_col = self.col
        value = ""
        while self.current() is not None and self.current().isdigit():
            value += self.advance()
        self.add_token(start_line, start_col, "NUMBER", value)

    def tokenize_string(self) -> None:
        start_line = self.line
        start_col = self.col

        if self.starts_with('"""'):
            for _ in range(3):
                self.advance()
            value = ""
            while self.current() is not None and not self.starts_with('"""'):
                if self.current() == "\\" and self.peek() is not None:
                    self.advance()
                    escaped = self.advance()
                    escape_map = {"n": "\n", "t": "\t", "\\": "\\", '"': '"', "'": "'"}
                    value += escape_map.get(escaped, escaped)
                else:
                    value += self.advance()
            if not self.starts_with('"""'):
                self.add_error(f"ERROR at line {start_line}, column {start_col}: unterminated multi-line string literal")
                return
            for _ in range(3):
                self.advance()
            self.add_token(start_line, start_col, "MSTRING", value)
            return

        quote = self.advance()
        closing_quote = STRING_QUOTES[quote]
        value = ""
        while self.current() is not None and self.current() != closing_quote:
            if self.current() == "\n":
                self.add_error(f"ERROR at line {start_line}, column {start_col}: unterminated string literal")
                return
            if self.current() == "\\" and self.peek() is not None:
                self.advance()
                escaped = self.advance()
                escape_map = {"n": "\n", "t": "\t", "\\": "\\", '"': '"', "'": "'"}
                value += escape_map.get(escaped, escaped)
                continue
            value += self.advance()

        if self.current() != closing_quote:
            self.add_error(f"ERROR at line {start_line}, column {start_col}: unterminated string literal")
            return

        self.advance()
        self.add_token(start_line, start_col, "STRING", value)

    def tokenize(self) -> Tuple[List[Token], List[str]]:
        while self.i < len(self.code):
            ch = self.current()
            if ch is None:
                break

            if ch.isspace():
                self.advance()
                continue

            if self.starts_with(COMMENT_START):
                if not self.skip_comment():
                    break
                continue

            if ch.isalpha() or ch == "_":
                self.tokenize_identifier_or_keyword()
                continue

            if ch.isdigit():
                self.tokenize_number()
                continue

            if ch in STRING_QUOTES:
                error_count = len(self.errors)
                self.tokenize_string()
                if len(self.errors) > error_count:
                    break
                continue

            start_line = self.line
            start_col = self.col
            two = self.code[self.i : self.i + 2]
            if two in TWO_CHAR_SYMBOLS:
                self.advance()
                self.advance()
                self.add_token(start_line, start_col, TWO_CHAR_SYMBOLS[two], two)
                continue

            if ch in SINGLE_CHAR_SYMBOLS:
                self.advance()
                self.add_token(start_line, start_col, SINGLE_CHAR_SYMBOLS[ch], ch)
                continue

            self.add_error(f"ERROR at line {start_line}, column {start_col}: unknown character {ch!r}")
            self.advance()

        self.add_token(self.line, self.col, "EOF", "")
        return self.tokens, self.errors


def print_plain(tokens: List[Token]) -> None:
    print("Line | Column | Token | Value")
    for token in tokens:
        print(f"{token.line} | {token.column} | {token.type} | {token.value}")


def print_pretty_table(tokens: List[Token], use_color: bool = True) -> None:
    reset = "\033[0m"
    bold = "\033[1m"
    cyan = "\033[96m"
    green = "\033[92m"
    yellow = "\033[93m"

    def c(text: str, code: str) -> str:
        return f"{code}{text}{reset}" if use_color else text

    headers = ["Line", "Column", "Token", "Value"]
    widths = [max(len(headers[0]), *(len(str(t.line)) for t in tokens)) if tokens else len(headers[0]),
              max(len(headers[1]), *(len(str(t.column)) for t in tokens)) if tokens else len(headers[1]),
              max(len(headers[2]), *(len(t.type) for t in tokens)) if tokens else len(headers[2]),
              max(len(headers[3]), *(len(str(t.value)) for t in tokens)) if tokens else len(headers[3])]

    sep = "+" + "+".join("-" * (w + 2) for w in widths) + "+"
    print(c(sep, cyan))
    print("| " + " | ".join(c(h.ljust(w), bold) for h, w in zip(headers, widths)) + " |")
    print(c(sep, cyan))
    for token in tokens:
        row = [str(token.line), str(token.column), token.type, str(token.value)]
        print("| " + " | ".join(c(v.ljust(w), green if i == 2 else yellow if i == 3 else "") for i, (v, w) in enumerate(zip(row, widths))) + " |")
    print(c(sep, cyan))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="TesLang lexer")
    parser.add_argument("--format", choices=["pretty", "plain"], default="pretty")
    parser.add_argument("--color", choices=["auto", "always", "never"], default="auto")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    use_color = args.color == "always" or (args.color == "auto" and sys.stdout.isatty())
    code = sys.stdin.read()
    tokens, errors = Lexer(code).tokenize()
    if errors:
        for error in errors:
            print(error)
        sys.exit(1)
    if args.format == "plain":
        print_plain(tokens)
    else:
        print_pretty_table(tokens, use_color)


if __name__ == "__main__":
    main()
