# TesLang Compiler

Python implementation of the TesLang compiler front-end.

## Current Pipeline

1. `src/lexer.py`
   - Reads TesLang source text.
   - Removes nested `</ ... />` comments.
   - Emits tokens with `Line | Column | Token | Value`.

2. `src/ast_nodes.py`
   - Defines the AST dataclasses shared by parser, semantic analysis, and later codegen.

3. `src/parser.py`
   - Parses lexer tokens with a recursive-descent parser.
   - Uses precedence methods for expressions, from assignment down to primary expressions.

4. `src/semantic.py`
   - Runs semantic analysis on the AST.
   - Uses a two-pass function strategy:
     - Pass 1 registers function signatures.
     - Pass 2 checks function bodies.
   - Checks Ghost, Garbage, duplicate declarations, type mismatches, return types, and function calls.

5. `src/compiler.py`
   - Chains lexer, parser, and semantic analyzer.
   - Provides the command-line entry point.

6. `src/diagnostics.py`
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

## Compile And Run A `.tes` Program

Run all commands from the repository root.

### 1. Check the source for syntax and semantic errors

Replace `samples/main.tes` with your own `.tes` file:

```bash
python3 -m src.compiler --color never < samples/main.tes
```

If the program is valid, this prints:

```text
No syntax or semantic errors found.
```

### 2. Compile TesLang to TSVM IR

Write the generated TSVM program to a file:

```bash
python3 -m src.compiler --emit-ir --color never < samples/main.tes > program.tsvm
```

### 3. Build the TSVM runner

You only need to do this once, or after changing files in `tsvm-master/`:

```bash
make -C tsvm-master
```

### 4. Run the compiled program

```bash
./tsvm-master/tsvm program.tsvm
```

For a program that reads input with `scan()`, redirect input like this:

```bash
./tsvm-master/tsvm program.tsvm < input.txt
```

To save output:

```bash
./tsvm-master/tsvm program.tsvm > output.txt
```

### One-command example

Compile and run a `.tes` file:

```bash
python3 -m src.compiler --emit-ir --color never < samples/main.tes > program.tsvm
make -C tsvm-master
./tsvm-master/tsvm program.tsvm
```

## Other Useful Commands

Tokenize only:

```bash
python3 -m src.lexer --format plain < samples/lexer1.tes
```

Show tokens through the compiler entry point:

```bash
python3 -m src.compiler --tokens --color never < samples/lexer1.tes
```

## How To Chain The Compiler Manually

Use this sequence if you want to call the phases from Python code:

```python
from src.lexer import Lexer
from src.parser import Parser
from src.semantic import SemanticAnalyzer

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

The CLI does the same chain in `src/compiler.py`:

```text
source code
  -> Lexer(source).tokenize()
  -> Parser(tokens).parse()
  -> SemanticAnalyzer().analyze(program)
  -> success message or diagnostics
```

Run tests:

```bash
python3 -m unittest discover -s tests -v
```

Syntax-check Python files:

```bash
python3 -m py_compile src/lexer.py src/ast_nodes.py src/parser.py src/compiler.py src/semantic.py src/diagnostics.py tests/test_lexer.py tests/test_semantic.py
```

## File Responsibilities

- `src/lexer.py`: tokenization only.
- `src/ast_nodes.py`: AST dataclasses.
- `src/parser.py`: recursive-descent parser.
- `src/compiler.py`: CLI pipeline.
- `src/semantic.py`: symbol table, scope handling, semantic checks.
- `src/diagnostics.py`: reusable diagnostic format.
- `tests/test_lexer.py`: lexer regression tests.
- `tests/test_semantic.py`: semantic analyzer tests.

## Next Suggested Step

Add `src/codegen.py` after semantic checks are stable, then call it from `src/compiler.py --emit-ir`.
