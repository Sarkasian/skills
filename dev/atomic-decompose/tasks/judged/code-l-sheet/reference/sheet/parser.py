"""Parsing a token list into an expression tree."""
import re

CELL = re.compile(r"^[A-Z]{1,3}[1-9][0-9]*$")
COMPARE = ("=", "<>", "<", "<=", ">", ">=")


class _Parser:
    def __init__(self, tokens):
        self.tokens = list(tokens)
        self.i = 0

    def peek(self, kind=None, text=None):
        if self.i >= len(self.tokens):
            return False
        k, t = self.tokens[self.i]
        return (kind is None or k == kind) and (text is None or t == text)

    def take(self, kind, text=None):
        if not self.peek(kind, text):
            raise ValueError(f"expected {text or kind} at token {self.i}")
        self.i += 1
        return self.tokens[self.i - 1][1]

    def binary(self, below, ops):
        node = below()
        while self.peek("op") and self.tokens[self.i][1] in ops:
            op = self.take("op")
            node = ("bin", op, node, below())
        return node

    def expr(self):
        return self.binary(self.concat, COMPARE)

    def concat(self):
        return self.binary(self.additive, ("&",))

    def additive(self):
        return self.binary(self.term, ("+", "-"))

    def term(self):
        return self.binary(self.power, ("*", "/"))

    def power(self):
        node = self.unary()
        if self.peek("op", "^"):
            self.take("op")
            node = ("bin", "^", node, self.power())
        return node

    def unary(self):
        if self.peek("op", "-"):
            self.take("op")
            return ("neg", self.unary())
        return self.primary()

    def primary(self):
        if self.peek("number"):
            return ("num", float(self.take("number")))
        if self.peek("string"):
            return ("str", self.take("string"))
        if self.peek("lparen"):
            self.take("lparen")
            node = self.expr()
            self.take("rparen")
            return node
        if self.peek("name"):
            name = self.take("name")
            if self.peek("lparen"):
                self.take("lparen")
                args = []
                if not self.peek("rparen"):
                    args.append(self.expr())
                    while self.peek("comma"):
                        self.take("comma")
                        args.append(self.expr())
                self.take("rparen")
                return ("call", name, args)
            if not CELL.match(name):
                raise ValueError(f"unknown name {name}")
            if self.peek("colon"):
                self.take("colon")
                other = self.take("name")
                if not CELL.match(other):
                    raise ValueError(f"not a cell name: {other}")
                return ("range", name, other)
            return ("cell", name)
        raise ValueError(f"unexpected end or token at {self.i}")


def parse(tokens):
    p = _Parser(tokens)
    node = p.expr()
    if p.i != len(p.tokens):
        raise ValueError(f"unexpected token at {p.i}")
    return node
