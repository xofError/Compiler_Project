import unittest

from src.ast_nodes import (
    Assign,
    BinaryExpr,
    CallExpr,
    FunctionDecl,
    Literal,
    Param,
    Program,
    ReturnStmt,
    VarDecl,
    Variable,
)
from src.lexer import Token
from src.semantic import SemanticAnalyzer


def tok(value="x", token_type="IDENT", line=1, column=1):
    return Token(line, column, token_type, value)


def lit(value, type_name, line=1, column=1):
    return Literal(value, type_name, tok(str(value), "NUMBER", line, column))


def var(name, line=1, column=1):
    return Variable(name, tok(name, "IDENT", line, column))


def param(name, type_name, line=1, column=1):
    return Param(name, type_name, tok(name, "IDENT", line, column), tok(type_name, type_name.upper(), line, column + 2))


def fn(name, return_type="null", params=None, body=None, line=1, column=1):
    return FunctionDecl(
        name,
        return_type,
        params or [],
        body or [],
        tok(name, "IDENT", line, column),
        tok(return_type, return_type.upper(), line, column + 1),
    )


def analyze(program):
    return SemanticAnalyzer().analyze(program)


class SemanticAnalyzerTests(unittest.TestCase):
    def test_registers_function_signatures_before_body_analysis(self):
        program = Program([
            fn("main", "int", body=[ReturnStmt(CallExpr("later", [], tok("later", "IDENT", 2, 10)), tok("RETURN", "RETURN", 2, 3))]),
            fn("later", "int", body=[ReturnStmt(lit(1, "int"), tok("RETURN", "RETURN", 4, 3))]),
        ])

        self.assertEqual(analyze(program), [])

    def test_undefined_variable_is_ghost(self):
        program = Program([fn("main", "int", body=[ReturnStmt(var("x", 2, 10), tok("RETURN", "RETURN", 2, 3))])])

        errors = analyze(program)

        self.assertEqual(errors[0].code, "GHOST")
        self.assertIn("variable 'x' is not defined", errors[0].message)
        self.assertEqual((errors[0].line, errors[0].column), (2, 10))

    def test_uninitialized_variable_is_garbage(self):
        program = Program([
            fn("main", "int", body=[
                VarDecl("x", "int", None, tok("x", "IDENT", 2, 3), tok("int", "INT", 2, 8)),
                ReturnStmt(var("x", 3, 10), tok("RETURN", "RETURN", 3, 3)),
            ])
        ])

        errors = analyze(program)

        self.assertEqual(errors[0].code, "GARBAGE")
        self.assertIn("used before being assigned", errors[0].message)

    def test_wrong_function_call_arity(self):
        program = Program([
            fn("add", "int", params=[param("a", "int"), param("b", "int")], body=[ReturnStmt(var("a"), tok("RETURN", "RETURN"))]),
            fn("main", "int", body=[ReturnStmt(CallExpr("add", [lit(1, "int")], tok("add", "IDENT", 5, 10)), tok("RETURN", "RETURN", 5, 3))]),
        ])

        errors = analyze(program)

        self.assertEqual([error.code for error in errors], ["CALL_ARITY", "CALL_ARG_TYPE"])
        self.assertIn("expects 2 arguments but got 1", errors[0].message)
        self.assertIn("argument 'b' expected type 'int' but got 'null'", errors[1].message)

    def test_wrong_function_call_argument_type(self):
        program = Program([
            fn("use_bool", "int", params=[param("flag", "bool")], body=[ReturnStmt(lit(1, "int"), tok("RETURN", "RETURN"))]),
            fn("main", "int", body=[ReturnStmt(CallExpr("use_bool", [lit(1, "int", 5, 20)], tok("use_bool", "IDENT", 5, 10)), tok("RETURN", "RETURN", 5, 3))]),
        ])

        errors = analyze(program)

        self.assertEqual(errors[0].code, "CALL_ARG_TYPE")
        self.assertIn("argument 'flag' expected type 'bool' but got 'int'", errors[0].message)

    def test_assignment_type_mismatch(self):
        program = Program([
            fn("main", "null", body=[
                VarDecl("ok", "bool", None, tok("ok", "IDENT", 2, 3), tok("bool", "BOOL", 2, 9)),
                Assign(var("ok", 3, 3), lit(1, "int", 3, 8), tok("=", "ASSIGN", 3, 6)),
            ])
        ])

        errors = analyze(program)

        self.assertEqual(errors[0].code, "TYPE_MISMATCH")
        self.assertIn("variable 'ok' expected type 'bool' but got 'int'", errors[0].message)

    def test_wrong_return_type(self):
        program = Program([fn("main", "bool", body=[ReturnStmt(lit(1, "int", 2, 10), tok("RETURN", "RETURN", 2, 3))])])

        errors = analyze(program)

        self.assertEqual(errors[0].code, "RETURN_TYPE")
        self.assertIn("return value expected type 'bool' but got 'int'", errors[0].message)

    def test_invalid_type_annotation(self):
        program = Program([fn("main", "weird", body=[])])

        errors = analyze(program)

        self.assertEqual(errors[0].code, "INVALID_TYPE")
        self.assertIn("invalid type", errors[0].message)

    def test_duplicate_declarations_in_same_scope(self):
        program = Program([
            fn("main", "null", body=[
                VarDecl("x", "int", None, tok("x", "IDENT", 2, 3), tok("int", "INT", 2, 8)),
                VarDecl("x", "int", None, tok("x", "IDENT", 3, 3), tok("int", "INT", 3, 8)),
            ])
        ])

        errors = analyze(program)

        self.assertEqual(errors[0].code, "DUPLICATE_VARIABLE")

    def test_global_statements_are_rejected(self):
        program = Program([], statements=[
            VarDecl("x", "int", lit(1, "int", 1, 12), tok("x", "IDENT", 1, 1), tok("int", "INT", 1, 6))
        ])

        errors = analyze(program)

        self.assertEqual(errors[0].code, "GLOBAL_STATEMENT")
        self.assertIn("global statements are not allowed", errors[0].message)

    def test_binary_and_index_rules(self):
        program = Program([
            fn("main", "int", body=[
                VarDecl("v", "vector", Literal([1], "vector", tok("[", "LBRACKET", 2, 10)), tok("v", "IDENT", 2, 3), tok("vector", "VECTOR", 2, 8)),
                ReturnStmt(BinaryExpr(var("v", 3, 10), tok("+", "PLUS", 3, 12), lit(1, "int", 3, 14), tok("+", "PLUS", 3, 12)), tok("RETURN", "RETURN", 3, 3)),
            ])
        ])

        errors = analyze(program)

        self.assertEqual(errors[0].code, "TYPE_MISMATCH")
        self.assertIn("left operand expected type 'int' but got 'vector'", errors[0].message)


if __name__ == "__main__":
    unittest.main()
