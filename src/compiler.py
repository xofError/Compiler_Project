#!/usr/bin/env python3
"""TesLang compiler command-line entry point.

Pipeline:
1. Lexer turns source text into tokens.
2. Parser turns tokens into an AST.
3. SemanticAnalyzer validates names, scopes, and types.
4. Optional codegen emits TSVM IR when --emit-ir is provided.
"""

from __future__ import annotations

import argparse
import sys
from typing import List, Sequence

from src.lexer import Lexer
from src.parser import Parser
from src.semantic import SemanticAnalyzer


RESET = "\033[0m"
BOLD = "\033[1m"
GREEN = "\033[92m"
RED = "\033[91m"


def color(text: str, code: str, enabled: bool) -> str:
    return code + text + RESET if enabled else text


def print_diagnostics(errors: Sequence[object], use_color: bool) -> None:
    if not errors:
        print(color("No syntax or semantic errors found.", GREEN, use_color))
        return
    for error in errors:
        print(color("Error:", RED + BOLD, use_color))
        print(error)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="TesLang compiler front-end and TSVM IR generator")
    parser.add_argument("--tokens", action="store_true", help="only print lexer tokens")
    parser.add_argument("--emit-ir", action="store_true", help="generate TSVM intermediate code after successful checks")
    parser.add_argument(
        "--builtin-style",
        choices=["tsvm", "pdf"],
        default="tsvm",
        help="use TSVM builtins iget/iput or handout names read/log in generated IR",
    )
    parser.add_argument("--color", choices=["auto", "always", "never"], default="auto")
    return parser.parse_args()


def compile_source(source: str) -> tuple[object | None, List[object]]:
    """Run lexer, parser, and semantic analysis. Return (program, errors)."""
    tokens, lexer_errors = Lexer(source).tokenize()
    if lexer_errors:
        return None, list(lexer_errors)

    parser = Parser(tokens)
    program = parser.parse()
    semantic_errors = SemanticAnalyzer().analyze(program)
    return program, list(parser.errors) + list(semantic_errors)


def main() -> None:
    args = parse_args()
    use_color = args.color == "always" or (args.color == "auto" and sys.stdout.isatty())
    source = sys.stdin.read()

    if args.tokens:
        tokens, lexer_errors = Lexer(source).tokenize()
        if lexer_errors:
            print_diagnostics(lexer_errors, use_color)
            sys.exit(1)
        from src.lexer import print_pretty_table

        print_pretty_table(tokens, use_color)
        return

    program, errors = compile_source(source)
    if errors:
        print_diagnostics(errors, use_color)
        sys.exit(1)

    if args.emit_ir:
        try:
            from src.codegen import CodeGenError, IRGenerator

            print(IRGenerator(program, builtin_style=args.builtin_style).generate(), end="")
        except CodeGenError as exc:
            print_diagnostics([f"Code generation error: {exc}"], use_color)
            sys.exit(1)
        return

    print_diagnostics([], use_color)


if __name__ == "__main__":
    main()
