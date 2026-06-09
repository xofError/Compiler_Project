from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional, Sequence

from src.diagnostics import Diagnostic


class Type(str, Enum):
    INT = "int"
    VECTOR = "vector"
    STR = "str"
    MSTR = "mstr"
    BOOL = "bool"
    NULL = "null"
    ERROR = "error"
    UNKNOWN = "unknown"


TYPE_ALIASES = {
    "string": Type.STR,
    "str": Type.STR,
    "boolean": Type.BOOL,
    "bool": Type.BOOL,
    "void": Type.NULL,
    "null": Type.NULL,
    "int": Type.INT,
    "vector": Type.VECTOR,
    "mstr": Type.MSTR,
}

VALID_SOURCE_TYPES = {Type.INT, Type.VECTOR, Type.STR, Type.MSTR, Type.BOOL, Type.NULL}


class SymbolKind(str, Enum):
    FUNCTION = "FUNCTION"
    VARIABLE = "VARIABLE"
    PARAM = "PARAM"


@dataclass
class Symbol:
    name: str
    kind: SymbolKind
    type: Type
    params: list[Type] = field(default_factory=list)
    param_names: list[str] = field(default_factory=list)
    return_type: Type = Type.NULL
    initialized: bool = False
    decl_line: int = 0
    decl_col: int = 0
    node: Any = None

    @classmethod
    def function(cls, name: str, return_type: Type, params: list[Type], param_names: list[str], line: int, col: int, node: Any) -> "Symbol":
        return cls(name, SymbolKind.FUNCTION, return_type, params, param_names, return_type, True, line, col, node)

    @classmethod
    def variable(cls, name: str, type_: Type, initialized: bool, line: int, col: int, node: Any = None) -> "Symbol":
        return cls(name, SymbolKind.VARIABLE, type_, initialized=initialized, decl_line=line, decl_col=col, node=node)

    @classmethod
    def param(cls, name: str, type_: Type, line: int, col: int, node: Any = None) -> "Symbol":
        return cls(name, SymbolKind.PARAM, type_, initialized=True, decl_line=line, decl_col=col, node=node)


@dataclass
class Scope:
    parent: Optional["Scope"] = None
    symbols: dict[str, Symbol] = field(default_factory=dict)

    def define(self, symbol: Symbol) -> bool:
        if symbol.name in self.symbols:
            return False
        self.symbols[symbol.name] = symbol
        return True

    def resolve(self, name: str) -> Optional[Symbol]:
        scope: Optional[Scope] = self
        while scope is not None:
            symbol = scope.symbols.get(name)
            if symbol is not None:
                return symbol
            scope = scope.parent
        return None

    def resolve_local(self, name: str) -> Optional[Symbol]:
        return self.symbols.get(name)


class SemanticError(Diagnostic):
    pass


