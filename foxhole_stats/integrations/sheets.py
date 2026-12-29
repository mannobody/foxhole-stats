"""Append reviewed Discord submissions to one Google Sheets tab per war."""

import json
import re
import sys
import tomllib
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote

import keyring
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import AuthorizedSession
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow, WSGITimeoutError
from keyring.errors import KeyringError
from oauthlib.oauth2 import OAuth2Error
from requests import RequestException

from .sheet_report import MARKER, report_requests
from ..domain.categories import Category
from ..domain.models import FieldResult, JournalResult


SCOPE = "https://www.googleapis.com/auth/spreadsheets"
SERVICE = "foxhole-stats/google-sheets"
HEADER = (
    "player_id", "sender_id", "message_id", "attachment_id", "sha256", "corrections",
    *(category.name for category in Category),
)


class SheetsError(ValueError):
    pass


def connect(config=Path("secrets/sheets.toml"), *, switch_account=False):
    try:
        spreadsheet_id = tomllib.loads(config.read_text(encoding="utf-8"))["spreadsheet_id"]
    except (OSError, KeyError) as exc:
        raise SheetsError(f"Укажите spreadsheet_id в {config}") from exc
    if not isinstance(spreadsheet_id, str) or not re.fullmatch(r"[\w-]+", spreadsheet_id, re.ASCII):
        raise SheetsError(f"Некорректный spreadsheet_id в {config}")
    client_file = config.with_name("google.json")
    try:
        flow = InstalledAppFlow.from_client_secrets_file(
            str(client_file), [SCOPE], autogenerate_code_verifier=True,
        )
    except OSError as exc:
        raise SheetsError(f"Поместите OAuth JSON настольного приложения в {client_file}") from exc
    client_id = flow.client_config["client_id"]
    try:
        cached = keyring.get_password(SERVICE, client_id)
    except KeyringError:
        cached = None
    if cached and not switch_account:
        credentials = Credentials.from_authorized_user_info(
            json.loads(cached), scopes=[SCOPE],
        )
    else:
        try:
            webbrowser.get()
        except webbrowser.Error:
            open_browser = False
        else:
            open_browser = True
        try:
            credentials = flow.run_local_server(
                host="127.0.0.1", port=0, timeout_seconds=180, open_browser=open_browser,
                authorization_prompt_message="Откройте ссылку для входа в Google:\n{url}",
                success_message="Вход выполнен. Можно закрыть вкладку.",
                prompt="select_account consent" if switch_account else "consent",
            )
        except (OAuth2Error, GoogleAuthError, RequestException, WSGITimeoutError) as exc:
            raise SheetsError("Вход в Google не завершён") from exc
        if switch_account:
            # Keep the previous login if the chosen account cannot read this file.
            with WarSheets(spreadsheet_id, AuthorizedSession(credentials)) as sheets:
                sheets.title()
        try:
            keyring.set_password(SERVICE, client_id, credentials.to_json())
        except KeyringError:
            print("Системное хранилище недоступно. При следующем запуске потребуется вход.",
                  file=sys.stderr)
    return WarSheets(spreadsheet_id, AuthorizedSession(credentials))


@dataclass(frozen=True)
class SavedSubmission:
    player_id: int
    sender_id: int
    message_id: int
    attachment_id: int
    sha256: str
    result: JournalResult

    def row(self):
        if self.result.needs_review:
            raise SheetsError("В таблицу можно записать только проверенные результаты")
        corrections = ",".join(f.category.name for f in self.result.fields if f.correction is not None)
        return [
            str(self.player_id), str(self.sender_id), str(self.message_id),
            str(self.attachment_id), self.sha256, corrections,
            *(f.value for f in self.result.fields),
        ]


def _results(rows):
    latest = {}
    for row in rows:
        player = int(row[0])
        source = (int(row[2]), int(row[3]))
        if player not in latest or source > latest[player][0]:
            latest[player] = (source, row)
    results = {}
    for player, (_, row) in latest.items():
        corrected = set(row[5].split(","))
        results[player] = JournalResult(tuple(
            FieldResult(category, value, correction=value if category.name in corrected else None)
            for category, value in zip(Category, row[6:], strict=True)
        ))
    return results


def _additions(existing, submissions):
    sources = {(row[2], row[3]): row for row in existing}
    files = {(row[0], row[4]): row for row in existing}
    pending = []
    for submission in submissions:
        row = submission.row()
        source = (row[2], row[3])
        previous = sources.get(source)
        if previous is not None:
            if previous[:5] != row[:5] or previous[6:] != row[6:]:
                raise SheetsError(
                    f"Конфликт в сообщении {row[2]}, игрок {row[0]}. "
                    f"В таблице {previous[6:]}, после проверки {row[6:]}."
                )
            continue
        same_image = files.get((row[0], row[4]))
        if same_image is not None:
            if same_image[6:] != row[6:]:
                raise SheetsError(
                    f"Для файла игрока {row[0]} уже есть проверенные значения. "
                    f"В таблице {same_image[6:]}, после проверки {row[6:]}."
                )
            row[5] = same_image[5]
        pending.append(row)
        sources[source] = row
        files[row[0], row[4]] = row
    return pending


def _cells(rows):
    return [{"values": [
        {"userEnteredValue": {"stringValue" if isinstance(value, str) else "numberValue": value}}
        for value in row
    ]} for row in rows]


