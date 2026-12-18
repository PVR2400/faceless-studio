"""SymPy verification of lesson maths — catches wrong steps before they are
voiced and shown to students.

Every math item on the board is parsed from its mathtext LaTeX into SymPy
and checked:

- arithmetic: every `=` in a line must hold numerically
  (`5^2 + 3 = 25 + 3 = 28`), including after substituting values defined
  earlier on the board (`a = 1, b = -5, c = 6` → `b^2 - 4ac = 1`);
- algebra: `A = B` with both sides in the same variables must be an identity
  (`(a+b)^2 = a^2 + 2ab + b^2`);
- solving steps (on "steps"/"question" slides): every solution of a line must
  also satisfy the previous equation in that variable
  (`x^2 - 5x + 6 = 0` → `(x-3)(x+2) = 0` is flagged: −2 is not a root);
  answers `x = 3` are substituted back into the equation;
- simplification steps: a bare expression must equal the bare expression
  on the line before it.

It is deliberately conservative: anything it cannot parse or decide
(inequalities, geometry notation, units, multi-variable relations) is
"unchecked", never an error. π-approximations (22/7, 3.14) and rounded
decimals are accepted.

Result per math item: item["check"] = {"status": "ok"|"error"|"unchecked", "msg": str}.
"""
from __future__ import annotations

import random
import re

STEP_TYPES = {"steps", "question"}

_SEP = re.compile(
    r"\\Rightarrow|\\Leftrightarrow|\\implies|\\therefore|\\qquad|\\quad|;|,"
    r"|\\mathrm\{\s*(?:or|and)\s*\}|\\text\{\s*(?:or|and)\s*\}|\bor\b|\band\b|లేదా|మరియు"
)
_UNCHECKABLE = re.compile(
    r"\\(?:leq|geq|le|ge|neq|ne|angle|triangle|parallel|perp|cong|sim|in|subset|cup|cap|infty|int|sum|lim|log|ln)\b"
    r"|[<>≤≥≠∠△∥]|[\u0C00-\u0C7F]"
)
_GREEK = ("alpha", "beta", "gamma", "theta", "phi", "lambda", "mu", "sigma", "omega", "delta")


# ---------------------------------------------------------------- LaTeX -> SymPy

def _group(s: str, i: int) -> tuple[str, int]:
    """Argument starting at s[i]: a {...} group (balanced) or a single token."""
    while i < len(s) and s[i] == " ":
        i += 1
    if i >= len(s):
        return "", i
    if s[i] == "{":
        depth, j = 0, i
        while j < len(s):
            if s[j] == "{":
                depth += 1
            elif s[j] == "}":
                depth -= 1
                if depth == 0:
                    return s[i + 1:j], j + 1
            j += 1
        raise ValueError("unbalanced braces")
    if s[i] == "\\":
        m = re.match(r"\\[A-Za-z]+", s[i:])
        if m:
            return m.group(0), i + len(m.group(0))
    return s[i], i + 1


