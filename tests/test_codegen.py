import textwrap
import unittest

from src.codegen import IRGenerator
from src.compiler import compile_source


def generate_ir(source: str) -> str:
    program, errors = compile_source(textwrap.dedent(source).strip() + "\n")
    if errors:
        raise AssertionError(errors)
    return IRGenerator(program).generate()


class CodeGenTests(unittest.TestCase):
    def test_function_call_uses_tsvm_return_convention(self):
        source = """
        funk <int> add(a as int, b as int) {
          return a + b;
        }
        funk <null> main() {
          print(add(1, 2));
        }
        """

        self.assertEqual(
            generate_ir(source),
            textwrap.dedent(
                """\
                proc add
                  # return value => r0
                  # a => r0
                  # b => r1
                  add r2, r0, r1
                  mov r0, r2
                  ret

                proc main
                  # return value => r0
                  mov r1, 1
                  mov r2, 2
                  mov r3, r1
                  call add, r3, r2
                  call iput, r3
                  mov r4, 0
                  mov r0, 0
                  ret
                """
            ),
        )

    def test_vector_builtins_and_indexing(self):
        source = """
        funk <null> main() {
          A :: vector;
          A = list(2);
          A[0] = 4;
          A[1] = 5;
          print(length(A));
          print(A[1]);
        }
        """

        self.assertEqual(
            generate_ir(source),
            textwrap.dedent(
                """\
                proc main
                  # return value => r0
                  # A => r1
                  mov r2, 2
                  mov r3, 1
                  add r4, r2, r3
                  mov r5, 8
                  mul r6, r4, r5
                  call mem, r6
                  st r2, r6
                  mov r1, r6
                  mov r7, 0
                  mov r8, 1
                  add r9, r7, r8
                  mov r10, 8
                  mul r11, r9, r10
                  add r12, r1, r11
                  mov r13, 4
                  st r13, r12
                  mov r14, 1
                  mov r15, 1
                  add r16, r14, r15
                  mov r17, 8
                  mul r18, r16, r17
                  add r19, r1, r18
                  mov r20, 5
                  st r20, r19
                  ld r21, r1
                  call iput, r21
                  mov r22, 0
                  mov r23, 1
                  mov r24, 1
                  add r25, r23, r24
                  mov r26, 8
                  mul r27, r25, r26
                  add r28, r1, r27
                  ld r29, r28
                  call iput, r29
                  mov r30, 0
                  mov r0, 0
                  ret
                """
            ),
        )


if __name__ == "__main__":
    unittest.main()