class WarSheets:
    def __init__(self, spreadsheet_id, session):
        self.url = f"https://sheets.googleapis.com/v4/spreadsheets/{spreadsheet_id}"
        self.session = session

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.session.close()

    def title(self):
        return self._request("GET", params={"fields": "properties(title)"})["properties"]["title"]

    def _request(self, method, suffix="", **kwargs):
        try:
            response = self.session.request(method, self.url + suffix, timeout=30, **kwargs)
        except GoogleAuthError as exc:
            raise SheetsError("Google отклонил сессию. Удалите сохранённый вход Foxhole Stats "
                              "из системного хранилища и войдите снова.") from exc
        except RequestException as exc:
            raise SheetsError("Не удалось связаться с Google Sheets. Повторите команду.") from exc
        if not response.ok:
            message = response.json().get("error", {}).get("message", "") if (
                "application/json" in response.headers.get("Content-Type", "")
            ) else ""
            if response.status_code == 403 and message.rstrip(".") == "The caller does not have permission":
                reason = (
                    "Google запретил запись. Проверьте права редактора и защиту вкладки."
                    if method == "POST" else
                    "Google запретил чтение. Проверьте доступ к таблице и ID в secrets/sheets.toml."
                )
                raise SheetsError(f"{reason} (HTTP 403)\nСменить аккаунт можно командой\n"
                                  "./gui.sh --check-sheets --switch-account")
            raise SheetsError(f"Google Sheets HTTP {response.status_code}. {message}")
        return response.json()

    def _read(self, shard, war):
        legacy = f"Foxhole Live-{shard} War {war}"
        short = f"war {war}"
        target = f"{short if shard == 1 else legacy} auto"
        document = self._request("GET", params={"fields": (
            "sheets(properties(sheetId,title,gridProperties(rowCount,columnCount)),"
            "developerMetadata(metadataKey,metadataValue),charts(chartId,spec(altText)))"
        )})
        sheets = {tab["properties"]["title"]: tab for tab in document.get("sheets", [])}
        tabs = {tab["properties"]["title"]: tab["properties"]["sheetId"]
                for tab in document.get("sheets", [])}
        # Match old app titles exactly so a manually maintained "War N" is skipped.
        names = (target, short, legacy) if shard == 1 else (target, legacy)
        matches = [name for name in names if name in tabs]
        if len(matches) > 1:
            titles = ", ".join(f"«{name}»" for name in matches)
            raise SheetsError(f"Есть несколько вкладок для войны №{war}. Проверьте {titles}.")
        if not matches:
            return target, target, None, sheets, []
        title = matches[0]
        data = self._request(
            "GET", "/values/" + quote(f"'{title}'!A:U", safe=""),
            params={"valueRenderOption": "UNFORMATTED_VALUE"},
        ).get("values", [])
        if not data or tuple(data[0]) != HEADER:
            raise SheetsError(f"У вкладки «{title}» другая структура")
        rows = [row for row in data[1:] if row]
        for row in rows:
            if (len(row) != len(HEADER)
                or any(not isinstance(value, str) or not re.fullmatch(r"[1-9][0-9]*", value)
                       for value in row[:4])
                or any(type(value) is not int or value < 0 for value in row[6:])):
                raise SheetsError(f"Проверьте данные во вкладке «{title}»")
        return target, title, tabs[title], sheets, rows

    def load(self, shard, war):
        _, title, _, _, rows = self._read(shard, war)
        if not rows:
            raise SheetsError(f"В таблице ещё нет результатов для «{title}»")
        return _results(rows)

    def sync(self, shard, war, submissions, *, names=None):
        return self._write(self._read(shard, war), submissions, names)

    async def sync_with_names(self, shard, war, submissions, names, fetch_names):
        import asyncio

        snapshot = await asyncio.to_thread(self._read, shard, war)
        existing = snapshot[-1]
        missing = {int(row[0]) for row in existing} - names.keys()
        if missing:
            names.update(await fetch_names(missing))
        return await asyncio.to_thread(self._write, snapshot, submissions, names)

    def _write(self, snapshot, submissions, names):
        target, title, sheet_id, sheets, existing = snapshot
        ids = {tab["properties"]["sheetId"] for tab in sheets.values()}

        def allocate_id():
            number = next(n for n in range(1, len(ids) + 2) if n not in ids)
            ids.add(number)
            return number

        pending = _additions(existing, submissions)
        requests = []
        if title != target:
            requests.append({"updateSheetProperties": {
                "properties": {"sheetId": sheet_id, "title": target},
                "fields": "title",
            }})
        if pending:
            rows = pending
            if sheet_id is None:
                sheet_id = allocate_id()
                requests.append({"addSheet": {"properties": {
                    "sheetId": sheet_id, "title": target,
                    "gridProperties": {"columnCount": len(HEADER), "frozenRowCount": 1},
                }}})
                rows = [HEADER, *pending]
            requests.append({"appendCells": {
                "sheetId": sheet_id, "rows": _cells(rows), "fields": "userEnteredValue",
            }})
        results = _results(existing + pending)
        if names is not None and results:
            summary = target + " · топ"
            tab = next((item for name, item in sheets.items()
                        if name.casefold() == summary.casefold()), None)
            if tab and not any(meta.get("metadataKey") == MARKER
                               and meta.get("metadataValue") == summary
                               for meta in tab.get("developerMetadata", [])):
                raise SheetsError(f"Вкладка «{summary}» уже занята. Переименуйте её.")
            report_id = tab["properties"]["sheetId"] if tab else allocate_id()
            requests.extend(report_requests(report_id, summary, tab, results, names, _cells))
        if requests:
            self._request("POST", ":batchUpdate", json={"requests": requests})
        return target, len(pending), results
