#!/usr/bin/env python3
"""TesLang intermediate-code generator for TSVM.

The generator targets the TSVM shipped with the assignment. TSVM is an integer
machine, so strings/multi-line strings are accepted by the front-end but cannot
be emitted as executable TSVM values.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

from src.ast_nodes import (
    ArrayAccess,
    Assign,
    AssignExpr,
    BinaryExpr,
    BlockStmt,
    CallExpr,
    DoWhileStmt,
    Expr,
    ExprStmt,
    ForStmt,
    FunctionDecl,
    IfStmt,
    Literal,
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


class CodeGenError(Exception):
    """Raised when a semantically-valid construct is not supported by TSVM IR."""


@dataclass
class FunctionInfo:
    decl: FunctionDecl
    proc_name: str
    parent: Optional[FunctionDecl] = None
    captures: List[str] = field(default_factory=list)


class IRGenerator:
    def __init__(self, program: Program, builtin_style: str = "tsvm"):
        self.program = program
        self.builtin_style = builtin_style
        self.lines: List[str] = []
        self.env_stack: List[Dict[str, str]] = []
        self.next_reg_id = 1
        self.label_id = 0
        self.current_function: FunctionDecl | None = None
        self.function_stack: List[FunctionDecl] = []
        self.function_infos: Dict[int, FunctionInfo] = {}
        self.children_by_parent: Dict[int, List[FunctionDecl]] = {}
        self.all_functions: List[FunctionDecl] = []
        self._prepare_functions()

    # ------------------------- function discovery -------------------------

    def _prepare_functions(self) -> None:
        self.function_infos.clear()
        self.children_by_parent.clear()
        self.all_functions.clear()
        used_proc_names: Set[str] = set()

        def unique_name(base: str) -> str:
            candidate = base
            counter = 2
            while candidate in used_proc_names:
                candidate = f"{base}_{counter}"
                counter += 1
            used_proc_names.add(candidate)
            return candidate

        def visit(function: FunctionDecl, parent: Optional[FunctionDecl], prefix: str) -> None:
            proc_base = function.name if parent is None else f"{prefix}_{function.name}"
            proc_name = unique_name(proc_base)
            self.function_infos[id(function)] = FunctionInfo(function, proc_name, parent)
            self.all_functions.append(function)
            if parent is not None:
                self.children_by_parent.setdefault(id(parent), []).append(function)
            for stmt in function.body:
                if isinstance(stmt, FunctionDecl):
                    visit(stmt, function, proc_name)

        for function in self.program.functions:
            visit(function, None, "")

        for function in self.all_functions:
            info = self.function_infos[id(function)]
            if info.parent is not None:
                info.captures = self._free_vars(function)

    def _function_path(self, function: FunctionDecl) -> List[FunctionDecl]:
        path: List[FunctionDecl] = []
        current: Optional[FunctionDecl] = function
        while current is not None:
            path.append(current)
            current = self.function_infos[id(current)].parent
        path.reverse()
        return path

    def _resolve_function(self, name: str) -> Optional[FunctionDecl]:
        # Nearest lexical declarations shadow outer/global ones.
        for function in reversed(self.function_stack):
            for child in self.children_by_parent.get(id(function), []):
                if child.name == name:
                    return child
            if function.name == name:
                return function
        for function in self.program.functions:
            if function.name == name:
                return function
        return None

    # ------------------------- free-variable scan -------------------------

    def _free_vars(self, function: FunctionDecl) -> List[str]:
        bound: Set[str] = {param.name for param in function.params}
        self._collect_local_names(function.body, bound)
        seen: Set[str] = set()
        ordered: List[str] = []

        def add(name: str) -> None:
            if name not in bound and name not in seen:
                seen.add(name)
                ordered.append(name)

        def scan_expr(expr: Expr) -> None:
            if isinstance(expr, Variable):
                add(expr.name)
            elif isinstance(expr, ArrayAccess):
                scan_expr(expr.array)
                scan_expr(expr.index)
            elif isinstance(expr, CallExpr):
                for arg in expr.args:
                    scan_expr(arg)
            elif isinstance(expr, VectorLiteral):
                for element in expr.elements:
                    scan_expr(element)
            elif isinstance(expr, UnaryExpr):
                scan_expr(expr.right)
            elif isinstance(expr, BinaryExpr):
                scan_expr(expr.left)
                scan_expr(expr.right)
            elif isinstance(expr, TernaryExpr):
                scan_expr(expr.condition)
                scan_expr(expr.then_expr)
                scan_expr(expr.else_expr)
            elif isinstance(expr, AssignExpr):
                scan_expr(expr.target)
                scan_expr(expr.value)

        def scan_stmt(stmt: Stmt) -> None:
            if isinstance(stmt, FunctionDecl):
                return
            if isinstance(stmt, VarDecl):
                if stmt.initializer is not None:
                    scan_expr(stmt.initializer)
            elif isinstance(stmt, Assign):
                scan_expr(stmt.target)
                scan_expr(stmt.value)
            elif isinstance(stmt, ReturnStmt):
                if stmt.value is not None:
                    scan_expr(stmt.value)
            elif isinstance(stmt, ExprStmt):
                scan_expr(stmt.expression)
            elif isinstance(stmt, IfStmt):
                scan_expr(stmt.condition)
                for item in stmt.then_body:
                    scan_stmt(item)
                for item in stmt.else_body:
                    scan_stmt(item)
            elif isinstance(stmt, WhileStmt):
                scan_expr(stmt.condition)
                for item in stmt.body:
                    scan_stmt(item)
            elif isinstance(stmt, DoWhileStmt):
                for item in stmt.body:
                    scan_stmt(item)
                scan_expr(stmt.condition)
            elif isinstance(stmt, ForStmt):
                scan_expr(stmt.start)
                scan_expr(stmt.end)
                for item in stmt.body:
                    scan_stmt(item)
            elif isinstance(stmt, BlockStmt):
                for item in stmt.body:
                    scan_stmt(item)

        for stmt in function.body:
            scan_stmt(stmt)
        return ordered

    def _collect_local_names(self, statements: List[Stmt], bound: Set[str]) -> None:
        for stmt in statements:
            if isinstance(stmt, FunctionDecl):
                continue
            if isinstance(stmt, VarDecl):
                bound.add(stmt.name)
            elif isinstance(stmt, ForStmt):
                bound.add(stmt.var_name)
                self._collect_local_names(stmt.body, bound)
            elif isinstance(stmt, IfStmt):
                self._collect_local_names(stmt.then_body, bound)
                self._collect_local_names(stmt.else_body, bound)
            elif isinstance(stmt, WhileStmt):
                self._collect_local_names(stmt.body, bound)
            elif isinstance(stmt, DoWhileStmt):
                self._collect_local_names(stmt.body, bound)
            elif isinstance(stmt, BlockStmt):
                self._collect_local_names(stmt.body, bound)

    # ------------------------- top-level generation -------------------------

    def generate(self) -> str:
        self.lines = []
        functions = list(self.all_functions)
        has_main = any(function.name == "main" and self.function_infos[id(function)].parent is None for function in functions)

        if self.program.statements and not has_main:
            fake = FunctionDecl("main", "null", [], self.program.statements, self.program.statements[0].token, self.program.statements[0].token)
            info = FunctionInfo(fake, "main", None, [])
            self.function_infos[id(fake)] = info
            self.all_functions.append(fake)
            functions.append(fake)

        for index, function in enumerate(functions):
            if index:
                self.emit("")
            self.generate_function(function)
        return "\n".join(self.lines).rstrip() + "\n"

    # ------------------------- function and statements -------------------------

    def generate_function(self, function: FunctionDecl) -> None:
        info = self.function_infos[id(function)]
        self.current_function = function
        self.function_stack = self._function_path(function)
        self.env_stack = [{}]
        self.next_reg_id = 1

        self.emit(f"proc {info.proc_name}")
        self.emit("  # return value => r0")

        for param_index, param in enumerate(function.params):
            reg = f"r{param_index}"
            self.define(param.name, reg)
            self.next_reg_id = param_index + 1
            self.emit(f"  # {param.name} => {reg}")

        for capture_index, capture in enumerate(info.captures, start=len(function.params)):
            reg = f"r{capture_index}"
            self.define(capture, reg)
            self.next_reg_id = capture_index + 1
            self.emit(f"  # captured {capture} => {reg}")

        has_explicit_ret = False
        for stmt in function.body:
            if isinstance(stmt, FunctionDecl):
                continue
            if isinstance(stmt, ReturnStmt):
                has_explicit_ret = True
            self.generate_stmt(stmt)

        if not has_explicit_ret:
            self.emit("  mov r0, 0")
            self.emit("  ret")

        self.current_function = None
        self.function_stack = []

    def generate_stmt(self, stmt: Stmt) -> None:
        if isinstance(stmt, FunctionDecl):
            return

        if isinstance(stmt, VarDecl):
            reg = self.alloc_reg()
            self.define(stmt.name, reg)
            self.emit(f"  # {stmt.name} => {reg}")
            if stmt.initializer is not None:
                value_reg = self.generate_expr(stmt.initializer)
                self.emit(f"  mov {reg}, {value_reg}")
            return

        if isinstance(stmt, Assign):
            self.generate_assignment(stmt.target, stmt.value)
            return

        if isinstance(stmt, ReturnStmt):
            if stmt.value is None:
                self.emit("  mov r0, 0")
            else:
                value_reg = self.generate_expr(stmt.value)
                self.emit(f"  mov r0, {value_reg}")
            self.emit("  ret")
            return

        if isinstance(stmt, ExprStmt):
            self.generate_expr(stmt.expression)
            return

        if isinstance(stmt, IfStmt):
            self.generate_if(stmt)
            return

        if isinstance(stmt, WhileStmt):
            self.generate_while(stmt)
            return

        if isinstance(stmt, DoWhileStmt):
            self.generate_do_while(stmt)
            return

        if isinstance(stmt, ForStmt):
            self.generate_for(stmt)
            return

        if isinstance(stmt, BlockStmt):
            self.push_scope()
            for item in stmt.body:
                self.generate_stmt(item)
            self.pop_scope()
            return

        raise CodeGenError(f"unsupported statement: {type(stmt).__name__}")

    def generate_assignment(self, target: Expr, value: Expr) -> str:
        if isinstance(target, Variable):
            target_reg = self.lookup(target.name)
            value_reg = self.generate_expr(value)
            self.emit(f"  mov {target_reg}, {value_reg}")
            return target_reg

        if isinstance(target, ArrayAccess):
            address_reg = self.generate_array_address(target)
            value_reg = self.generate_expr(value)
            self.emit(f"  st {value_reg}, {address_reg}")
            return value_reg

        raise CodeGenError(f"unsupported assignment target: {type(target).__name__}")

    def generate_if(self, stmt: IfStmt) -> None:
        else_label = self.new_label("else")
        end_label = self.new_label("endif")
        cond_reg = self.generate_expr(stmt.condition)
        self.emit(f"  jz {cond_reg}, {else_label}")
        self.push_scope()
        for item in stmt.then_body:
            self.generate_stmt(item)
        self.pop_scope()
        self.emit(f"  jmp {end_label}")
        self.emit(f"{else_label}:")
        if stmt.else_body:
            self.push_scope()
            for item in stmt.else_body:
                self.generate_stmt(item)
            self.pop_scope()
        self.emit(f"{end_label}:")

    def generate_while(self, stmt: WhileStmt) -> None:
        start_label = self.new_label("while")
        end_label = self.new_label("wend")
        self.emit(f"{start_label}:")
        cond_reg = self.generate_expr(stmt.condition)
        self.emit(f"  jz {cond_reg}, {end_label}")
        self.push_scope()
        for item in stmt.body:
            self.generate_stmt(item)
        self.pop_scope()
        self.emit(f"  jmp {start_label}")
        self.emit(f"{end_label}:")

    def generate_do_while(self, stmt: DoWhileStmt) -> None:
        start_label = self.new_label("do")
        self.emit(f"{start_label}:")
        self.push_scope()
        for item in stmt.body:
            self.generate_stmt(item)
        self.pop_scope()
        cond_reg = self.generate_expr(stmt.condition)
        self.emit(f"  jnz {cond_reg}, {start_label}")

    def generate_for(self, stmt: ForStmt) -> None:
        self.push_scope()
        counter_reg = self.alloc_reg()
        self.define(stmt.var_name, counter_reg)
        start_reg = self.generate_expr(stmt.start)
        end_reg = self.generate_expr(stmt.end)
        self.emit(f"  mov {counter_reg}, {start_reg}")

        loop_label = self.new_label("for")
        done_label = self.new_label("fend")
        cond_reg = self.alloc_reg()
        one_reg = self.alloc_reg()

        self.emit(f"{loop_label}:")
        self.emit(f"  cmp< {cond_reg}, {counter_reg}, {end_reg}")
        self.emit(f"  jz {cond_reg}, {done_label}")
        for item in stmt.body:
            self.generate_stmt(item)
        self.emit(f"  mov {one_reg}, 1")
        self.emit(f"  add {counter_reg}, {counter_reg}, {one_reg}")
        self.emit(f"  jmp {loop_label}")
        self.emit(f"{done_label}:")
        self.pop_scope()

    # ------------------------------ expressions ------------------------------

    def generate_expr(self, expr: Expr) -> str:
        if isinstance(expr, Literal):
            if expr.literal_type == "int":
                reg = self.alloc_reg()
                self.emit(f"  mov {reg}, {expr.value}")
                return reg
            if expr.literal_type == "bool":
                reg = self.alloc_reg()
                self.emit(f"  mov {reg}, {1 if expr.value else 0}")
                return reg
            if expr.literal_type == "null":
                reg = self.alloc_reg()
                self.emit(f"  mov {reg}, 0")
                return reg
            raise CodeGenError(f"TSVM IR supports integer/bool/vector values only; got {expr.literal_type!r}")

        if isinstance(expr, Variable):
            return self.lookup(expr.name)

        if isinstance(expr, UnaryExpr):
            return self.generate_unary(expr)

        if isinstance(expr, BinaryExpr):
            return self.generate_binary(expr)

        if isinstance(expr, TernaryExpr):
            return self.generate_ternary(expr)

        if isinstance(expr, AssignExpr):
            return self.generate_assignment(expr.target, expr.value)

        if isinstance(expr, CallExpr):
            return self.generate_call(expr)

        if isinstance(expr, VectorLiteral):
            return self.generate_vector_literal(expr)

        if isinstance(expr, ArrayAccess):
            address = self.generate_array_address(expr)
            dst = self.alloc_reg()
            self.emit(f"  ld {dst}, {address}")
            return dst

        raise CodeGenError(f"unsupported expression: {type(expr).__name__}")

    def generate_unary(self, expr: UnaryExpr) -> str:
        right = self.generate_expr(expr.right)
        if expr.operator.type == "PLUS":
            return right
        if expr.operator.type == "MINUS":
            zero = self.alloc_reg()
            dst = self.alloc_reg()
            self.emit(f"  mov {zero}, 0")
            self.emit(f"  sub {dst}, {zero}, {right}")
            return dst
        if expr.operator.type == "NOT":
            zero = self.alloc_reg()
            dst = self.alloc_reg()
            self.emit(f"  mov {zero}, 0")
            self.emit(f"  cmp= {dst}, {right}, {zero}")
            return dst
        raise CodeGenError(f"unsupported unary operator: {expr.operator.value}")

    def generate_binary(self, expr: BinaryExpr) -> str:
        left = self.generate_expr(expr.left)
        right = self.generate_expr(expr.right)
        dst = self.alloc_reg()
        op = expr.operator.type
        mapping = {
            "PLUS": "add",
            "MINUS": "sub",
            "STAR": "mul",
            "SLASH": "div",
            "LT": "cmp<",
            "GT": "cmp>",
            "LE": "cmp<=",
            "GE": "cmp>=",
            "EQ": "cmp=",
        }
        if op in mapping:
            self.emit(f"  {mapping[op]} {dst}, {left}, {right}")
            return dst
        if op == "NE":
            tmp = self.alloc_reg()
            zero = self.alloc_reg()
            self.emit(f"  cmp= {tmp}, {left}, {right}")
            self.emit(f"  mov {zero}, 0")
            self.emit(f"  cmp= {dst}, {tmp}, {zero}")
            return dst
        if op == "AND":
            self.emit(f"  mul {dst}, {left}, {right}")
            return dst
        if op == "OR":
            tmp = self.alloc_reg()
            zero = self.alloc_reg()
            self.emit(f"  add {tmp}, {left}, {right}")
            self.emit(f"  mov {zero}, 0")
            self.emit(f"  cmp> {dst}, {tmp}, {zero}")
            return dst
        raise CodeGenError(f"unsupported binary operator: {expr.operator.value}")

    def generate_ternary(self, expr: TernaryExpr) -> str:
        dst = self.alloc_reg()
        else_label = self.new_label("telse")
        end_label = self.new_label("tend")
        cond = self.generate_expr(expr.condition)
        self.emit(f"  jz {cond}, {else_label}")
        then_reg = self.generate_expr(expr.then_expr)
        self.emit(f"  mov {dst}, {then_reg}")
        self.emit(f"  jmp {end_label}")
        self.emit(f"{else_label}:")
        else_reg = self.generate_expr(expr.else_expr)
        self.emit(f"  mov {dst}, {else_reg}")
        self.emit(f"{end_label}:")
        return dst

    def generate_call(self, expr: CallExpr) -> str:
        if expr.callee == "scan":
            if expr.args:
                raise CodeGenError("scan() does not take arguments")
            dst = self.alloc_reg()
            self.emit(f"  call {self.read_builtin()}, {dst}")
            return dst

        if expr.callee == "print":
            if len(expr.args) != 1:
                raise CodeGenError("print() expects one argument")
            value_reg = self.generate_expr(expr.args[0])
            self.emit(f"  call {self.print_builtin()}, {value_reg}")
            zero = self.alloc_reg()
            self.emit(f"  mov {zero}, 0")
            return zero

        if expr.callee == "length":
            if len(expr.args) != 1:
                raise CodeGenError("length() expects one argument")
            base_reg = self.generate_expr(expr.args[0])
            dst = self.alloc_reg()
            self.emit(f"  ld {dst}, {base_reg}")
            return dst

        if expr.callee == "list":
            if len(expr.args) != 1:
                raise CodeGenError("list() expects one argument")
            size_reg = self.generate_expr(expr.args[0])
            return self.allocate_vector(size_reg)

        if expr.callee == "exit":
            if len(expr.args) != 1:
                raise CodeGenError("exit() expects one argument")
            value_reg = self.generate_expr(expr.args[0])
            self.emit(f"  mov r0, {value_reg}")
            self.emit("  ret")
            return value_reg

        target = self._resolve_function(expr.callee)
        proc_name = expr.callee
        captures: List[str] = []
        if target is not None and id(target) in self.function_infos:
            info = self.function_infos[id(target)]
            proc_name = info.proc_name
            captures = info.captures

        arg_regs = [self.generate_expr(arg) for arg in expr.args]
        for capture in captures:
            arg_regs.append(self.lookup(capture))

        dst = self.alloc_reg()
        if arg_regs:
            self.emit(f"  mov {dst}, {arg_regs[0]}")
            call_regs = [dst] + arg_regs[1:]
        else:
            call_regs = [dst]
        operands = ", ".join(call_regs)
        self.emit(f"  call {proc_name}, {operands}")
        return dst

    def generate_vector_literal(self, expr: VectorLiteral) -> str:
        size_reg = self.alloc_reg()
        self.emit(f"  mov {size_reg}, {len(expr.elements)}")
        base = self.allocate_vector(size_reg)
        for index, element in enumerate(expr.elements):
            idx_reg = self.alloc_reg()
            self.emit(f"  mov {idx_reg}, {index}")
            addr = self.array_address_from_regs(base, idx_reg)
            value_reg = self.generate_expr(element)
            self.emit(f"  st {value_reg}, {addr}")
        return base

    def allocate_vector(self, size_reg: str) -> str:
        one_reg = self.alloc_reg()
        slots_reg = self.alloc_reg()
        eight_reg = self.alloc_reg()
        bytes_reg = self.alloc_reg()
        self.emit(f"  mov {one_reg}, 1")
        self.emit(f"  add {slots_reg}, {size_reg}, {one_reg}")
        self.emit(f"  mov {eight_reg}, 8")
        self.emit(f"  mul {bytes_reg}, {slots_reg}, {eight_reg}")
        self.emit(f"  call mem, {bytes_reg}")
        self.emit(f"  st {size_reg}, {bytes_reg}")
        return bytes_reg

    def generate_array_address(self, expr: ArrayAccess) -> str:
        base = self.generate_expr(expr.array)
        index = self.generate_expr(expr.index)
        return self.array_address_from_regs(base, index)

    def array_address_from_regs(self, base: str, index: str) -> str:
        one = self.alloc_reg()
        idx_plus_one = self.alloc_reg()
        eight = self.alloc_reg()
        offset = self.alloc_reg()
        address = self.alloc_reg()
        self.emit(f"  mov {one}, 1")
        self.emit(f"  add {idx_plus_one}, {index}, {one}")
        self.emit(f"  mov {eight}, 8")
        self.emit(f"  mul {offset}, {idx_plus_one}, {eight}")
        self.emit(f"  add {address}, {base}, {offset}")
        return address

    # ------------------------------ helpers ------------------------------

    def emit(self, line: str) -> None:
        self.lines.append(line)

    def alloc_reg(self) -> str:
        reg = f"r{self.next_reg_id}"
        self.next_reg_id += 1
        return reg

    def new_label(self, prefix: str) -> str:
        self.label_id += 1
        # Keep labels short because TSVM limits token length.
        return f"L{self.label_id}_{prefix}"

    def push_scope(self) -> None:
        self.env_stack.append({})

    def pop_scope(self) -> None:
        self.env_stack.pop()

    def define(self, name: str, reg: str) -> None:
        self.env_stack[-1][name] = reg

    def lookup(self, name: str) -> str:
        for env in reversed(self.env_stack):
            if name in env:
                return env[name]
        raise CodeGenError(f"variable {name!r} is not available during code generation")

    def read_builtin(self) -> str:
        return "read" if self.builtin_style == "pdf" else "iget"

    def print_builtin(self) -> str:
        return "log" if self.builtin_style == "pdf" else "iput"
