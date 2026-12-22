"""Rechnen für die Analyse: ein sicherer Taschenrechner und die Prüfung, woher eine Zahl stammt.

Ein Sprachmodell verrechnet sich und erfindet Zahlen. Darum rechnet hier die App, und jeder Betrag in einer Antwort muss aus den
Daten, der Frage, einer benannten Annahme oder einer dieser Rechnungen kommen.
"""
import ast
import math
import operator
import re

from . import review

FUNCTIONS = {"sqrt": math.sqrt, "log": math.log, "exp": math.exp, "abs": abs, "min": min, "max": max, "round": round}
OPERATORS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.Pow: operator.pow}
# Tage, Wochen, Monate und Prozent braucht jede Rechnung.
FREE = {100, 365, 52, *range(13)}


class Wrong(ValueError):
    """Mit einem englischen Hinweis für das Modell."""


class Ledger:
    """Alle Zahlen, die in einem Gespräch schon belegt sind."""

    def __init__(self):
        self.known: set[float] = set()
        self.assumptions: dict[str, float] = {}

    def learn(self, data) -> None:
        for n in review._numbers(data):
            self.known.add(n)
            # Anteile von 0 bis 1 stehen in der Antwort als Prozent.
            if 0 < n <= 1:
                self.known.add(n * 100)

    def hear(self, text: str) -> None:
        """Zahlen aus der Frage, in deutscher und englischer Schreibweise."""
        for found in re.findall(r"\d[\d.,]*", text):
            for thousands, point in ((".", ","), (",", ".")):
                try:
                    self.known.add(float(found.rstrip(".,").replace(thousands, "").replace(point, ".")))
                except ValueError:
                    continue

    def assume(self, name: str, value: float) -> None:
        self.assumptions[name] = value
        self.known.add(abs(value))

    def has(self, value: float, places: int) -> bool:
        """Richtig gerundet zählt als dieselbe Zahl. Ab 1.000 darf auch auf Hunderter und höher gerundet sein, zwei Stellen bleiben."""
        value, slack = abs(value), .5 * 10 ** -places
        if not places and value >= 1000:
            digits = str(int(value))
            slack *= 10 ** min(len(digits) - len(digits.rstrip("0")), len(digits) - 2)
        return any(abs(value - k) <= slack + 1e-6 for k in self.known)

    def unproven(self, text: str, lang: str) -> list[str]:
        """Beträge und Prozente im Text, die nirgends herkommen."""
        out = []
        for m in review.AMOUNTS[lang].finditer(text):
            found = next(g for g in m.groups() if g)
            plain = found.replace(".", "").replace(",", ".") if lang == "de" else found.replace(",", "")
            if not self.has(float(plain), len(plain.partition(".")[2])):
                out.append(m[0].strip())
        return out

    def _may_use(self, value: float) -> bool:
        if value in FREE:
            return True
        places = len(f"{value:.10f}".rstrip("0").partition(".")[2])
        # 7 % kommt in Rechnungen auch als 0,07 oder 1,07 vor, 30 % Verlust als 0,7.
        return any(self.has(v, max(0, p)) for v, p in ((value, places), (value * 100, places - 2), ((value - 1) * 100, places - 2), ((1 - value) * 100, places - 2)))

    def calculate(self, expression: str) -> float:
        try:
            result = self._value(ast.parse(expression.strip(), mode="eval").body)
        except Wrong:
            raise
        except (SyntaxError, TypeError, ValueError, ArithmeticError, RecursionError, MemoryError):
            raise Wrong("This is not a valid calculation. Use numbers, + - * / **, brackets and " + ", ".join(FUNCTIONS) + ".") from None
        if isinstance(result, complex) or not math.isfinite(result):
            raise Wrong("The result is not a finite number.")
        result = round(result, 4)
        self.learn(result)
        return result

    def _value(self, node) -> float:
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            if not self._may_use(node.value):
                raise Wrong(f"{node.value} is neither in the data nor in the question. Read it with a tool first, or name it under assumptions.")
            # Als Kommazahl, damit eine riesige Potenz abbricht, statt den Server zu beschäftigen.
            return float(node.value)
        if isinstance(node, ast.BinOp) and type(node.op) in OPERATORS:
            return OPERATORS[type(node.op)](self._value(node.left), self._value(node.right))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub | ast.UAdd):
            value = self._value(node.operand)
            return -value if isinstance(node.op, ast.USub) else value
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FUNCTIONS and not node.keywords:
            args = [self._value(a) for a in node.args]
            return float(round(args[0], int(args[1])) if node.func.id == "round" and len(args) == 2 else FUNCTIONS[node.func.id](*args))
        raise Wrong("Only numbers, + - * / **, brackets and " + ", ".join(FUNCTIONS) + " are possible.")
