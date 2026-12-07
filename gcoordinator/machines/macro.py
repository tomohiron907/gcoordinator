"""
A subset of the PrusaSlicer / OrcaSlicer G-code placeholder language.

Supported:
    [variable]                      legacy placeholder (vectors yield element 0,
                                    [variable_N] yields element N)
    [variable[index]]               legacy placeholder with an index
    {expression}                    expression placeholder
    {if c}..{elsif c}..{else}..{endif}
    {local x = expr; global y = expr; z[1] = expr; expr}
    vector literals (a, b, c), indexing v[i]
    + - * / %  == != <> < > <= >=  and or not && || !  =~ /re/  !~ /re/  c ? a : b
    min max int round abs random digits zdigits is_nil one_of size empty repeat

Not supported (raise Unsupported / ParseError):
    statement-level "if ... then ... endif" inside one block, user defined
    functions, interpolate_table, and other rarely used functions.
"""

import math
import random
import re


class MacroError(Exception):
    category = "error"


class MissingVariable(MacroError):
    category = "missing_variable"

    def __init__(self, name):
        super().__init__(f"undefined variable: {name}")
        self.name = name


class Unsupported(MacroError):
    category = "unsupported"

    def __init__(self, what):
        super().__init__(f"unsupported construct: {what}")
        self.what = what


class ParseError(MacroError):
    category = "parse_error"


class EvalError(MacroError):
    category = "eval_error"


# ---------------------------------------------------------------------------
# Tokenizer / parser
# ---------------------------------------------------------------------------

_TOKEN_RE = re.compile(r"""
    (?P<ws>\s+)
  | (?P<num>\d+\.\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?|\d+(?:[eE][+-]?\d+)?)
  | (?P<str>"(?:[^"\\]|\\.)*")
  | (?P<ident>[A-Za-z_][A-Za-z0-9_]*)
  | (?P<op>==|!=|<>|<=|>=|&&|\|\||=~|!~|[-+*/%()\[\],;<>!=?:])
""", re.VERBOSE)

_REGEX_LITERAL_RE = re.compile(r"\s*/((?:[^/\\]|\\.)*)/")


def tokenize(code):
    pos, out = 0, []
    while pos < len(code):
        if out and out[-1] in (("op", "=~"), ("op", "!~")):
            m = _REGEX_LITERAL_RE.match(code, pos)
            if not m:
                raise ParseError("expected /regex/ after =~")
            out.append(("regex", m.group(1)))
            pos = m.end()
            continue
        m = _TOKEN_RE.match(code, pos)
        if not m:
            raise ParseError(f"bad character {code[pos]!r} in {{{code.strip()[:60]}}}")
        pos = m.end()
        kind = m.lastgroup
        if kind == "ws":
            continue
        val = m.group(kind)
        if kind == "num":
            val = float(val) if any(c in val for c in ".eE") else int(val)
        elif kind == "str":
            val = bytes(val[1:-1], "utf-8").decode("unicode_escape")
        out.append((kind, val))
    out.append(("eof", None))
    return out


