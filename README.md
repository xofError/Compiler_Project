# TesLang Compiler

Python implementation of the TesLang compiler front-end.

## Current Pipeline

1. `lexer.py`
   - Reads TesLang source text.
   - Removes nested `</ ... />` comments.
   - Emits tokens with `Line | Column | Token | Value`.

2. `ast_nodes.py`
   - Defines the AST dataclasses shared by parser, semantic analysis, and later codegen.

3. `parser.py`
   - Parses lexer tokens with a recursive-descent parser.
   - Uses precedence methods for expressions, from assignment down to primary expressions.

4. `semantic.py`
   - Runs semantic analysis on the AST.
   - Uses a two-pass function strategy:
     - Pass 1 registers function signatures.
     - Pass 2 checks function bodies.
   - Checks Ghost, Garbage, duplicate declarations, type mismatches, return types, and function calls.

5. `compiler.py`
   - Chains lexer, parser, and semantic analyzer.
   - Provides the command-line entry point.

6. `diagnostics.py`
   - Provides structured diagnostics with `phase`, `code`, `line`, `column`, and `message`.

## Important Language Decisions

- The lexer does not create separate `[[` or `]]` tokens.
  - `[[ expr ]]` is parsed as two `LBRACKET` tokens and two `RBRACKET` tokens.
  - This keeps `arr[[1,2]]` valid as adjacent bracket tokens.
- The lexer treats `<` and `>` as ordinary `LT` and `GT` tokens.
  - The parser decides whether they are function return-type delimiters or comparison operators.
- TesLang is case-sensitive.
  - `IF` is a keyword.
  - `if` is an identifier.
- There are no global variables.
  - Top-level statements are rejected by semantic analysis.
  - Put executable code inside functions.

## Run

Tokenize only:

```bash
python3 lexer.py --format plain < samples/lexer1.tes
```

Parse and semantically check:

```bash
python3 compiler.py --color never < samples/lexer1.tes
```

Show tokens through the compiler entry point:

```bash
python3 compiler.py --tokens --color never < samples/lexer1.tes
```

## How To Chain The Compiler Manually

Use this sequence if you want to call the phases from Python code:

```python
from lexer import Lexer
from parser import Parser
from semantic import SemanticAnalyzer

source = """
funk <int> main() {
  RETURN 1;
}
"""

tokens, lexer_errors = Lexer(source).tokenize()
if lexer_errors:
    print(lexer_errors)
    raise SystemExit(1)

parser = Parser(tokens)
program = parser.parse()
if parser.errors:
    print(parser.errors)
    raise SystemExit(1)

semantic_errors = SemanticAnalyzer().analyze(program)
if semantic_errors:
    print(semantic_errors)
    raise SystemExit(1)

print("No syntax or semantic errors found.")
```

The CLI does the same chain in `compiler.py`:

```text
source code
  -> Lexer(source).tokenize()
  -> Parser(tokens).parse()
  -> SemanticAnalyzer().analyze(program)
  -> success message or diagnostics
```

Run tests:

```bash
python3 -m unittest -v test_lexer.py test_semantic.py
```

Syntax-check Python files:

```bash
python3 -m py_compile lexer.py ast_nodes.py parser.py compiler.py semantic.py diagnostics.py test_lexer.py test_semantic.py
```

## File Responsibilities

- `lexer.py`: tokenization only.
- `ast_nodes.py`: AST dataclasses.
- `parser.py`: recursive-descent parser.
- `compiler.py`: CLI pipeline.
- `semantic.py`: symbol table, scope handling, semantic checks.
- `diagnostics.py`: reusable diagnostic format.
- `test_lexer.py`: lexer regression tests.
- `test_semantic.py`: semantic analyzer tests.

## Next Suggested Step

Add `codegen.py` after semantic checks are stable, then call it from `compiler.py --emit-ir`.
