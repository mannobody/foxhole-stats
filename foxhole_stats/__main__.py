"""Read local Foxhole screenshots."""

import argparse
import sys
from pathlib import Path

from PIL import Image

from .domain.models import JournalResult
from .journal import NeedsReview, recognize_journal


def review(result: JournalResult) -> JournalResult:
    for field in result.fields:
        if not field.needs_review:
            continue
        print(f"? {field.category} — {field.reason}")
        if field.detected is not None:
            print(f"Предположение программы — {field.detected}")
        while True:
            try:
                text = input("Введите число или нажмите Enter, чтобы пропустить > ").strip()
            except EOFError:
                return result
            if not text:
                break
            if text.isdecimal():
                try:
                    result = result.correct(field.category, int(text))
                    break
                except ValueError:
                    pass
            print("Введите целое неотрицательное число без разделителей.")
    return result


def show_result(result: JournalResult, interactive: bool, show_scores: bool) -> bool:
    """Return whether any fields still need review."""
    if interactive:
        result = review(result)
    for field in result.fields:
        scores = ""
        if show_scores and field.min_score is not None and field.min_gap is not None:
            scores = f" [сходство {field.min_score:.3f}, отрыв {field.min_gap:.3f}]"
        if field.needs_review:
            print(f"  ? {field.category} — {field.reason}{scores}", file=sys.stderr)
            continue
        note = " (вручную)" if field.correction is not None else ""
        print(f"  {field.category}: {field.value}{note}{scores}")
    return result.needs_review


def main():
    if len(sys.argv) == 1:
        from .ui import launch
        return launch()
    parser = argparse.ArgumentParser(description="Распознать журнал активности Foxhole")
    parser.add_argument("images", nargs="+", type=Path)
    parser.add_argument("--review", action="store_true", help="исправить спорные поля вручную")
    parser.add_argument("--scores", action="store_true", help="показать оценки распознавания")
    args = parser.parse_args()
    failed = False
    for path in args.images:
        try:
            with Image.open(path) as image:
                result = recognize_journal(image)
        except (OSError, NeedsReview) as exc:
            print(f"{path} — требуется проверка. {exc}", file=sys.stderr)
            failed = True
            continue
        print(path)
        failed |= show_result(result, args.review, args.scores)
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