def _convert(s: str) -> str:
    """mathtext LaTeX (no $) -> a sympy-parsable string."""
    out, i = [], 0
    while i < len(s):
        c = s[i]
        if s.startswith(("\\frac", "\\dfrac", "\\tfrac"), i):
            i = s.index("frac", i) + 4
            a, i = _group(s, i)
            b, i = _group(s, i)
            out.append(f"(({_convert(a)})/({_convert(b)}))")
        elif s.startswith("\\sqrt", i):
            i += 5
            n = None
            if i < len(s) and s[i] == "[":
                j = s.index("]", i)
                n, i = s[i + 1:j], j + 1
            a, i = _group(s, i)
            out.append(f"root(({_convert(a)}),({_convert(n)}))" if n else f"sqrt({_convert(a)})")
        elif c == "^":
            a, i = _group(s, i + 1)
            if a.strip() in ("\\circ", "o"):
                out.append("*(pi/180)")
            else:
                out.append(f"**({_convert(a)})")
        elif c == "_":
            # x_1, a_{10}, S_n -> one distinct symbol (registered in parse()).
            a, i = _group(s, i + 1)
            if out and re.fullmatch(r".*[A-Za-z]", out[-1]):
                out[-1] = out[-1][:-1] + f"{out[-1][-1]}SUB{re.sub(r'[^A-Za-z0-9]', '', a)}"
            else:
                raise ValueError("subscript")
        elif c == "\\":
            m = re.match(r"\\([A-Za-z]+)", s[i:])
            name = m.group(1) if m else ""
            i += len(name) + 1
            if name in ("times", "cdot"):
                out.append("*")
            elif name == "div":
                out.append("/")
            elif name == "pi":
                out.append(" pi ")
            elif name in _GREEK:
                out.append(f" {name} ")
            elif name in ("sin", "cos", "tan", "cot", "sec", "csc"):
                out.append(f" {name}")
            elif name in ("left", "right", "displaystyle", ",", ""):
                continue
            elif name in ("mathrm", "mathbf", "mathit", "text"):
                a, i = _group(s, i)
                word = re.sub(r"[^A-Za-z0-9]", "", a)
                if not word:
                    raise ValueError("text in math")
                out.append(f" {word} ")
            elif name == "circ":
                out.append("*(pi/180)")
            else:
                raise ValueError(f"unsupported \\{name}")
        elif c in "{}":
            out.append("(" if c == "{" else ")")
            i += 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _pre(tex: str) -> str:
    s = tex.strip().strip("$").strip()
    for a, b in {"−": "-", "–": "-", "×": "\\times ", "÷": "\\div ", "·": "\\cdot ", "²": "^2", "³": "^3",
                 "π": "\\pi ", "θ": "\\theta ", "√": "\\sqrt", "\\!": "", "\\,": " ", "\\;": " ", "\\ ": " "}.items():
        s = s.replace(a, b)
    # sin^2 θ  ->  (sin θ)^2 ;  sin 30° -> sin(30°)
    s = re.sub(r"\\(sin|cos|tan)\s*\^\s*\{?2\}?\s*(\\?[A-Za-z]+)", r"(\\\1(\2))^2", s)
    s = re.sub(r"\\(sin|cos|tan)\s*\{?\s*(\d+(?:\.\d+)?)\s*\}?\s*\^\s*\{?\s*\\circ\s*\}?", r"\\\1((\2)^\\circ)", s)
    return s


