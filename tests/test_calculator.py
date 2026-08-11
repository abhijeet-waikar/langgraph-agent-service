from app.graph.tools import calculator


def test_basic_arithmetic() -> None:
    assert calculator.invoke({"expression": "2 + 2"}) == "4"
    assert calculator.invoke({"expression": "12.5 * 3"}) == "37.5"
    assert calculator.invoke({"expression": "2 ** 10"}) == "1024"


def test_operator_precedence_and_parens() -> None:
    assert calculator.invoke({"expression": "(2 + 3) * 4"}) == "20"


def test_unary_minus() -> None:
    assert calculator.invoke({"expression": "-5 + 10"}) == "5"


def test_rejects_non_arithmetic_input() -> None:
    # These would be genuine code-execution vectors under a naive eval() -
    # the safe AST walker must refuse all of them, not silently no-op.
    dangerous_inputs = [
        "__import__('os').system('echo pwned')",
        "().__class__.__bases__[0]",
        "open('/etc/passwd').read()",
        "[x for x in range(10)]",
    ]
    for expr in dangerous_inputs:
        result = calculator.invoke({"expression": expr})
        assert "Could not evaluate" in result
