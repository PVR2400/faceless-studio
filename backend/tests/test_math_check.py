"""SymPy maths verification of lesson steps (app/services/math_check.py)."""
import asyncio

import pytest

from app.services.lesson_slides import normalize_lesson
from app.services.math_check import check_lesson, issues, parse


def _check(typ, shows):
    lesson = {"slides": [{"type": typ, "title": "t", "items": [{"kind": "math", "show": s} for s in shows]}]}
    check_lesson(lesson)
    return [(it["check"]["status"], it["check"]["msg"]) for it in lesson["slides"][0]["items"]]


def _statuses(typ, shows):
    return [s for s, _ in _check(typ, shows)]


def test_correct_factorisation_passes_end_to_end():
    st = _statuses("steps", [
        "x^2 - 5x + 6 = 0",
        "x^2 - 3x - 2x + 6 = 0",
        "x(x-3) - 2(x-3) = 0",
        "(x-3)(x-2) = 0",
        "x - 3 = 0 \\quad \\mathrm{or} \\quad x - 2 = 0",
        "x = 3, 2",
        "3^2 - 5(3) + 6 = 9 - 15 + 6 = 0",
        "\\mathrm{LHS} = 2^2 - 5(2) + 6 = 0 = \\mathrm{RHS}",
    ])
    assert "error" not in st
    assert st[1:7] == ["ok"] * 6


def test_wrong_factorisation_is_flagged():
    res = _check("steps", ["x^2 - 5x + 6 = 0", "(x-3)(x+2) = 0"])
    assert res[1][0] == "error" and "-2" in res[1][1]


def test_quadratic_formula_with_board_values():
    ok = _statuses("steps", [
        "2x^2 - 7x + 3 = 0", "a = 2, b = -7, c = 3", "D = b^2 - 4ac = 49 - 24 = 25",
        "x = \\frac{-b \\pm \\sqrt{D}}{2a}", "x = \\frac{7 \\pm 5}{4}", "x = 3 \\quad \\mathrm{or} \\quad x = \\frac{1}{2}",
    ])
    assert "error" not in ok and ok[2:] == ["ok"] * 4
    bad = _check("steps", ["2x^2 - 7x + 3 = 0", "a = 2, b = -7, c = 3", "D = b^2 - 4ac = 49 - 24 = 35",
                           "x = 3 \\quad x = \\frac{1}{3}"])
    assert bad[2] == ("error", "25 ≠ 35")
    assert bad[3][0] == "error" and "1/3" in bad[3][1]


def test_arithmetic_trig_and_textbook_approximations():
    st = _check("steps", [
        "\\frac{3}{4} + \\frac{1}{2} = \\frac{5}{4}",
        "2^5 = 30",
        "\\pi r^2 = \\frac{22}{7} \\times 7 \\times 7 = 154",
        "\\sqrt{2} \\approx 1.414",
        "\\sin 30^\\circ = \\frac{1}{2}",
        "\\sin^2\\theta + \\cos^2\\theta = 1",
        "\\cos 60^\\circ = \\frac{\\sqrt{3}}{2}",
    ])
    assert [s for s, _ in st] == ["ok", "error", "ok", "ok", "ok", "ok", "error"]
    assert st[1][1] == "32 ≠ 30"


def test_linear_and_simplification_steps():
    assert _statuses("steps", ["3x + 5 = 20", "3x = 20 - 5 = 15", "x = \\frac{15}{3}", "x = 5"])[1:] == ["ok"] * 3
    assert _statuses("steps", ["3x + 5 = 20", "3x = 25"])[1] == "error"
    assert _statuses("steps", ["(x+2)^2 - 4", "x^2 + 4x", "x(x+5)"]) == ["unchecked", "ok", "error"]


def test_subscripts_are_distinct_variables():
    st = _statuses("steps", ["a = 3, d = 4", "a_n = a + (n-1)d", "a_{10} = 3 + 9 \\times 4 = 39",
                             "S_n = \\frac{n}{2}(2a + (n-1)d)", "S_{10} = 5(6 + 36) = 210"])
    assert "error" not in st and st[2] == "ok" and st[4] == "ok"


