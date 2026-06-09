from src.lexer import Lexer
from src.parser import Parser
from src.semantic import SemanticAnalyzer

source = """
funk <int> find(A as vector, n as int)
 {
 k :: int;
 j :: int;

 for (i = 0 to length(A))
 begin
 if [[ n == k ]]
 begin
 return j;
 endif
 j = x + 1;
 endfor
 return -1;
 }
 funk <null> main()
 {
 A :: int;
 a :: int;
 A = list(3);
 A[0] = 1;
 A[1] = 2;
 A[2] = 3;
 print(find(A, a));
 print(find(A));
 print(find(a, A));
 return A;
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