def parse(tex: str):
    """One side of a relation -> sympy expression (ValueError if unsupported)."""
    from sympy import Symbol, pi
    from sympy.parsing.sympy_parser import (
        convert_xor,
        implicit_multiplication_application,
        parse_expr,
        standard_transformations,
    )

    s = _convert(_pre(tex)).strip()
    if not s or re.search(r"[^\w\s+\-*/().^,]", s):
        raise ValueError("unsupported characters")
    # Only Greek names are pre-declared: other names are left to the parser,
    # which splits "2ab" into 2*a*b (implicit multiplication).
    ns = {g: Symbol(g) for g in _GREEK}
    # Plain letters are always variables (not sympy's S, E, I, N, O, Q).
    ns.update({ch: Symbol(ch) for ch in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"})
    for name in set(re.findall(r"[A-Za-z]SUB[A-Za-z0-9]+", s)):
        ns[name] = Symbol(name.replace("SUB", "_"))
    ns["pi"] = pi
    try:
        e = parse_expr(s, local_dict=ns,
                       transformations=standard_transformations + (implicit_multiplication_application, convert_xor))
    except Exception as ex:  # noqa: BLE001 — any parse failure = uncheckable
        raise ValueError(f"parse: {ex}") from None
    if not hasattr(e, "free_symbols"):
        raise ValueError("not an expression")
    return e


# ---------------------------------------------------------------- numeric helpers

def _decimals(tex: str) -> int:
    ds = [len(m) for m in re.findall(r"\d\.(\d+)", tex)]
    return max(ds) if ds else 0


def _num(e) -> complex | None:
    try:
        v = complex(e.evalf(30))
        return v if v == v else None
    except Exception:
        return None


def _close(a, b, tol: float) -> bool:
    """a == b numerically, accepting π ≈ 22/7 or 3.14 (Indian textbooks)."""
    from sympy import Rational, pi

    for sub in (None, Rational(22, 7), Rational(314, 100)):
        x, y = (a, b) if sub is None else (a.subs(pi, sub), b.subs(pi, sub))
        va, vb = _num(x), _num(y)
        if va is None or vb is None:
            return False
        if abs(va - vb) <= tol * max(1.0, abs(vb)):
            return True
    return False


def _identity(a, b) -> bool:
    """a ≡ b for all values (random-point test; exact enough for school algebra)."""
    syms = sorted(a.free_symbols | b.free_symbols, key=str)
    rng = random.Random(7)
    hits = 0
    for _ in range(6):
        pt = {s: rng.uniform(0.3, 2.7) for s in syms}
        va, vb = _num(a.subs(pt)), _num(b.subs(pt))
        if va is None or vb is None:
            continue
        if abs(va - vb) > 1e-7 * max(1.0, abs(vb)):
            return False
        hits += 1
    return hits >= 3


def _solutions(lhs, rhs, s) -> list | None:
    """Roots of lhs = rhs in s (polynomial / rational only), None if unsupported."""
    from sympy import Poly, solve, together

    num, den = together(lhs - rhs).as_numer_denom()
    try:
        if Poly(num, s).degree() > 4:  # school maths; keeps solve() fast
            return None
    except Exception:
        return None
    try:
        roots = solve(num, s)
    except Exception:
        return None
    return [r for r in roots if _num(den.subs(s, r)) not in (None, 0)]


def _satisfies(eq, s, val) -> bool:
    lhs, rhs = eq
    a, b = lhs.subs(s, val), rhs.subs(s, val)
    return _close(a, b, 1e-6)


def _fmt(e) -> str:
    from sympy import nsimplify

    try:
        return str(nsimplify(e)).replace("**", "^").replace("*", "·").replace("sqrt", "√")
    except Exception:
        return str(e)


# ---------------------------------------------------------------- statements

def _statements(tex: str) -> list[str]:
    parts = [p.strip() for p in _SEP.split(tex.strip().strip("$")) if p and p.strip()]
    out, last_lhs = [], None
    for p in parts:
        if "=" not in p and last_lhs and re.fullmatch(r"-?[\d.\\{}a-z/ ]+", p):
            p = f"{last_lhs} = {p}"  # "x = 2, 3" -> "x = 3"
        if "=" in p:
            last_lhs = p.split("=")[0].strip()
        out.append(p)
    return out


def _variants(stmt: str) -> list[str]:
    if "\\pm" in stmt:
        return [stmt.replace("\\pm", "+"), stmt.replace("\\pm", "-")]
    if "\\mp" in stmt:
        return [stmt.replace("\\mp", "-"), stmt.replace("\\mp", "+")]
    return [stmt]


class _State:
    """What the board has established so far on one slide."""

    def __init__(self):
        self.env: dict = {}          # symbol -> value defined on the board (a = 1, D = 1 …)
        self.eq: dict = {}           # symbol -> (lhs, rhs) latest equation in that unknown
        self.prev_expr = None        # last bare expression (simplification chains)


def _check_statement(stmt: str, st: _State, stepwise: bool, base_eq: dict, new_eqs: list) -> tuple[int, list[str]]:
    """Returns (verified_count, errors). Equations are compared with
    `base_eq` (the board before this line), so "x-3=0 or x-2=0" branches
    are each checked against the previous line, not against each other."""
    from sympy import Symbol

    rel = "\\approx" if "\\approx" in stmt else "="
    tol_exact = 1e-9
    verified, errors = 0, []
    variants = _variants(stmt)
    sol_sets = []
    for v in variants:
        sides = [p for p in v.split(rel)]
        if any(not p.strip() for p in sides):
            raise ValueError("empty side")
        exprs = [parse(p) for p in sides]
        d = _decimals(v)
        tol = max(tol_exact, 0.6 * 10 ** (-d) if d else tol_exact)
        if rel == "\\approx":
            tol = max(tol, 0.01)
        subst = [e.subs(st.env) for e in exprs]

        if len(exprs) == 1:
            e = subst[0]
            if stepwise and st.prev_expr is not None:
                p = st.prev_expr
                if not e.free_symbols and not p.free_symbols:
                    if _close(p, e, tol):
                        verified += 1
                    else:
                        errors.append(f"{_fmt(e)} does not equal the previous line ({_fmt(p)})")
                elif e.free_symbols and e.free_symbols == p.free_symbols:
                    if _identity(p, e):
                        verified += 1
                    else:
                        errors.append("this expression is not equal to the previous line")
            st.prev_expr = e
            continue
        st.prev_expr = None

        # Board definitions: "a = 1", "D = b^2 - 4ac = 1" — a name that is not
        # an unknown being solved gets a value; the rest of the chain is checked.
        lone = exprs[0] if isinstance(exprs[0], Symbol) else None
        last_val = subst[-1]
        defining = lone is not None and not last_val.free_symbols and lone not in base_eq

        # Each `=` in a chain: decide what kind of claim it is.
        eq_pair = None
        for k in range(1 if defining else 0, len(subst) - 1):
            a, b = subst[k], subst[k + 1]
            fa, fb = a.free_symbols, b.free_symbols
            if not fa and not fb:
                if _close(a, b, tol):
                    verified += 1
                else:
                    errors.append(f"{_fmt(a)} ≠ {_fmt(b)}")
            elif fa == fb or not fa or not fb:
                if _identity(a, b):
                    verified += 1  # sin²θ + cos²θ = 1, (a+b)² = a² + 2ab + b²
                elif k == 0:
                    eq_pair = (a, b)  # a genuine equation (solved below)
                elif fa == fb and eq_pair is None:
                    # LHS = RHS-chain: the chain must transform RHS correctly.
                    errors.append(f"{_fmt(a)} is not equal to {_fmt(b)}")
            # different variables on each side (substituting values): not decidable

        if defining:
            st.env[lone] = last_val
            continue
        if eq_pair is None:
            continue
        a, b = eq_pair
        syms = (a.free_symbols | b.free_symbols)
        if len(syms) >= 2 and a.free_symbols == b.free_symbols and len(subst) == 2:
            # Same 2+ letters on both sides (a formula like (a-b)² = …) but
            # not equal for all values: almost surely a wrong identity.
            errors.append(f"{_fmt(exprs[0])} = {_fmt(exprs[1])} is not true for all values")
            continue
        if len(syms) != 1:
            continue
        s = next(iter(syms))
        sols = _solutions(a, b, s)
        if sols is None:
            continue
        sol_sets.append((s, sols))
        prev = base_eq.get(s)
        if stepwise and prev is not None:
            bad = [r for r in sols if not _satisfies(prev, s, r)]
            if bad:
                errors.append(
                    f"{s} = {', '.join(_fmt(r) for r in bad)} fits this line but not the previous equation"
                )
            else:
                verified += 1
        is_answer = lone is not None and lone == s and not last_val.free_symbols
        if not is_answer:
            new_eqs.append((s, (a, b)))
    return verified, errors


def check_item(tex: str, st: _State, stepwise: bool) -> dict:
    """Check one math line against the board state; updates the state."""
    if _UNCHECKABLE.search(tex):
        st.prev_expr = None
        return {"status": "unchecked", "msg": "not checkable automatically"}
    verified, errors = 0, []
    base_eq, new_eqs = dict(st.eq), []
    try:
        for stmt in _statements(tex):
            v, e = _check_statement(stmt, st, stepwise, base_eq, new_eqs)
            verified += v
            errors += e
        # One new equation in a variable replaces the previous one; several
        # (branches "x-3=0 or x-2=0") keep the joint equation from before.
        for sym in {s for s, _ in new_eqs}:
            mine = [eq for s, eq in new_eqs if s == sym]
            if len(mine) == 1:
                st.eq[sym] = mine[0]
    except (ValueError, TypeError, ZeroDivisionError, RecursionError) as ex:
        st.prev_expr = None
        return {"status": "unchecked", "msg": f"not checkable automatically ({str(ex)[:60]})"}
    except Exception as ex:  # noqa: BLE001 — sympy internals: never break a lesson
        st.prev_expr = None
        return {"status": "unchecked", "msg": f"not checkable automatically ({type(ex).__name__})"}
    if errors:
        return {"status": "error", "msg": "; ".join(dict.fromkeys(errors))[:300]}
    if verified:
        return {"status": "ok", "msg": f"{verified} check(s) passed"}
    return {"status": "unchecked", "msg": "nothing to verify on this line"}


def check_lesson(lesson: dict) -> dict:
    """Verify every math item (mutates item["check"]). Returns the summary
    {"ok": n, "error": n, "unchecked": n}."""
    summary = {"ok": 0, "error": 0, "unchecked": 0}
    for slide in lesson.get("slides") or []:
        st = _State()
        stepwise = slide.get("type") in STEP_TYPES
        for it in slide.get("items") or []:
            if it.get("kind") != "math" or not it.get("show"):
                it.pop("check", None)
                continue
            if not stepwise:
                st = _State()  # points/summary lines are independent facts
            res = check_item(it["show"], st, stepwise)
            it["check"] = res
            summary[res["status"]] += 1
    return summary


def issues(lesson: dict) -> list[dict]:
    """Flagged items for the review panel."""
    out = []
    for i, slide in enumerate(lesson.get("slides") or []):
        for j, it in enumerate(slide.get("items") or []):
            chk = it.get("check") or {}
            if chk.get("status") == "error":
                out.append({"slide": i, "item": j, "slide_title": slide.get("title") or "",
                            "show": it.get("show") or "", "note": it.get("note") or "",
                            "say": it.get("say") or "", "msg": chk.get("msg") or ""})
    return out


def summarize(lesson: dict) -> dict:
    summary = {"ok": 0, "error": 0, "unchecked": 0}
    for slide in lesson.get("slides") or []:
        for it in slide.get("items") or []:
            st = (it.get("check") or {}).get("status")
            if st in summary:
                summary[st] += 1
    return summary