def test_points_are_independent_and_uncheckable_is_never_an_error():
    st = _statuses("points", [
        "(a+b)^2 = a^2 + 2ab + b^2", "(a-b)^2 = a^2 - 2ab + b^2 + 1", "a^2 + b^2 = c^2",
        "\\mathrm{Area} = \\pi r^2", "x \\neq 0", "\\angle A = 90^\\circ", "ax^2 + bx + c = 0",
        "x = \\frac{-b \\pm \\sqrt{b^2 - 4ac}}{2a}", "\\log 100 = 2", "\\begin{matrix}1\\end{matrix}",
    ])
    assert st[0] == "ok" and st[1] == "error"
    assert set(st[2:]) == {"unchecked"}


def test_parse_handles_unicode_and_sympy_letter_names():
    assert str(parse("x² − 5x")) == "x**2 - 5*x"
    assert parse("S + E + I").free_symbols  # plain letters, not sympy's S/E/I


def test_checks_survive_normalize_and_issues_lists_them():
    lesson = {"slides": [{"type": "steps", "title": "T", "say": "", "items": [
        {"kind": "math", "show": "x^2 = 9", "say": "a"}, {"kind": "math", "show": "x = 4", "say": "b"}]}]}
    check_lesson(lesson)
    again = normalize_lesson(lesson)
    assert again["slides"][0]["items"][1]["check"]["status"] == "error"
    found = issues(again)
    assert found and found[0]["slide"] == 0 and found[0]["item"] == 1 and found[0]["say"] == "b"


def test_auto_fix_replaces_flagged_slide_and_keeps_original_if_worse(monkeypatch):
    from app.services import claude_client
    from app.services.claude_client import LessonFixResult
    from app.workers import script_job

    async def _nolog(*a, **k):
        return None

    monkeypatch.setattr(script_job, "_log", _nolog)
    lesson = normalize_lesson({"slides": [{"type": "steps", "title": "T", "say": "", "items": [
        {"kind": "math", "show": "x^2 - 5x + 6 = 0", "say": "a"},
        {"kind": "math", "show": "(x-3)(x+2) = 0", "say": "b"}]}]})

    def fixer(items):
        async def _fix(request, **kw):
            assert request[0]["index"] == 0 and request[0]["problems"]
            assert all("check" not in it for it in request[0]["slide"]["items"])
            return LessonFixResult.model_validate({"slides": [{"index": 0, "slide": {
                "type": "steps", "title": "T", "say": "", "items": items}}]})
        return _fix

    good = [{"kind": "math", "show": "x^2 - 5x + 6 = 0", "note": "", "say": "a"},
            {"kind": "math", "show": "(x-3)(x-2) = 0", "note": "", "say": "b fixed"}]
    monkeypatch.setattr(claude_client, "fix_lesson_math", fixer(good))
    out = asyncio.run(script_job._verify_lesson_math(None, None, lesson, "te-IN", "10", "maths"))
    assert out["slides"][0]["items"][1]["say"] == "b fixed" and not issues(out)

    worse = [{"kind": "math", "show": "x^2 - 5x + 6 = 0", "note": "", "say": "a"},
             {"kind": "math", "show": "(x-1)(x+2) = 0", "note": "", "say": "b"},
             {"kind": "math", "show": "2 + 2 = 5", "note": "", "say": "c"}]
    monkeypatch.setattr(claude_client, "fix_lesson_math", fixer(worse))
    out = asyncio.run(script_job._verify_lesson_math(None, None, lesson, "te-IN", "10", "maths"))
    assert out["slides"][0]["items"][1]["show"] == "$(x-3)(x+2) = 0$"
    assert len(issues(out)) == 1


@pytest.mark.parametrize("tex", ["\\frac{1}{0} = 2", "x^{x^{x}} = 3", "((((", "\\sqrt[3]{27} = 3"])
def test_odd_input_never_crashes(tex):
    st = _statuses("steps", ["x = 1", tex])
    assert st[1] in ("ok", "error", "unchecked")