class SemanticAnalyzer:
    def __init__(self) -> None:
        self.global_scope = Scope()
        self.current_scope = self.global_scope
        self.current_function: Optional[Symbol] = None
        self.errors: list[SemanticError] = []

    def analyze(self, program: Any) -> list[SemanticError]:
        self.global_scope = Scope()
        self.current_scope = self.global_scope
        self.current_function = None
        self.errors = []

        for fn in getattr(program, "functions", []):
            self.register_function_signature(fn, self.global_scope)

        for fn in getattr(program, "functions", []):
            self.visit_function_decl(fn)

        for stmt in getattr(program, "statements", []):
            self.report(getattr(stmt, "token", None), "GLOBAL_STATEMENT", "global statements are not allowed; put code inside a function")

        return self.errors

    def register_function_signature(self, fn: Any, scope: Scope) -> None:
        return_type_value = getattr(fn, "return_type", None)
        return_type = self.read_type(return_type_value)
        self.check_valid_type(return_type, getattr(fn, "type_token", getattr(fn, "token", None)), f"function '{fn.name}'", return_type_value)

        param_types: list[Type] = []
        param_names: list[str] = []
        for param in getattr(fn, "params", []):
            param_type_value = getattr(param, "type_name", getattr(param, "type", None))
            param_type = self.read_type(param_type_value)
            self.check_valid_type(param_type, getattr(param, "type_token", getattr(param, "token", None)), f"parameter '{param.name}'", param_type_value)
            param_types.append(param_type)
            param_names.append(param.name)

        token = getattr(fn, "token", None)
        symbol = Symbol.function(fn.name, return_type, param_types, param_names, self.line(token), self.column(token), fn)
        if not scope.define(symbol):
            self.report(token, "DUPLICATE_FUNCTION", f"function '{fn.name}' already defined")

    def visit_function_decl(self, fn: Any) -> None:
        fn_symbol = self.global_scope.resolve(fn.name)
        if fn_symbol is None or fn_symbol.kind != SymbolKind.FUNCTION:
            return

        previous_function = self.current_function
        previous_scope = self.current_scope
        self.current_function = fn_symbol
        self.current_scope = Scope(parent=self.global_scope)

        for param in getattr(fn, "params", []):
            param_type = self.read_type(getattr(param, "type_name", getattr(param, "type", None)))
            token = getattr(param, "token", None)
            if not self.current_scope.define(Symbol.param(param.name, param_type, self.line(token), self.column(token), param)):
                self.report(token, "DUPLICATE_PARAM", f"duplicate parameter '{param.name}'")

        for stmt in getattr(fn, "body", []):
            self.visit_stmt(stmt)

        self.current_scope = previous_scope
        self.current_function = previous_function

    def visit_stmt(self, stmt: Any) -> None:
        name = stmt.__class__.__name__
        if name == "FunctionDecl":
            self.register_function_signature(stmt, self.current_scope)
            return
        if name == "VarDecl":
            self.visit_var_decl(stmt)
            return
        if name == "Assign":
            self.visit_assign(stmt)
            return
        if name == "ReturnStmt":
            self.visit_return(stmt)
            return
        if name == "ExprStmt":
            self.infer_type(stmt.expression)
            return
        if name == "IfStmt":
            self.visit_if(stmt)
            return
        if name in {"WhileStmt", "DoWhileStmt"}:
            self.visit_while(stmt)
            return
        if name == "ForStmt":
            self.visit_for(stmt)
            return
        if name == "BlockStmt":
            self.with_scope(lambda: [self.visit_stmt(child) for child in stmt.body])
            return
    def visit_var_decl(self, stmt: Any) -> None:
        declared_type_value = getattr(stmt, "type_name", getattr(stmt, "type", None))
        declared_type = self.read_type(declared_type_value)
        self.check_valid_type(declared_type, getattr(stmt, "type_token", getattr(stmt, "token", None)), f"variable '{stmt.name}'", declared_type_value)
        initialized = False
        initializer = getattr(stmt, "initializer", None)
        if initializer is not None:
            actual_type = self.infer_type(initializer)
            self.check_type_match(declared_type, actual_type, getattr(stmt, "token", None), f"variable '{stmt.name}'")
            initialized = True
        token = getattr(stmt, "token", None)
        if not self.current_scope.define(Symbol.variable(stmt.name, declared_type, initialized, self.line(token), self.column(token), stmt)):
            self.report(token, "DUPLICATE_VARIABLE", f"variable '{stmt.name}' already defined in this scope")

    def visit_assign(self, stmt: Any) -> None:
        self.assign_to_target(stmt.target, self.infer_type(stmt.value), getattr(stmt, "token", None))

    def visit_return(self, stmt: Any) -> None:
        expected = self.current_function.return_type if self.current_function is not None else Type.NULL
        actual = Type.NULL if getattr(stmt, "value", None) is None else self.infer_type(stmt.value)
        self.check_type_match(expected, actual, getattr(stmt, "token", None), "return value", code="RETURN_TYPE")

    def visit_if(self, stmt: Any) -> None:
        self.require_bool_or_int(self.infer_type(stmt.condition), getattr(stmt, "token", None), "if condition")
        self.with_scope(lambda: [self.visit_stmt(child) for child in stmt.then_body])
        self.with_scope(lambda: [self.visit_stmt(child) for child in getattr(stmt, "else_body", [])])

    def visit_while(self, stmt: Any) -> None:
        condition = getattr(stmt, "condition", None)
        if condition is not None:
            self.require_bool_or_int(self.infer_type(condition), getattr(stmt, "token", None), "loop condition")
        self.with_scope(lambda: [self.visit_stmt(child) for child in stmt.body])

    def visit_for(self, stmt: Any) -> None:
        self.check_type_match(Type.INT, self.infer_type(stmt.start), getattr(stmt, "token", None), "for start", code="TYPE_MISMATCH")
        self.check_type_match(Type.INT, self.infer_type(stmt.end), getattr(stmt, "token", None), "for end", code="TYPE_MISMATCH")

        def body() -> None:
            token = getattr(stmt, "var_token", getattr(stmt, "token", None))
            self.current_scope.define(Symbol.variable(stmt.var_name, Type.INT, True, self.line(token), self.column(token), stmt))
            for child in stmt.body:
                self.visit_stmt(child)

        self.with_scope(body)

    def infer_type(self, expr: Any) -> Type:
        name = expr.__class__.__name__
        if name == "Literal":
            return self.read_type(getattr(expr, "literal_type", None))
        if name == "Variable":
            return self.infer_identifier(expr.name, getattr(expr, "token", None))
        if name == "CallExpr":
            return self.infer_call(expr)
        if name == "ArrayAccess":
            return self.infer_index(expr)
        if name == "VectorLiteral":
            for element in expr.elements:
                self.check_type_match(Type.INT, self.infer_type(element), getattr(element, "token", None), "vector element")
            return Type.VECTOR
        if name == "UnaryExpr":
            return self.infer_unary(expr)
        if name == "BinaryExpr":
            return self.infer_binary(expr)
        if name == "TernaryExpr":
            self.require_bool_or_int(self.infer_type(expr.condition), getattr(expr, "token", None), "ternary condition")
            then_type = self.infer_type(expr.then_expr)
            else_type = self.infer_type(expr.else_expr)
            self.check_type_match(then_type, else_type, getattr(expr, "token", None), "ternary branches")
            return then_type
        if name == "AssignExpr":
            value_type = self.infer_type(expr.value)
            self.assign_to_target(expr.target, value_type, getattr(expr, "token", None))
            return value_type
        return Type.UNKNOWN

    def infer_identifier(self, name: str, token: Any) -> Type:
        symbol = self.current_scope.resolve(name)
        if symbol is None:
            self.report(token, "GHOST", f"variable '{name}' is not defined")
            return Type.ERROR
        if symbol.kind == SymbolKind.FUNCTION:
            self.report(token, "TYPE_MISMATCH", f"function '{name}' cannot be used as a variable")
            return Type.ERROR
        if not symbol.initialized:
            self.report(token, "GARBAGE", f"variable '{name}' is used before being assigned")
            return Type.ERROR
        return symbol.type

    def infer_call(self, expr: Any) -> Type:
        if expr.callee in {"list", "length", "print"}:
            return self.infer_builtin_call(expr)

        symbol = self.global_scope.resolve(expr.callee) or self.current_scope.resolve(expr.callee)
        if symbol is None or symbol.kind != SymbolKind.FUNCTION:
            self.report(getattr(expr, "token", None), "GHOST_FUNCTION", f"function '{expr.callee}' is not defined")
            for arg in expr.args:
                self.infer_type(arg)
            return Type.ERROR

        arg_types = [self.infer_type(arg) for arg in expr.args]
        if len(arg_types) != len(symbol.params):
            self.report(getattr(expr, "token", None), "CALL_ARITY", f"function '{expr.callee}' expects {len(symbol.params)} arguments but got {len(arg_types)}")
        for index, (actual, expected) in enumerate(zip(arg_types, symbol.params)):
            self.check_call_argument_type(expr.callee, symbol.param_names[index], expected, actual, getattr(expr.args[index], "token", None))
        if len(arg_types) < len(symbol.params):
            for index in range(len(arg_types), len(symbol.params)):
                self.check_call_argument_type(expr.callee, symbol.param_names[index], symbol.params[index], Type.NULL, getattr(expr, "token", None))
        return symbol.return_type

    def infer_builtin_call(self, expr: Any) -> Type:
        arg_types = [self.infer_type(arg) for arg in expr.args]
        token = getattr(expr, "token", None)
        if expr.callee == "list":
            if len(arg_types) != 1:
                self.report(token, "CALL_ARITY", f"function 'list' expects 1 arguments but got {len(arg_types)}")
            elif arg_types[0] not in {Type.INT, Type.ERROR, Type.UNKNOWN}:
                self.check_call_argument_type("list", "size", Type.INT, arg_types[0], getattr(expr.args[0], "token", None))
            return Type.VECTOR
        if expr.callee == "length":
            if len(arg_types) != 1:
                self.report(token, "CALL_ARITY", f"function 'length' expects 1 arguments but got {len(arg_types)}")
            elif arg_types[0] not in {Type.VECTOR, Type.ERROR, Type.UNKNOWN}:
                self.check_call_argument_type("length", "value", Type.VECTOR, arg_types[0], getattr(expr.args[0], "token", None))
            return Type.INT
        if len(arg_types) != 1:
            self.report(token, "CALL_ARITY", f"function 'print' expects 1 arguments but got {len(arg_types)}")
        return Type.NULL

    def infer_index(self, expr: Any) -> Type:
        array_type = self.infer_type(expr.array)
        index_type = self.infer_type(expr.index)
        self.check_type_match(Type.VECTOR, array_type, getattr(expr, "token", None), "indexed value")
        self.check_type_match(Type.INT, index_type, getattr(expr.index, "token", None), "vector index")
        return Type.INT

    def infer_unary(self, expr: Any) -> Type:
        right_type = self.infer_type(expr.right)
        op = expr.operator.type
        if op in {"PLUS", "MINUS"}:
            self.check_type_match(Type.INT, right_type, expr.operator, f"operator '{expr.operator.value}'")
            return Type.INT
        if op == "NOT":
            self.require_bool_or_int(right_type, expr.operator, "operator '!'")
            return Type.BOOL
        return Type.UNKNOWN

    def infer_binary(self, expr: Any) -> Type:
        left_type = self.infer_type(expr.left)
        right_type = self.infer_type(expr.right)
        op = expr.operator.type
        if op in {"PLUS", "MINUS", "STAR", "SLASH"}:
            self.check_type_match(Type.INT, left_type, expr.operator, "left operand")
            self.check_type_match(Type.INT, right_type, expr.operator, "right operand")
            return Type.INT
        if op in {"LT", "GT", "LE", "GE"}:
            self.check_type_match(Type.INT, left_type, expr.operator, "left operand")
            self.check_type_match(Type.INT, right_type, expr.operator, "right operand")
            return Type.BOOL
        if op in {"EQ", "NE"}:
            self.check_type_match(left_type, right_type, expr.operator, "comparison operands")
            return Type.BOOL
        if op in {"AND", "OR"}:
            self.check_type_match(Type.BOOL, left_type, expr.operator, "left operand")
            self.check_type_match(Type.BOOL, right_type, expr.operator, "right operand")
            return Type.BOOL
        return Type.UNKNOWN

    def assign_to_target(self, target: Any, value_type: Type, token: Any) -> None:
        if target.__class__.__name__ == "Variable":
            symbol = self.current_scope.resolve(target.name)
            if symbol is None:
                self.report(getattr(target, "token", token), "GHOST", f"variable '{target.name}' is not defined")
                return
            self.check_type_match(symbol.type, value_type, token, f"variable '{target.name}'")
            symbol.initialized = True
            return
        if target.__class__.__name__ == "ArrayAccess":
            self.check_type_match(Type.INT, value_type, token, "vector element")
            self.infer_index(target)
            return
        self.report(token, "INVALID_ASSIGNMENT", "invalid assignment target")

    def check_type_match(self, expected: Type, actual: Type, token: Any, context: str, code: str = "TYPE_MISMATCH") -> None:
        if expected in {Type.ERROR, Type.UNKNOWN} or actual in {Type.ERROR, Type.UNKNOWN}:
            return
        if expected != actual:
            message = f"{context} expected type '{expected.value}' but got '{actual.value}'"
            if context.startswith("variable "):
                message += f"; {context} expected to be of type '{actual.value}' but it is '{expected.value}' instead"
            self.report(token, code, message)

    def check_call_argument_type(self, function_name: str, param_name: str, expected: Type, actual: Type, token: Any) -> None:
        if expected in {Type.ERROR, Type.UNKNOWN} or actual in {Type.ERROR, Type.UNKNOWN}:
            return
        if expected != actual:
            self.report(token, "CALL_ARG_TYPE", f"argument '{param_name}' expected type '{expected.value}' but got '{actual.value}'; function '{function_name}' expected '{param_name}' to be of type '{expected.value}', but got '{actual.value}' instead")

    def require_bool_or_int(self, actual: Type, token: Any, context: str) -> None:
        if actual not in {Type.BOOL, Type.INT, Type.ERROR, Type.UNKNOWN}:
            self.report(token, "TYPE_MISMATCH", f"{context} expected type 'bool' but got '{actual.value}'")

    def check_valid_type(self, type_: Type, token: Any, context: str, raw_value: Any = None) -> None:
        if type_ not in VALID_SOURCE_TYPES and type_ != Type.ERROR:
            valid = "', '".join(type_.value for type_ in sorted(VALID_SOURCE_TYPES, key=lambda item: item.value))
            display_type = str(raw_value) if raw_value is not None else type_.value
            self.report(token, "INVALID_TYPE", f"{context} has invalid type '{display_type}'. types must be one of the following '{valid}'")

    def with_scope(self, callback: Any) -> None:
        previous = self.current_scope
        self.current_scope = Scope(parent=previous)
        callback()
        self.current_scope = previous

    def read_type(self, value: Any) -> Type:
        if isinstance(value, Type):
            return value
        if value is None:
            return Type.UNKNOWN
        return TYPE_ALIASES.get(str(value), Type.UNKNOWN)

    def line(self, token: Any) -> int:
        return int(getattr(token, "line", 0) or 0)

    def column(self, token: Any) -> int:
        return int(getattr(token, "column", getattr(token, "col", 0)) or 0)

    def report(self, token: Any, code: str, message: str) -> None:
        if self.current_function is not None:
            message = f"function '{self.current_function.name}': {message}"
        self.errors.append(SemanticError("semantic", code, self.line(token), self.column(token), message))
