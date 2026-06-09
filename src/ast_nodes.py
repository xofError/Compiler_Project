from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from src.lexer import Token


@dataclass
class Program:
    functions: List["FunctionDecl"]
    statements: List["Stmt"] = field(default_factory=list)


@dataclass
class Param:
    name: str
    type_name: str
    token: Token
    type_token: Token


class Stmt:
    token: Token


@dataclass
class FunctionDecl(Stmt):
    name: str
    return_type: str
    params: List[Param]
    body: List[Stmt]
    token: Token
    type_token: Token
    nested: bool = False


@dataclass
class VarDecl(Stmt):
    name: str
    type_name: str
    initializer: Optional["Expr"]
    token: Token
    type_token: Token


@dataclass
class Assign(Stmt):
    target: "Expr"
    value: "Expr"
    token: Token


@dataclass
class ReturnStmt(Stmt):
    value: Optional["Expr"]
    token: Token


@dataclass
class IfStmt(Stmt):
    condition: "Expr"
    then_body: List[Stmt]
    else_body: List[Stmt]
    token: Token


@dataclass
class WhileStmt(Stmt):
    condition: "Expr"
    body: List[Stmt]
    token: Token


@dataclass
class DoWhileStmt(Stmt):
    body: List[Stmt]
    condition: "Expr"
    token: Token


@dataclass
class ForStmt(Stmt):
    var_name: str
    var_token: Token
    start: "Expr"
    end: "Expr"
    body: List[Stmt]
    token: Token


@dataclass
class BlockStmt(Stmt):
    body: List[Stmt]
    token: Token


@dataclass
class ExprStmt(Stmt):
    expression: "Expr"
    token: Token


class Expr:
    token: Token


@dataclass
class Literal(Expr):
    value: object
    literal_type: str
    token: Token


@dataclass
class Variable(Expr):
    name: str
    token: Token


@dataclass
class ArrayAccess(Expr):
    array: Expr
    index: Expr
    token: Token


@dataclass
class CallExpr(Expr):
    callee: str
    args: List[Expr]
    token: Token


@dataclass
class VectorLiteral(Expr):
    elements: List[Expr]
    token: Token


@dataclass
class UnaryExpr(Expr):
    operator: Token
    right: Expr
    token: Token


@dataclass
class BinaryExpr(Expr):
    left: Expr
    operator: Token
    right: Expr
    token: Token


@dataclass
class TernaryExpr(Expr):
    condition: Expr
    then_expr: Expr
    else_expr: Expr
    token: Token


@dataclass
class AssignExpr(Expr):
    target: Expr
    value: Expr
    token: Token


@dataclass
class ErrorExpr(Expr):
    token: Token

