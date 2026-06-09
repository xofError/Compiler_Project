from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

from src.ast_nodes import (
    ArrayAccess,
    Assign,
    AssignExpr,
    BinaryExpr,
    BlockStmt,
    CallExpr,
    DoWhileStmt,
    ErrorExpr,
    Expr,
    ExprStmt,
    ForStmt,
    FunctionDecl,
    IfStmt,
    Literal,
    Param,
    Program,
    ReturnStmt,
    Stmt,
    TernaryExpr,
    UnaryExpr,
    VarDecl,
    Variable,
    VectorLiteral,
    WhileStmt,
)
from src.lexer import Token

EOF_TOKEN = "EOF"


def normalize_type(type_name: str) -> str:
    """Convert accepted aliases to the canonical names used in the AST."""
    if type_name in {"string"}:
        return "str"
    if type_name in {"boolean"}:
        return "bool"
    if type_name in {"void"}:
        return "null"
    return type_name


class Parser:
    """Recursive-descent parser with precedence-based expression methods.

    Each method consumes tokens and returns AST nodes.  Statement parsing follows
    the BNF directly; expression parsing is split by precedence from assignment
    down to primary expressions.
    """

    def __init__(self, tokens: Sequence[Token]):
        last = tokens[-1] if tokens else Token(1, 1, EOF_TOKEN, "")
        self.tokens = list(tokens) + [Token(last.line, last.column + len(last.value), EOF_TOKEN, "")]
        self.current = 0
        self.errors: List[str] = []

    def parse(self) -> Program:
        functions: List[FunctionDecl] = []
        statements: List[Stmt] = []
        while not self.is_at_end():
            try:
                if self.match("FUNK"):
                    functions.append(self.function_decl(self.previous(), nested=False))
                else:
                    stmt = self.statement()
                    if stmt is not None:
                        statements.append(stmt)
            except ParsePanic:
                self.synchronize_statement()
        return Program(functions, statements)

    def function_decl(self, funk_token: Token, nested: bool = False) -> FunctionDecl:
        """Parse both block-body and short-arrow function declarations."""
        self.consume("LT", "expected '<' before function return type")
        return_type, type_token = self.parse_type("function return type")
        self.consume("GT", "expected '>' after function return type")
        name_token = self.consume("IDENT", "expected function name")
        self.consume("LPAREN", "expected '(' after function name")

        params: List[Param] = []
        if not self.check("RPAREN") and not self.is_at_end():
            while True:
                param_name = self.consume("IDENT", "expected parameter name")
                self.consume("AS", "expected 'as' after parameter name")
                param_type, param_type_token = self.parse_type("parameter type")
                params.append(Param(param_name.value, param_type, param_name, param_type_token))
                if not self.match("COMMA"):
                    break
        self.consume("RPAREN", "expected ')' after parameters")

        if self.match("LBRACE"):
            body = self.block_until({"RBRACE", EOF_TOKEN})
            self.consume("RBRACE", "expected '}' after function body")
            return FunctionDecl(name_token.value, return_type, params, body, name_token, type_token, nested)

        if self.match("ARROW"):
            self.match("RETURN")
            value = self.expression()
            self.consume("SEMI", "expected ';' after short function return expression")
            return FunctionDecl(name_token.value, return_type, params, [ReturnStmt(value, name_token)], name_token, type_token, nested)

        if self.match("RETURN"):
            value = self.expression()
            self.consume("SEMI", "expected ';' after short function return expression")
            return FunctionDecl(name_token.value, return_type, params, [ReturnStmt(value, name_token)], name_token, type_token, nested)

        self.error(self.peek(), "expected function body '{...}' or short return")
        raise ParsePanic()

    def parse_type(self, context: str) -> Tuple[str, Token]:
        """Parse a type token or keep an invalid identifier for semantic errors."""
        if self.match("INT", "STR", "VECTOR", "MSTR", "BOOL", "NULL"):
            token = self.previous()
            return normalize_type(token.value), token
        if self.match("IDENT"):
            token = self.previous()
            return normalize_type(token.value), token
        token = self.peek()
        self.error(token, f"expected {context}")
        if not self.is_at_end():
            self.advance()
        return "error", token

    def block_until(self, stop_types: set[str]) -> List[Stmt]:
        """Parse statements until one of the block-ending token types is reached."""
        statements: List[Stmt] = []
        while not self.is_at_end() and not self.check_any(stop_types):
            stmt = self.statement()
            if stmt is not None:
                statements.append(stmt)
        return statements

    def statement(self) -> Optional[Stmt]:
        """Parse one statement and recover locally on syntax errors."""
        try:
            if self.match("FUNK"):
                return self.function_decl(self.previous(), nested=True)
            if self.match("RETURN"):
                return self.return_statement(self.previous())
            if self.match("IF"):
                return self.if_statement(self.previous())
            if self.match("WHILE"):
                return self.while_statement(self.previous())
            if self.match("DO"):
                return self.do_while_statement(self.previous())
            if self.match("FOR"):
                return self.for_statement(self.previous())
            if self.match("BEGIN"):
                token = self.previous()
                body = self.block_until({"END", EOF_TOKEN})
                self.consume("END", "expected 'end' after block")
                return BlockStmt(body, token)
            if self.check("IDENT") and self.check_next("DCOLON"):
                return self.var_decl()
            expr = self.expression()
            token = expr.token
            self.consume("SEMI", "expected ';' after expression")
            if isinstance(expr, AssignExpr):
                return Assign(expr.target, expr.value, expr.token)
            return ExprStmt(expr, token)
        except ParsePanic:
            self.synchronize_statement()
            return None

    def var_decl(self) -> VarDecl:
        name_token = self.consume("IDENT", "expected variable name")
        self.consume("DCOLON", "expected '::' after variable name")
        type_name, type_token = self.parse_type("variable type")
        initializer = None
        if self.match("ASSIGN"):
            initializer = self.expression()
        self.consume("SEMI", "expected ';' after variable declaration")
        return VarDecl(name_token.value, type_name, initializer, name_token, type_token)

    def return_statement(self, token: Token) -> ReturnStmt:
        if self.check("SEMI"):
            self.advance()
            return ReturnStmt(None, token)
        value = self.expression()
        self.consume("SEMI", "expected ';' after return value")
        return ReturnStmt(value, token)

    def parse_bracketed_condition(self, keyword: str) -> Expr:
        """Parse TesLang [[ condition ]] syntax as two normal bracket tokens."""
        if self.match("LBRACKET"):
            self.consume("LBRACKET", f"expected second '[' in {keyword} condition")
            condition = self.expression()
            self.consume("RBRACKET", f"expected ']' after {keyword} condition")
            self.consume("RBRACKET", f"expected second ']' after {keyword} condition")
            return condition
        if self.match("LPAREN"):
            condition = self.expression()
            self.consume("RPAREN", f"expected ')' after {keyword} condition")
            return condition
        return self.expression()

    def if_statement(self, token: Token) -> IfStmt:
        condition = self.parse_bracketed_condition("if")
        self.consume("BEGIN", "expected 'begin' after if condition")
        then_body = self.block_until({"ELSE", "ENDIF", EOF_TOKEN})
        else_body: List[Stmt] = []
        if self.match("ELSE"):
            else_body = self.block_until({"ENDIF", EOF_TOKEN})
        self.consume("ENDIF", "expected 'endif' after if body")
        return IfStmt(condition, then_body, else_body, token)

    def while_statement(self, token: Token) -> WhileStmt:
        condition = self.parse_bracketed_condition("while")
        self.consume("BEGIN", "expected 'begin' after while condition")
        body = self.block_until({"ENDWHILE", EOF_TOKEN})
        self.consume("ENDWHILE", "expected 'endwhile' after while body")
        return WhileStmt(condition, body, token)

    def do_while_statement(self, token: Token) -> DoWhileStmt:
        self.consume("BEGIN", "expected 'begin' after do")
        body = self.block_until({"WHILE", EOF_TOKEN})
        self.consume("WHILE", "expected 'while' after do body")
        condition = self.parse_bracketed_condition("do while")
        self.consume("ENDWHILE", "expected 'endwhile' after do-while condition")
        return DoWhileStmt(body, condition, token)

    def for_statement(self, token: Token) -> ForStmt:
        self.consume("LPAREN", "expected '(' after for")
        var_token = self.consume("IDENT", "expected loop variable name")
        self.consume("ASSIGN", "expected '=' after loop variable")
        start = self.expression()
        self.consume("TO", "expected 'to' in for statement")
        end = self.expression()
        self.consume("RPAREN", "expected ')' after for range")
        self.consume("BEGIN", "expected 'begin' after for header")
        body = self.block_until({"ENDFOR", EOF_TOKEN})
        self.consume("ENDFOR", "expected 'endfor' after for body")
        return ForStmt(var_token.value, var_token, start, end, body, token)

    # Expression grammar, from lowest to highest precedence.
    def expression(self) -> Expr:
        return self.assignment()

    def assignment(self) -> Expr:
        """Parse right-associative assignments: a = b = c."""
        expr = self.ternary()
        if self.match("ASSIGN"):
            eq = self.previous()
            value = self.assignment()
            if isinstance(expr, (Variable, ArrayAccess)):
                return AssignExpr(expr, value, eq)
            self.error(eq, "invalid assignment target")
        return expr

    def ternary(self) -> Expr:
        expr = self.logical_or()
        if self.match("QUESTION"):
            token = self.previous()
            then_expr = self.expression()
            self.consume("COLON", "expected ':' in ternary expression")
            else_expr = self.ternary()
            expr = TernaryExpr(expr, then_expr, else_expr, token)
        return expr

    def logical_or(self) -> Expr:
        expr = self.logical_and()
        while self.match("OR"):
            operator = self.previous()
            right = self.logical_and()
            expr = BinaryExpr(expr, operator, right, operator)
        return expr

    def logical_and(self) -> Expr:
        expr = self.equality()
        while self.match("AND"):
            operator = self.previous()
            right = self.equality()
            expr = BinaryExpr(expr, operator, right, operator)
        return expr

    def equality(self) -> Expr:
        expr = self.comparison()
        while self.match("EQ", "NE"):
            operator = self.previous()
            right = self.comparison()
            expr = BinaryExpr(expr, operator, right, operator)
        return expr

    def comparison(self) -> Expr:
        expr = self.addition()
        while self.match("LT", "GT", "LE", "GE"):
            operator = self.previous()
            right = self.addition()
            expr = BinaryExpr(expr, operator, right, operator)
        return expr

    def addition(self) -> Expr:
        expr = self.multiplication()
        while self.match("PLUS", "MINUS"):
            operator = self.previous()
            right = self.multiplication()
            expr = BinaryExpr(expr, operator, right, operator)
        return expr

    def multiplication(self) -> Expr:
        expr = self.unary()
        while self.match("STAR", "SLASH"):
            operator = self.previous()
            right = self.unary()
            expr = BinaryExpr(expr, operator, right, operator)
        return expr

    def unary(self) -> Expr:
        if self.match("NOT", "MINUS", "PLUS"):
            operator = self.previous()
            right = self.unary()
            return UnaryExpr(operator, right, operator)
        return self.postfix()

    def postfix(self) -> Expr:
        """Parse postfix vector indexing: expr[expr]."""
        expr = self.primary()
        while self.match("LBRACKET"):
            bracket = self.previous()
            index = self.expression()
            self.consume("RBRACKET", "expected ']' after vector index")
            expr = ArrayAccess(expr, index, bracket)
        return expr

    def primary(self) -> Expr:
        """Parse literals, identifiers, function calls, and parenthesized values."""
        if self.match("NUMBER"):
            token = self.previous()
            return Literal(int(token.value), "int", token)
        if self.match("STRING"):
            token = self.previous()
            return Literal(token.value, "str", token)
        if self.match("MSTRING"):
            token = self.previous()
            return Literal(token.value, "mstr", token)
        if self.match("BOOL_LITERAL"):
            token = self.previous()
            return Literal(token.value == "true", "bool", token)
        if self.match("NULL"):
            token = self.previous()
            return Literal(None, "null", token)
        if self.match("LPAREN"):
            expr = self.expression()
            self.consume("RPAREN", "expected ')' after expression")
            return expr
        if self.match("LBRACKET"):
            token = self.previous()
            elements: List[Expr] = []
            if not self.check("RBRACKET"):
                while True:
                    elements.append(self.expression())
                    if not self.match("COMMA"):
                        break
            self.consume("RBRACKET", "expected ']' after vector literal")
            return VectorLiteral(elements, token)
        if self.match("IDENT", "LIST", "LEN", "PRINT"):
            token = self.previous()
            if self.match("LPAREN"):
                args: List[Expr] = []
                if not self.check("RPAREN"):
                    while True:
                        args.append(self.expression())
                        if not self.match("COMMA"):
                            break
                self.consume("RPAREN", "expected ')' after function arguments")
                return CallExpr(token.value, args, token)
            return Variable(token.value, token)

        token = self.peek()
        self.error(token, f"expected expression, got '{token.value or token.type}'")
        if not self.is_at_end():
            self.advance()
        return ErrorExpr(token)

    # Token helpers.
    def match(self, *types: str) -> bool:
        for token_type in types:
            if self.check(token_type):
                self.advance()
                return True
        return False

    def consume(self, token_type: str, message: str) -> Token:
        if self.check(token_type):
            return self.advance()
        self.error(self.peek(), message)
        raise ParsePanic()

    def check(self, token_type: str) -> bool:
        if self.is_at_end() and token_type != EOF_TOKEN:
            return False
        return self.peek().type == token_type

    def check_any(self, token_types: set[str]) -> bool:
        return self.peek().type in token_types

    def check_next(self, token_type: str) -> bool:
        if self.current + 1 >= len(self.tokens):
            return False
        return self.tokens[self.current + 1].type == token_type

    def advance(self) -> Token:
        if not self.is_at_end():
            self.current += 1
        return self.previous()

    def is_at_end(self) -> bool:
        return self.peek().type == EOF_TOKEN

    def peek(self) -> Token:
        return self.tokens[self.current]

    def previous(self) -> Token:
        return self.tokens[self.current - 1]

    def error(self, token: Token, message: str) -> None:
        self.errors.append(f"Syntax error at line {token.line}, column {token.column}: {message}")

    def synchronize_statement(self) -> None:
        """Skip tokens until a likely statement boundary after a parse error."""
        while not self.is_at_end():
            if self.previous().type == "SEMI":
                return
            if self.peek().type in {
                "FUNK", "RETURN", "IF", "WHILE", "DO", "FOR", "BEGIN", "IDENT",
                "ENDIF", "ENDWHILE", "ENDFOR", "END", "RBRACE",
            }:
                return
            self.advance()


class ParsePanic(Exception):
    pass
