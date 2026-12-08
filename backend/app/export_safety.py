"""Cells of exported sheets (CSV and Excel).

A name typed into Nuqati (a driver, a plate, a site) may begin with =, +, - or @. A spreadsheet program would run it as a formula
when a manager opens the export. Such a cell is written with a leading apostrophe, which the program shows as plain text.
"""

RISKY_START = ('=', '+', '-', '@', '\t', '\r')


def safe_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(RISKY_START):
        return "'" + value
    return value


def safe_row(row):
    return [safe_cell(value) for value in row]
