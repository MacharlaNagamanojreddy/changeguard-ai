"""Which functions and classes a change touches."""

from app.analysis.code_parser import ParsedFile, Symbol


def _touched(symbols: list[Symbol], lines: set[int]) -> set[str]:
    """Names of the innermost symbols containing each changed line."""
    names = set()
    for line in lines:
        enclosing = [s for s in symbols if s.start <= line <= s.end]
        if enclosing:
            names.add(min(enclosing, key=lambda s: s.end - s.start).name)
    return names


def changed_symbols(
    head: ParsedFile | None,
    base: ParsedFile | None,
    added: set[int],
    removed: set[int],
) -> list[dict]:
    head_by_name = {s.name: s for s in head.symbols} if head else {}
    base_by_name = {s.name: s for s in base.symbols} if base else {}
    names = _touched(head.symbols if head else [], added)
    names |= _touched(base.symbols if base else [], removed)

    result = []
    for name in sorted(names):
        new, old = head_by_name.get(name), base_by_name.get(name)
        symbol = new or old
        if symbol is None:
            continue
        if new is None:
            change = "removed"
        elif old is None and base is not None:
            change = "added"
        else:
            change = "modified"
        result.append(
            {
                "name": name,
                "kind": symbol.kind,
                "change": change,
                "complexity": symbol.complexity,
                "lines": [symbol.start, symbol.end],
                "signature_changed": bool(new and old and new.signature != old.signature),
            }
        )
    return result
