"""Static extraction of symbols and imports. Source is parsed, never executed."""

import ast
from dataclasses import dataclass, field
from pathlib import PurePosixPath

import tree_sitter
import tree_sitter_javascript
import tree_sitter_typescript


@dataclass
class Symbol:
    name: str  # qualified, e.g. "TokenStore.revoke"
    kind: str  # function | method | class
    start: int
    end: int
    complexity: int
    signature: str


@dataclass
class Import:
    module: str
    names: list[str] = field(default_factory=list)  # empty: the whole module
    level: int = 0  # Python relative import depth


@dataclass
class ParsedFile:
    path: str
    language: str
    symbols: list[Symbol] = field(default_factory=list)
    imports: list[Import] = field(default_factory=list)
    parse_error: bool = False


_JS = tree_sitter.Language(tree_sitter_javascript.language())
_TS = tree_sitter.Language(tree_sitter_typescript.language_typescript())
_TSX = tree_sitter.Language(tree_sitter_typescript.language_tsx())
LANGUAGES = {
    ".py": ("python", None),
    ".js": ("javascript", _JS),
    ".jsx": ("javascript", _JS),
    ".mjs": ("javascript", _JS),
    ".cjs": ("javascript", _JS),
    ".ts": ("typescript", _TS),
    ".tsx": ("typescript", _TSX),
}


def language_of(path: str) -> str | None:
    entry = LANGUAGES.get(PurePosixPath(path).suffix)
    return entry[0] if entry else None


def parse(path: str, source: str) -> ParsedFile | None:
    entry = LANGUAGES.get(PurePosixPath(path).suffix)
    if entry is None:
        return None
    language, grammar = entry
    if grammar is None:
        return _parse_python(path, source)
    return _parse_javascript(path, source, language, grammar)


# --- Python -----------------------------------------------------------------

_BRANCHES = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.IfExp,
             ast.comprehension, ast.match_case)  # fmt: skip
_DEFS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def _complexity(function: ast.AST) -> int:
    """Cyclomatic complexity of one function, excluding nested definitions."""
    total = 1
    stack = list(ast.iter_child_nodes(function))
    while stack:
        node = stack.pop()
        if isinstance(node, _DEFS):
            continue
        if isinstance(node, _BRANCHES):
            total += 1
        elif isinstance(node, ast.BoolOp):
            total += len(node.values) - 1
        stack.extend(ast.iter_child_nodes(node))
    return total


def _parse_python(path: str, source: str) -> ParsedFile:
    parsed = ParsedFile(path, "python")
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        parsed.parse_error = True
        return parsed

    def visit(node: ast.AST, prefix: str, in_class: bool) -> None:
        for child in ast.iter_child_nodes(node):
            if not isinstance(child, _DEFS):
                visit(child, prefix, in_class)
                continue
            name = prefix + child.name
            is_class = isinstance(child, ast.ClassDef)
            if is_class:
                kind, complexity = "class", 1
                signature = ", ".join(ast.unparse(base) for base in child.bases)
            else:
                kind = "method" if in_class else "function"
                complexity = _complexity(child)
                signature = ast.unparse(child.args)
                if child.returns:
                    signature += f" -> {ast.unparse(child.returns)}"
            start = min([child.lineno, *(d.lineno for d in child.decorator_list)])
            parsed.symbols.append(
                Symbol(name, kind, start, child.end_lineno or start, complexity, signature)
            )
            visit(child, name + ".", is_class)

    try:
        visit(tree, "", False)
    except RecursionError:
        parsed.parse_error = True
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            parsed.imports.extend(Import(alias.name) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names = [alias.name for alias in node.names if alias.name != "*"]
            parsed.imports.append(Import(node.module or "", names, node.level))
    return parsed


# --- JavaScript / TypeScript ------------------------------------------------

_JS_FUNCTIONS = {"arrow_function", "function_expression", "generator_function"}
_JS_BRANCHES = {"if_statement", "for_statement", "for_in_statement", "while_statement",
                "do_statement", "switch_case", "catch_clause", "ternary_expression"}  # fmt: skip


def _text(node) -> str:
    return node.text.decode("utf-8", "replace")


def _walk(root):
    stack = [root]
    while stack:
        node = stack.pop()
        yield node
        stack.extend(reversed(node.children))


def _js_complexity(root) -> int:
    total = 1
    for node in _walk(root):
        if node.type in _JS_BRANCHES:
            total += 1
        elif node.type == "binary_expression":
            operator = node.child_by_field_name("operator")
            if operator is not None and operator.type in {"&&", "||", "??"}:
                total += 1
    return total


def _string_value(node) -> str:
    return _text(node)[1:-1]


def _import_names(statement) -> list[str]:
    names = []
    for node in _walk(statement):
        if node.type in {"import_specifier", "export_specifier"}:
            names.append(_text(node.child_by_field_name("name")))
        elif node.type == "import_clause":
            names.extend("default" for child in node.children if child.type == "identifier")
        elif node.type == "namespace_import":
            return []
    return names


def _parse_javascript(path: str, source: str, language: str, grammar) -> ParsedFile:
    parsed = ParsedFile(path, language)
    tree = tree_sitter.Parser(grammar).parse(source.encode("utf-8", "replace"))
    parsed.parse_error = tree.root_node.has_error

    stack = [(tree.root_node, "")]
    while stack:
        node, prefix = stack.pop()
        name_node = body = None
        kind = "function"
        if node.type in {"function_declaration", "generator_function_declaration"}:
            name_node, body = node.child_by_field_name("name"), node
        elif node.type in {"class_declaration", "abstract_class_declaration"}:
            name_node, body, kind = node.child_by_field_name("name"), node, "class"
        elif node.type == "method_definition":
            name_node, body, kind = node.child_by_field_name("name"), node, "method"
        elif node.type in {"variable_declarator", "public_field_definition", "field_definition"}:
            value = node.child_by_field_name("value")
            if value is not None and value.type in _JS_FUNCTIONS:
                name_node = node.child_by_field_name("name") or node.child_by_field_name("property")
                body = value
                kind = "method" if node.type != "variable_declarator" else "function"
        elif node.type in {"import_statement", "export_statement"}:
            module = node.child_by_field_name("source")
            if module is not None:
                parsed.imports.append(Import(_string_value(module), _import_names(node)))
        elif node.type == "call_expression":
            function = node.child_by_field_name("function")
            arguments = node.child_by_field_name("arguments")
            if function is not None and _text(function) in {"require", "import"} and arguments:
                strings = [c for c in arguments.named_children if c.type == "string"]
                if strings:
                    parsed.imports.append(Import(_string_value(strings[0])))

        if name_node is not None:
            name = prefix + _text(name_node)
            parameters = body.child_by_field_name("parameters") or body.child_by_field_name(
                "parameter"
            )
            returns = body.child_by_field_name("return_type")
            parsed.symbols.append(
                Symbol(
                    name,
                    kind,
                    node.start_point.row + 1,
                    node.end_point.row + 1,
                    1 if kind == "class" else _js_complexity(body),
                    (_text(parameters) if parameters else "") + (_text(returns) if returns else ""),
                )
            )
            prefix = name + "."
        stack.extend((child, prefix) for child in reversed(node.children))
    return parsed
