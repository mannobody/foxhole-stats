"""Google Sheets summary for the latest reviewed result of each player."""

from ..domain.categories import Category as C


METRICS = (
    ("Урон по пехоте", (C.ENEMY_DAMAGE,)),
    ("Урон по технике", (C.ENEMY_STRUCTURE_DAMAGE,)),
    ("Медики", (C.HEALING,)),
    ("Стройка", (C.BUILDING, C.REPAIR)),
    ("Логи", (C.SUPPLIES_DELIVERED,)),
)
MARKER = "foxhole_stats_report"
HEADER_ROW = 31
WIDTHS = [175, 130, 145, 95, 95, 105, 55] + [155, 95] * 5


def report_rows(results, names):
    players = []
    for player, result in results.items():
        values = {field.category: field.value for field in result.fields}
        players.append([names.get(player) or str(player), *(
            sum(values[key] for key in keys) for _, keys in METRICS
        )])
    players.sort(key=lambda row: row[0].casefold())
    rankings = [sorted(players, key=lambda row: -row[col]) for col in range(1, 6)]
    yield ["Игрок", *(label for label, _ in METRICS), "Топ",
           *(item for label, _ in METRICS for item in (label, "Очки"))]
    for index, player in enumerate(players):
        row = [*player, index + 1]
        for col, ranking in enumerate(rankings, 1):
            row.extend((ranking[index][0], ranking[index][col]))
        yield row


def report_requests(sheet_id, title, tab, results, names, cells):
    size = HEADER_ROW + 1 + len(results)
    if tab is None:
        yield {"addSheet": {"properties": {
            "sheetId": sheet_id, "title": title,
            "gridProperties": {"rowCount": size, "columnCount": len(WIDTHS),
                               "frozenRowCount": 1, "hideGridlines": True},
        }}}
        yield {"createDeveloperMetadata": {"developerMetadata": {
            "metadataKey": MARKER, "metadataValue": title, "visibility": "DOCUMENT",
            "location": {"sheetId": sheet_id},
        }}}
    else:
        grid = tab["properties"]["gridProperties"]
        for dimension, count, needed in (("ROWS", grid["rowCount"], size),
                                         ("COLUMNS", grid["columnCount"], len(WIDTHS))):
            if count < needed:
                yield {"appendDimension": {"sheetId": sheet_id, "dimension": dimension,
                                           "length": needed - count}}
    for col, width in enumerate(WIDTHS):
        yield {"updateDimensionProperties": {
            "range": {"sheetId": sheet_id, "dimension": "COLUMNS",
                      "startIndex": col, "endIndex": col + 1},
            "properties": {"pixelSize": width}, "fields": "pixelSize",
        }}

    def area(start, end):
        return {"sheetId": sheet_id, "startRowIndex": start, "endRowIndex": end,
                "startColumnIndex": 0, "endColumnIndex": len(WIDTHS)}

    rows = cells(report_rows(results, names))
    old_size = tab["properties"]["gridProperties"]["rowCount"] if tab else size
    yield {"updateCells": {"range": area(HEADER_ROW, max(size, old_size)),
                           "rows": rows, "fields": "userEnteredValue"}}
    yield {"updateCells": {"range": area(0, 1), "fields": "userEnteredValue",
                           "rows": cells([[title, "Игроков", len(results), "Стройка = постройка + ремонт"]])}}
    for index in (0, HEADER_ROW):
        yield {"repeatCell": {
            "range": area(index, index + 1),
            "cell": {"userEnteredFormat": {
                "backgroundColor": {"red": .08, "green": .21, "blue": .28},
                "textFormat": {"bold": True, "foregroundColor": {"red": 1, "green": 1, "blue": 1}},
            }}, "fields": "userEnteredFormat(backgroundColor,textFormat)",
        }}

    def source(col):
        block = dict(area(HEADER_ROW + 1, size), startColumnIndex=col, endColumnIndex=col + 1)
        return {"sourceRange": {"sources": [block]}}

    charts = {chart["spec"].get("altText"): chart["chartId"]
              for chart in (tab or {}).get("charts", [])}
    for i, (label, _) in enumerate(METRICS):
        key = f"{MARKER}_{i}"
        spec = {"title": label, "altText": key, "pieChart": {
            "domain": source(0), "series": source(i + 1),
            "legendPosition": "RIGHT_LEGEND", "threeDimensional": True,
        }}
        if key in charts:
            yield {"updateChartSpec": {"chartId": charts[key], "spec": spec}}
        else:
            yield {"addChart": {"chart": {"spec": spec, "position": {"overlayPosition": {
                "anchorCell": {"sheetId": sheet_id, "rowIndex": 1 + 15 * (i // 3),
                               "columnIndex": (0, 5, 11)[i % 3]},
                "widthPixels": 620, "heightPixels": 305,
            }}}}}