class _Parser:
    def __init__(self, tokens):
        self.t = tokens
        self.i = 0

    def peek(self):
        return self.t[self.i]

    def next(self):
        tok = self.t[self.i]
        self.i += 1
        return tok

    def accept(self, kind, val=None):
        k, v = self.peek()
        if k == kind and (val is None or v == val):
            self.i += 1
            return True
        return False

    def expect(self, kind, val=None):
        if not self.accept(kind, val):
            raise ParseError(f"expected {val or kind}, got {self.peek()[1]!r}")

    def at_end(self):
        return self.peek()[0] == "eof"

    # statements: [local|global] name = expr ; name[i] = expr ; expr ; ...
    def statements(self):
        stmts = []
        while not self.at_end():
            if self.accept("op", ";"):
                continue
            k, v = self.peek()
            if k == "ident" and v in ("local", "global"):
                self.next()
                kind, name = self.next()
                if kind != "ident":
                    raise ParseError("expected variable name")
                if self.accept("op", "["):
                    raise Unsupported(f"{v} vector variable")
                self.expect("op", "=")
                stmts.append(("assign", name, None, self.expr()))
            elif k == "ident" and v == "if":
                raise Unsupported("statement-level if ... then ... endif")
            elif k == "ident" and self._is_assignment():
                self.next()
                idx = None
                if self.accept("op", "["):
                    idx = self.expr()
                    self.expect("op", "]")
                self.expect("op", "=")
                stmts.append(("assign", v, idx, self.expr()))
            else:
                stmts.append(("expr", self.expr()))
            if not self.accept("op", ";") and not self.at_end():
                raise ParseError(f"unexpected {self.peek()[1]!r}")
        return stmts

    def _is_assignment(self):
        """ident = ...  or  ident[...] = ...  (a single '=')"""
        j = self.i + 1
        if self.t[j] == ("op", "["):
            depth = 0
            while self.t[j][0] != "eof":
                if self.t[j] == ("op", "["):
                    depth += 1
                elif self.t[j] == ("op", "]"):
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            j += 1
        return self.t[j] == ("op", "=")

    def expr(self):
        cond = self._or()
        if self.accept("op", "?"):
            a = self.expr()
            self.expect("op", ":")
            b = self.expr()
            return ("ternary", cond, a, b)
        return cond

    def _or(self):
        node = self._and()
        while self.accept("op", "||") or self.accept("ident", "or"):
            node = ("or", node, self._and())
        return node

    def _and(self):
        node = self._cmp()
        while self.accept("op", "&&") or self.accept("ident", "and"):
            node = ("and", node, self._cmp())
        return node

    def _cmp(self):
        node = self._add()
        k, v = self.peek()
        if k == "op" and v in ("==", "!=", "<>", "<", ">", "<=", ">="):
            self.next()
            return ("bin", "!=" if v == "<>" else v, node, self._add())
        if k == "op" and v in ("=~", "!~"):
            self.next()
            kind, pat = self.next()
            if kind != "regex":
                raise ParseError("expected /regex/")
            node = ("regex", node, pat)
            return ("not", node) if v == "!~" else node
        return node

    def _add(self):
        node = self._mul()
        while True:
            k, v = self.peek()
            if k == "op" and v in ("+", "-"):
                self.next()
                node = ("bin", v, node, self._mul())
            else:
                return node

    def _mul(self):
        node = self._unary()
        while True:
            k, v = self.peek()
            if k == "op" and v in ("*", "/", "%"):
                self.next()
                node = ("bin", v, node, self._unary())
            else:
                return node

    def _unary(self):
        if self.accept("op", "-"):
            return ("neg", self._unary())
        if self.accept("op", "+"):
            return self._unary()
        if self.accept("op", "!") or self.accept("ident", "not"):
            return ("not", self._unary())
        return self._postfix()

    def _postfix(self):
        node = self._primary()
        while self.accept("op", "["):
            idx = self.expr()
            self.expect("op", "]")
            node = ("index", node, idx)
        return node

    def _primary(self):
        k, v = self.next()
        if k in ("num", "str"):
            return ("lit", v)
        if k == "ident":
            if v == "true":
                return ("lit", True)
            if v == "false":
                return ("lit", False)
            if self.accept("op", "("):
                args = []
                if not self.accept("op", ")"):
                    args.append(self.expr())
                    while self.accept("op", ","):
                        args.append(self.expr())
                    self.expect("op", ")")
                return ("call", v, args)
            return ("var", v)
        if k == "op" and v == "(":
            node = self.expr()
            if self.accept("op", ","):
                items = [node, self.expr()]
                while self.accept("op", ","):
                    items.append(self.expr())
                self.expect("op", ")")
                return ("vector", items)
            self.expect("op", ")")
            return node
        raise ParseError(f"unexpected token {v!r}")


def _parse_expr(code):
    p = _Parser(tokenize(code))
    node = p.expr()
    if not p.at_end():
        raise ParseError(f"unexpected {p.peek()[1]!r}")
    return node


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------

def _num(x):
    if isinstance(x, bool):
        return int(x)
    if isinstance(x, (int, float)):
        return x
    raise EvalError(f"not a number: {x!r}")


def _truthy(x):
    if isinstance(x, str):
        return x != ""
    return bool(x)


def _random(a, b):
    if isinstance(a, int) and isinstance(b, int):
        return random.randint(a, b)
    return random.uniform(_num(a), _num(b))


def _digits(x, n, d=None):
    return f"{_num(x):0{int(n)}.{int(d) if d is not None else 0}f}"


_FUNCTIONS = {
    "min": lambda *a: min(_num(x) for x in a),
    "max": lambda *a: max(_num(x) for x in a),
    "int": lambda x: int(_num(x)),
    "round": lambda x: int(math.floor(_num(x) + 0.5)),
    "abs": lambda x: abs(_num(x)),
    "random": _random,
    "digits": _digits,
    "zdigits": _digits,
    "is_nil": lambda x: x is None,
    "one_of": lambda x, *opts: x in opts,
    "size": lambda x: len(x) if isinstance(x, list) else 1,
    "empty": lambda x: len(x) == 0 if isinstance(x, (list, str)) else False,
    "repeat": lambda n, x: [x] * int(_num(n)),
}


