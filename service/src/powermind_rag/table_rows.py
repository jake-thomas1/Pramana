"""Rebuild tables from the position of each word on a PDF page.

PDFs often list text in an order that separates row labels from their values. Reading
words by position keeps every row together, and every value under its column heading.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

MAX_TABLE_CHARS = 1200
MAX_HEADING_ROWS = 7
MAX_GAP_ROWS = 4
_NUMBER = re.compile(r"[(<₹~]?-?\d[\d,.]*%?\)?|-|–")
_PERIOD = re.compile(
    r"\b(?:FY|[QH][1-4])[-\s]?\d{2,4}\b|\b\d{2}[-./]\d{2}[-./]\d{4}\b"
    r"|\b(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[-\s]\d{2,4}\b",
    re.IGNORECASE,
)


@dataclass
class Cell:
    text: str
    x0: float
    x1: float

    @property
    def center(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def is_number(self) -> bool:
        return bool(_NUMBER.fullmatch(self.text))


@dataclass
class Row:
    y: float
    cells: list[Cell] = field(default_factory=list)

    @property
    def numbers(self) -> list[Cell]:
        return [cell for cell in self.cells if cell.is_number]

    @property
    def has_values(self) -> bool:
        return len(self.numbers) >= 2

    @property
    def is_period_heading(self) -> bool:
        return not self.numbers and sum(bool(_PERIOD.search(cell.text)) for cell in self.cells) >= 2


def page_rows(words: list[tuple]) -> list[Row]:
    """Group words into rows, then into cells wherever there is a wide gap."""
    lines: list[tuple[float, list[tuple]]] = []
    for word in sorted(words, key=lambda item: ((item[1] + item[3]) / 2, item[0])):
        middle, height = (word[1] + word[3]) / 2, word[3] - word[1]
        if lines and abs(middle - lines[-1][0]) < height * 0.45:
            lines[-1][1].append(word)
        else:
            lines.append((middle, [word]))
    rows = []
    for y, line in lines:
        row = Row(y)
        for x0, y0, x1, y1, text, *_ in sorted(line):
            if row.cells and x0 - row.cells[-1].x1 <= max(6, (y1 - y0) * 0.8):
                row.cells[-1].text += f" {text}"
                row.cells[-1].x1 = max(x1, row.cells[-1].x1)
            else:
                row.cells.append(Cell(text, x0, x1))
        rows.append(row)
    return rows


def _is_above(heading: Row, rows: list[Row]) -> bool:
    """True if a heading sits over the same columns, not over a table alongside."""
    numbers = [cell for row in rows for cell in row.numbers]
    left, right = min(cell.x0 for cell in numbers), max(cell.x1 for cell in numbers)
    periods = [cell for cell in heading.cells if _PERIOD.search(cell.text)]
    return sum(left - 10 <= cell.center <= right + 10 for cell in periods) * 2 > len(periods)


def split_tables(rows: list[Row]) -> list[list[Row]]:
    """Find runs of rows with values, including the headings above them."""
    value_rows = [index for index, row in enumerate(rows) if row.has_values]
    if len(value_rows) < 3:
        return []
    periods = [index for index, row in enumerate(rows) if row.is_period_heading]
    # Charts print their periods under the bars. Splitting there would part values from labels.
    headings_on_top = bool(periods) and periods[0] < value_rows[0]
    groups: list[list[int]] = [[value_rows[0]]]
    for index in value_rows[1:]:
        previous = groups[-1][-1]
        new_heading = headings_on_top and any(
            previous < period < index and _is_above(rows[period], [rows[item] for item in groups[-1]])
            for period in periods
        )
        if new_heading or index - previous > MAX_GAP_ROWS + 1:
            groups.append([])
        groups[-1].append(index)
    tables = []
    last_end = -1
    for position, group in enumerate(groups):
        start = max(last_end + 1, group[0] - MAX_HEADING_ROWS)
        end = group[-1]
        if not headings_on_top:
            limit = groups[position + 1][0] if position + 1 < len(groups) else len(rows)
            end = max([end, *(period for period in periods if end < period <= min(end + MAX_GAP_ROWS + 2, limit - 1))])
        tables.append(rows[start : end + 1])
        last_end = end
    return tables


def _is_chart(rows: list[Row]) -> bool:
    """Charts have their period labels under the values, tables above them."""
    first_value = next(index for index, row in enumerate(rows) if row.has_values)
    period = next((index for index, row in enumerate(rows) if row.is_period_heading), None)
    return period is not None and period > first_value


def _columns(rows: list[Row], chart: bool) -> list[float]:
    """Centers of the value columns. In a chart, lone values and period labels have columns too."""
    values = [cell for row in rows if row.has_values for cell in row.numbers]
    left, right = min(cell.x0 for cell in values), max(cell.x1 for cell in values)
    periods = [
        cell for row in rows if chart and row.is_period_heading for cell in row.cells if _PERIOD.search(cell.text)
    ]
    if periods:
        left, right = min(left, *(cell.x0 for cell in periods)), max(right, *(cell.x1 for cell in periods))
    lone = [] if not chart else [cell for row in rows if not row.has_values for cell in row.numbers if left <= cell.center <= right]
    numbers = sorted([*values, *lone, *periods], key=lambda cell: cell.center)
    widths = sorted(cell.x1 - cell.x0 for cell in values)
    tolerance = max(8.0, widths[len(widths) // 2] * 0.7)
    clusters: list[list[float]] = []
    for cell in numbers:
        if clusters and cell.center - sum(clusters[-1]) / len(clusters[-1]) <= tolerance:
            clusters[-1].append(cell.center)
        else:
            clusters.append([cell.center])
    return [sum(cluster) / len(cluster) for cluster in clusters]


def render_table(
    rows: list[Row], title: str = "", max_chars: int | None = MAX_TABLE_CHARS, chart: bool | None = None
) -> list[str]:
    """Write a table as text, repeating its headings whenever it has to be split."""
    columns = _columns(rows, _is_chart(rows) if chart is None else chart)
    first_value = min(min(cell.x0 for row in rows if row.has_values for cell in row.numbers), columns[0])
    last_value = max(max(cell.x1 for row in rows if row.has_values for cell in row.numbers), columns[-1])
    lines = []
    for row in rows:
        slots = [""] * (len(columns) + 1)
        remarks = []
        for cell in row.cells:
            slot = 0
            if cell.x0 >= last_value and not cell.is_number:
                # Text to the right of every value, such as a remark, must not join the last value.
                remarks.append(cell.text)
                continue
            if cell.is_number or cell.center >= first_value:
                slot = 1 + min(range(len(columns)), key=lambda index: abs(columns[index] - cell.center))
            slots[slot] = f"{slots[slot]} {cell.text}".strip()
        slots += [" ".join(remarks)] if remarks else []
        # A line of prose or a title is not a table row.
        lines.append(slots[0] if not any(slots[1:]) else "| " + " | ".join(slots) + " |")
    first = next(index for index, row in enumerate(rows) if row.has_values)
    heading = ([title] if title and title not in lines[:first] else []) + lines[:first]
    parts: list[str] = []
    current: list[str] = []
    label = period = ""
    for row, line in zip(rows[first:], lines[first:]):
        if current and max_chars and len("\n".join([*heading, *current, line])) > max_chars:
            parts.append("\n".join([*heading, *current]))
            carried = [period, label] if row.numbers else [period]
            current = [item for item in dict.fromkeys(carried) if item]
        current.append(line)
        if row.is_period_heading:
            period = line
        if not row.numbers:
            label = line
    parts.append("\n".join([*heading, *current]))
    return parts


def extract_tables(page) -> tuple[list[str], list[tuple[float, float]]]:
    """Table texts for a PyMuPDF page, and the vertical range each table covers."""
    rows = page_rows(page.get_text("words"))
    tables = split_tables(rows)
    if not tables:
        return [], []
    title = _page_title(page)
    texts = [
        text for table in tables for text in render_table(_periods_on_top(table), title, chart=_is_chart(table))
    ]
    return texts, [(table[0].y - 2, table[-1].y + 2) for table in tables]


def _page_title(page) -> str:
    """The line in the largest type, as long as it reads like a title."""
    best, best_size = "", 0.0
    for block in page.get_text("dict").get("blocks", []):
        for line in block.get("lines", []):
            text = " ".join("".join(span["text"] for span in line["spans"]).split())
            size = max((span["size"] for span in line["spans"]), default=0)
            if size > best_size and 12 <= len(text) <= 80 and sum(char.isalpha() for char in text) > 8:
                best, best_size = text, size
    return best


def _periods_on_top(rows: list[Row]) -> list[Row]:
    """Charts print their periods under the bars, where they are easily matched to the wrong value."""
    if not _is_chart(rows):
        return rows
    first_value = next(index for index, row in enumerate(rows) if row.has_values)
    period = next(index for index, row in enumerate(rows) if row.is_period_heading)
    # A single total often stands above the first full row of bars.
    while first_value and rows[first_value - 1].numbers:
        first_value -= 1
    return [*rows[:first_value], rows[period], *rows[first_value:period], *rows[period + 1 :]]


def page_layout_text(page) -> str:
    """The whole page from top to bottom, with tables lined up under their headings."""
    rows = page_rows(page.get_text("words"))
    lines: list[str] = []
    next_row = 0
    for table in split_tables(rows):
        start = next(index for index in range(next_row, len(rows)) if rows[index] is table[0])
        lines += [" | ".join(cell.text for cell in row.cells) for row in rows[next_row:start]]
        lines += render_table(_periods_on_top(table), max_chars=None, chart=_is_chart(table))
        next_row = start + len(table)
    lines += [" | ".join(cell.text for cell in row.cells) for row in rows[next_row:]]
    return "\n".join(lines)
