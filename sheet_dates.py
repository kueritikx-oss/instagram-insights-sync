"""スプレッドシートの日付を、年をまたいでも正しい年で読むための部品。

投稿データや KPI の日付は、見た目が「1/1」「3/28 日」で年が出ない。年は値（シリアル値）にだけ
入っている。道具ごとに「今年」「2026年」と決め打ちしていたため、年末に入れた1月の予約が
「2026年1月＝もう過ぎた」と読まれて日付を消されるところだった（2026-12-26 に直した）。

使い分け:
- これからの予定を見る（投稿・振替・照合）: nearest_year / parse_sheet_date
  … 年が無ければ、今日にいちばん近い年とみなす
- 過去の数字を集計する: real_dates に、値（UNFORMATTED_VALUE）で読んだ列をそのまま渡す
  … 値の年を使う。文字で入っていて年が無い行だけ、近くの行の年に合わせる
- 書く時: 「1/1」ではなく iso(d)（2027-01-01）で書く。セルの見た目の形はそのまま残る

同じ中身のファイルを instagram-insights-sync と 事業/utils の両方に置いている。直す時は両方。
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

JST = timezone(timedelta(hours=9))
_EPOCH = date(1899, 12, 30)
_YMD = re.compile(r"^(\d{4})\s*[/\-年.]\s*(\d{1,2})\s*[/\-月.]\s*(\d{1,2})(?!\d)")
_MD = re.compile(r"^(\d{1,2})\s*[/月]\s*(\d{1,2})(?![\d/])")
_NUM = re.compile(r"^\d+(\.\d+)?$")
_MIN_SERIAL = 20000  # 1954年。これより小さい数は日付とみなさない


def _as_date(ref) -> date:
    if ref is None:
        return datetime.now(JST).date()
    return ref.date() if isinstance(ref, datetime) else ref


def nearest_year(month: int, day: int, ref=None) -> int | None:
    """月日だけの日付を、ref（既定は今日）にいちばん近い年とみなす。無い日付なら None。"""
    base = _as_date(ref)
    best = None
    for year in (base.year - 1, base.year, base.year + 1):
        try:
            gap = abs((date(year, month, day) - base).days)
        except ValueError:
            continue
        if best is None or gap < best[0]:
            best = (gap, year)
    return best[1] if best else None


def split_sheet_date(val) -> tuple[int | None, int, int] | None:
    """セルの値を (年 or None, 月, 日) に分ける。日付でなければ None。"""
    if val is None or isinstance(val, bool):
        return None
    text = str(val).strip()
    if not text:
        return None
    if isinstance(val, (int, float)) or _NUM.match(text):
        serial = float(text)
        if serial < _MIN_SERIAL or serial > 100000:
            return None
        d = _EPOCH + timedelta(days=int(serial))
        return d.year, d.month, d.day
    m = _YMD.match(text)
    if m:
        return int(m.group(1)), int(m.group(2)), int(m.group(3))
    m = _MD.match(text)
    if m:
        return None, int(m.group(1)), int(m.group(2))
    return None


def parse_sheet_date(val, ref=None) -> date | None:
    """セルの値を日付にする。年が無ければ ref（既定は今日）にいちばん近い年。"""
    parts = split_sheet_date(val)
    if not parts:
        return None
    year, month, day = parts
    if year is None:
        year = nearest_year(month, day, ref)
        if year is None:
            return None
    try:
        return date(year, month, day)
    except ValueError:
        return None


def real_dates(values, ref=None) -> list[date | None]:
    """値で読んだ日付の列を、上から順に日付にする。年の無い行は、いちばん近い行の年に合わせる。"""
    values = list(values)
    parts = [split_sheet_date(v) for v in values]
    known = {
        i: d for i, (v, p) in enumerate(zip(values, parts))
        if p and p[0] is not None and (d := parse_sheet_date(v))
    }
    out: list[date | None] = []
    for i, (v, p) in enumerate(zip(values, parts)):
        if p is None or p[0] is not None:
            out.append(known.get(i))
            continue
        near = known[min(known, key=lambda k: abs(k - i))] if known else ref
        out.append(parse_sheet_date(v, near))
    return out


def iso(d) -> str:
    """表に書く時の形。年まで入れる。"""
    return d.strftime("%Y-%m-%d")