def format_value(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        if v.is_integer():
            return str(int(v))
        return f"{v:.6f}".rstrip("0").rstrip(".")
    if v is None:
        return "nil"
    return str(v)


class _Evaluator:
    def __init__(self, context):
        self.ctx = context
        self.locals = {}

    def lookup(self, name):
        if name in self.locals:
            return self.locals[name]
        if name in self.ctx:
            return self.ctx[name]
        raise MissingVariable(name)

    @staticmethod
    def scalar(v):
        """A vector used where a scalar is expected yields its first element."""
        if isinstance(v, list):
            if not v:
                raise EvalError("empty vector")
            return v[0]
        return v

    def eval(self, node):
        op = node[0]
        if op == "lit":
            return node[1]
        if op == "var":
            return self.scalar(self.lookup(node[1]))
        if op == "vector":
            return [self.eval(x) for x in node[1]]
        if op == "index":
            base = node[1]
            vec = self.lookup(base[1]) if base[0] == "var" else self.eval(base)
            idx = int(_num(self.eval(node[2])))
            if not isinstance(vec, list):
                if idx == 0:
                    return vec
                raise EvalError("indexing a scalar")
            if not 0 <= idx < len(vec):
                where = base[1] if base[0] == "var" else "expression"
                raise EvalError(f"index {idx} out of range: {where} (size {len(vec)})")
            return vec[idx]
        if op == "neg":
            return -_num(self.eval(node[1]))
        if op == "not":
            return not _truthy(self.eval(node[1]))
        if op == "and":
            return _truthy(self.eval(node[1])) and _truthy(self.eval(node[2]))
        if op == "or":
            return _truthy(self.eval(node[1])) or _truthy(self.eval(node[2]))
        if op == "ternary":
            return self.eval(node[2]) if _truthy(self.eval(node[1])) else self.eval(node[3])
        if op == "regex":
            try:
                return re.search(node[2], format_value(self.eval(node[1]))) is not None
            except re.error as e:
                raise EvalError(f"bad regex: {e}") from e
        if op == "call":
            fn = _FUNCTIONS.get(node[1])
            if fn is None:
                raise Unsupported(f"function {node[1]}()")
            try:
                if node[1] in ("size", "empty") and node[2] and node[2][0][0] == "var":
                    return fn(self.lookup(node[2][0][1]))
                return fn(*[self.eval(a) for a in node[2]])
            except MacroError:
                raise
            except Exception as e:  # noqa: BLE001
                raise EvalError(f"{node[1]}(): {e}") from e
        if op == "bin":
            return self._binary(node[1], self.eval(node[2]), self.eval(node[3]))
        raise EvalError(f"unknown node {op}")

    @staticmethod
    def _binary(o, a, b):
        if o in ("==", "!="):
            if isinstance(a, str) or isinstance(b, str):
                r = format_value(a) == format_value(b)
            else:
                r = _num(a) == _num(b)
            return r if o == "==" else not r
        if o == "+" and (isinstance(a, str) or isinstance(b, str)):
            return format_value(a) + format_value(b)
        a, b = _num(a), _num(b)
        if o == "+":
            return a + b
        if o == "-":
            return a - b
        if o == "*":
            return a * b
        if o == "/":
            if b == 0:
                raise EvalError("division by zero")
            if isinstance(a, int) and isinstance(b, int):
                return int(a / b)  # integer division truncating toward zero, as in C++
            return a / b
        if o == "%":
            if b == 0:
                raise EvalError("modulo by zero")
            r = math.fmod(a, b)
            return r if isinstance(a, float) or isinstance(b, float) else int(r)
        return {"<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b}[o]


# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------

_LEGACY_RE = re.compile(r"\[([A-Za-z_][A-Za-z0-9_]*)\]")
# legacy placeholder with an index: [first_layer_temperature[initial_tool]]
_LEGACY_INDEX_RE = re.compile(r"\[([A-Za-z_][A-Za-z0-9_]*)\[([^\[\]]+)\]\]")


def _split_template(text):
    """Split into ('text', s), ('legacy', name) and ('block', code) segments."""
    segs, buf, i, n = [], [], 0, len(text)

    def flush():
        if buf:
            segs.append(("text", "".join(buf)))
            buf.clear()

    while i < n:
        c = text[i]
        if c == "{":
            depth, j, in_str = 1, i + 1, False
            while j < n and depth:
                ch = text[j]
                if in_str:
                    if ch == "\\":
                        j += 1
                    elif ch == '"':
                        in_str = False
                elif ch == '"':
                    in_str = True
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                j += 1
            if depth:
                raise ParseError("unterminated '{' block")
            flush()
            segs.append(("block", text[i + 1:j - 1]))
            i = j
            continue
        if c == "[":
            m = _LEGACY_INDEX_RE.match(text, i)
            if m:
                flush()
                segs.append(("legacy_index", (m.group(1), m.group(2))))
                i = m.end()
                continue
            m = _LEGACY_RE.match(text, i)
            if m:
                flush()
                segs.append(("legacy", m.group(1)))
                i = m.end()
                continue
        buf.append(c)
        i += 1
    flush()
    return segs


def _classify_block(code):
    s = code.strip()
    for kw in ("if", "elsif", "unless"):
        if s.startswith(kw) and (len(s) == len(kw) or not (s[len(kw)].isalnum() or s[len(kw)] == "_")):
            return kw, s[len(kw):]
    if s in ("else", "endif"):
        return s, ""
    return "code", code


def _build_tree(segs):
    pos = 0

    def parse_body(stop):
        nonlocal pos
        body = []
        while pos < len(segs):
            kind, val = segs[pos]
            if kind == "block":
                k, rest = _classify_block(val)
                if k in stop:
                    return body, k, rest
                if k in ("if", "unless"):
                    if re.search(r"\bthen\b", rest):
                        raise Unsupported("statement-level if ... then ... endif")
                    pos += 1
                    cond = _parse_expr(rest)
                    if k == "unless":
                        cond = ("not", cond)
                    branches, else_body = [], None
                    b, term, trest = parse_body({"elsif", "else", "endif"})
                    branches.append((cond, b))
                    while term == "elsif":
                        pos += 1
                        c2 = _parse_expr(trest)
                        b, term, trest = parse_body({"elsif", "else", "endif"})
                        branches.append((c2, b))
                    if term == "else":
                        pos += 1
                        else_body, term, _ = parse_body({"endif"})
                    if term != "endif":
                        raise ParseError("missing {endif}")
                    pos += 1
                    body.append(("if", branches, else_body))
                    continue
                if k in ("elsif", "else", "endif"):
                    raise ParseError(f"unexpected {{{k}}}")
                body.append(("code", _Parser(tokenize(val)).statements()))
            else:
                body.append((kind, val))
            pos += 1
        return body, None, None

    body, term, _ = parse_body(set())
    if term is not None:
        raise ParseError(f"unexpected {{{term}}}")
    return body


def render(text, context):
    """
    Render a PrusaSlicer/OrcaSlicer style G-code template.

    Args:
        text (str): the template.
        context (dict): variable name -> value (scalars or lists).

    Returns:
        str: the rendered text.

    Raises:
        MacroError: if the template uses an undefined variable, an unsupported
            construct, or cannot be parsed or evaluated.
    """
    tree = _build_tree(_split_template(text))
    ev = _Evaluator(context)
    out = []

    def run(body):
        for node in body:
            kind = node[0]
            if kind == "text":
                out.append(node[1])
            elif kind == "legacy":
                out.append(_legacy(ev, node[1]))
            elif kind == "legacy_index":
                name, index = node[1]
                out.append(format_value(ev.eval(("index", ("var", name), _parse_expr(index)))))
            elif kind == "code":
                for st in node[1]:
                    if st[0] == "assign":
                        _assign(ev, *st[1:])
                    else:
                        out.append(format_value(ev.eval(st[1])))
            elif kind == "if":
                for cond, b in node[1]:
                    if _truthy(ev.eval(cond)):
                        run(b)
                        break
                else:
                    if node[2] is not None:
                        run(node[2])

    try:
        run(tree)
    except RecursionError as e:
        raise ParseError("template nested too deeply") from e
    return "".join(out)


def _legacy(ev, name):
    try:
        return format_value(ev.scalar(ev.lookup(name)))
    except MissingVariable:
        # legacy [name_N] addresses element N of a vector
        m = re.match(r"(.+)_(\d+)$", name)
        if m:
            try:
                vec = ev.lookup(m.group(1))
            except MissingVariable:
                vec = None
            if isinstance(vec, list) and int(m.group(2)) < len(vec):
                return format_value(vec[int(m.group(2))])
        raise


def _assign(ev, name, idx, value):
    value = ev.eval(value)
    if idx is None:
        ev.locals[name] = value
        return
    cur = ev.lookup(name)
    vec = list(cur) if isinstance(cur, list) else [cur]
    i = int(_num(ev.eval(idx)))
    if not 0 <= i < len(vec):
        raise EvalError(f"assignment index {i} out of range: {name}")
    vec[i] = value
    ev.locals[name] = vec
