# TSVM Instruction Map

This compiler emits the TSVM IR accepted by `tsvm-master/tsvm.c`.

| TesLang construct | TSVM instruction(s) | Notes |
| --- | --- | --- |
| Integer/bool/null literal | `mov` | `true`/`false` become `1`/`0`; `null` becomes `0`. |
| Variable or parameter | register reference | Parameters map to `r0`, `r1`, ... by call order. |
| Assignment | `mov`, `st` | Scalar assignments use `mov`; vector element writes use `st`. |
| Arithmetic | `add`, `sub`, `mul`, `div` | Generated from `+`, `-`, `*`, `/`. |
| Comparison | `cmp<`, `cmp>`, `cmp<=`, `cmp>=`, `cmp=` | `!=` is generated as equality followed by zero comparison. |
| Boolean operators | `mul`, `add`, `cmp>` | `&&` multiplies truth values; `||` compares sum with zero. |
| If/while/for | `jz`, `jnz`, `jmp`, labels | Labels are generated with short `L<number>_<kind>` names. |
| Return | `mov r0, <value>`, `ret` | `r0` is TSVM's return register. |
| Function call | `call <proc>, <dst>, ...` | First argument shares the destination register because TSVM copies return value to the first call operand. |
| `print(x)` | `call iput, <x>` | With `--builtin-style pdf`, emits `call log, <x>`. |
| `scan()` | `call iget, <dst>` | With `--builtin-style pdf`, emits `call read, <dst>`. |
| `list(n)` | `call mem`, `st` | Allocates `(n + 1) * 8` bytes and stores length in slot `0`. |
| `length(v)` | `ld` | Reads vector slot `0`. |
| `v[i]` | `add`, `mul`, `ld`/`st` | Element `i` is stored at `base + (i + 1) * 8`. |

Unsupported TSVM-facing values such as strings raise `CodeGenError` after semantic analysis succeeds.
