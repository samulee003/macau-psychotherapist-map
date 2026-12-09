#!/usr/bin/env python3
"""
validate.py — 校驗 data.json 的完整性與一致性。

檢查項目：
    1. 結構完整性（必填欄位）
    2. 缺座標的地點（需人工補）
    3. 孤立的關聯（practice 指向不存在的 therapist/location）
    4. 重複的治療師 / 地點
    5. 座標是否落在澳門合理範圍
    6. 分類是否合法
    7. （可選）與基準線比較的資料漂移守衛：
       --baseline <舊 data.json 路徑>
       若治療師或地點數量相較基準線驟減超過 30%，判定為採集異常
       （如官網改版導致解析失敗），以錯誤退出，阻止自動更新覆蓋好資料。
    8. （可選）與統計局官方年度人數交叉比對：
       設定環境變數 DSEC_APPCODE 即自動啟用（--no-official 可關閉）。
       呼叫 data.gov.mo 開放數據 API（統計暨普查局 KeyIndicator「心理治療師」），
       取最新年度人數與 data.json 的治療師數比較，落差超過 25% 時發出警告。
       只發警告、不判錯誤：官方數字是年度統計，口徑（統計時點、是否含
       已註銷者）與名冊快照不同，小幅落差是常態。API 失敗時同樣只略過。

非零退出碼代表有錯誤；警告不影響退出碼。
"""

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data" / "data.json"

MACAO_BBOX = {
    "lng_min": 113.52, "lng_max": 113.60,
    "lat_min": 22.10, "lat_max": 22.22,
}
VALID_CATEGORIES = {"hospital", "med_center", "psych_center", "social", "university", "gov", "other"}


# 資料漂移守衛：數量相較基準線驟減超過此比例即判定採集異常
DRIFT_MAX_DROP_RATIO = 0.30


def check_drift(baseline_path, therapists, locations):
    """與基準線比較數量，回傳錯誤訊息清單（正常時為空）。"""
    errors = []
    path = Path(baseline_path)
    if not path.exists():
        # 無基準線（如首次執行）不視為錯誤
        print(f"[validate] 基準線不存在，略過漂移檢查: {path}")
        return errors

    try:
        old = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as e:
        print(f"[validate] 基準線讀取失敗，略過漂移檢查: {e}")
        return errors

    for label, old_count, new_count in [
        ("治療師", len(old.get("therapists", [])), len(therapists)),
        ("地點", len(old.get("locations", [])), len(locations)),
    ]:
        if old_count == 0:
            continue
        if new_count == 0:
            errors.append(f"資料漂移：{label} 數量歸零（基準線 {old_count}），採集很可能失敗")
        elif (old_count - new_count) / old_count > DRIFT_MAX_DROP_RATIO:
            errors.append(
                f"資料漂移：{label} 數量由 {old_count} 驟減至 {new_count}"
                f"（超過 {int(DRIFT_MAX_DROP_RATIO * 100)}% 上限），疑似官網改版導致解析異常"
            )
    return errors


# 官方人數交叉比對：統計暨普查局 KeyIndicator API（data.gov.mo 開放數據）
# 只接受 POST；GET 會回 404 "API not found"。
# APPCODE 屬憑證，只能來自環境變數／GitHub Secrets，嚴禁寫進程式碼。
OFFICIAL_API_URL = "https://dsec.apigateway.data.gov.mo/public/KeyIndicator/Psychotherapist"
OFFICIAL_MAX_DIFF_RATIO = 0.25


def fetch_official_count(appcode, timeout=20):
    """呼叫統計局 API，回傳 (年度字串, 人數)。失敗時拋出例外，由呼叫端轉成警告。"""
    req = urllib.request.Request(
        OFFICIAL_API_URL,
        data=b"",
        method="POST",
        headers={"Authorization": f"APPCODE {appcode}"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    return parse_official_count(payload)


def parse_official_count(payload):
    """從 API 回應取出最新年度的 (periodString, 人數)。格式不符時拋 ValueError。"""
    if not payload.get("success"):
        raise ValueError(f"API 回報失敗: {payload.get('errorMessage')}")
    values = (payload.get("value") or {}).get("values") or []
    latest = None
    for v in values:
        m = re.match(r"^(\d{4})", str(v.get("periodString", "")))
        try:
            count = int(str(v.get("value", "")).replace(",", ""))
        except ValueError:
            continue  # 該年度無數值（如 "-"）則跳過
        if m and (latest is None or int(m.group(1)) > latest[0]):
            latest = (int(m.group(1)), v["periodString"], count)
    if latest is None:
        raise ValueError("API 回應中沒有可用的年度數值")
    return latest[1], latest[2]


def compare_official(local_count, official_count, period):
    """比較本地與官方人數，回傳警告訊息清單（落差在容許範圍內時為空）。"""
    if official_count <= 0:
        return []
    diff = local_count - official_count
    if abs(diff) / official_count > OFFICIAL_MAX_DIFF_RATIO:
        return [
            f"治療師數 {local_count} 與統計局官方 {period} 人數 {official_count} "
            f"相差 {diff:+d}（超過 {int(OFFICIAL_MAX_DIFF_RATIO * 100)}%），請確認名冊是否完整"
        ]
    return []


def main():
    parser = argparse.ArgumentParser(description="校驗 data.json")
    parser.add_argument("--baseline", help="舊版 data.json 路徑，啟用資料漂移守衛")
    parser.add_argument("--no-official", action="store_true",
                        help="即使設定了 DSEC_APPCODE 也不與統計局官方人數比對")
    args = parser.parse_args()

    if not DATA.exists():
        print(f"[validate] ✗ 找不到 {DATA}")
        sys.exit(2)

    data = json.loads(DATA.read_text(encoding="utf-8"))
    therapists = data.get("therapists", [])
    locations = data.get("locations", [])
    practices = data.get("practices", [])

    errors = []
    warnings = []

    t_ids = {t["id"] for t in therapists}
    l_ids = {l["id"] for l in locations}

    # 1. 治療師必填欄位
    for t in therapists:
        if not t.get("id"):
            errors.append(f"治療師缺 id: {t}")
        if not t.get("nameZh") and not t.get("nameEn"):
            warnings.append(f"治療師無姓名: {t.get('id')}")
        if t.get("id"):
            tid = t["id"]
            if sum(1 for x in therapists if x.get("id") == tid) > 1:
                errors.append(f"治療師 id 重複: {tid}")

    # 2. 地點必填欄位 + 座標
    seen_loc = set()
    for l in locations:
        if not l.get("id"):
            errors.append(f"地點缺 id: {l}")
            continue
        if l["id"] in seen_loc:
            errors.append(f"地點 id 重複: {l['id']}")
        seen_loc.add(l["id"])

        if not l.get("name"):
            warnings.append(f"地點缺名稱: {l['id']}")
        if not l.get("addressZh"):
            warnings.append(f"地點缺地址: {l['id']} ({l.get('name')})")

        has_coord = l.get("lng") is not None and l.get("lat") is not None
        if not has_coord:
            warnings.append(f"地點缺座標（無法在地圖顯示）: {l['id']} — {l.get('name')}")
        else:
            try:
                lng, lat = float(l["lng"]), float(l["lat"])
            except (TypeError, ValueError):
                errors.append(
                    f"地點座標格式不合法: {l['id']} — ({l.get('lng')},{l.get('lat')})"
                )
            else:
                if not (MACAO_BBOX["lng_min"] <= lng <= MACAO_BBOX["lng_max"]
                        and MACAO_BBOX["lat_min"] <= lat <= MACAO_BBOX["lat_max"]):
                    errors.append(
                        f"地點座標超出澳門範圍: {l['id']} — ({lng},{lat})"
                    )

        if l.get("category") not in VALID_CATEGORIES:
            errors.append(f"地點分類不合法: {l['id']} category={l.get('category')}")

    # 3. 關聯完整性
    for p in practices:
        if p.get("therapistId") not in t_ids:
            errors.append(f"關聯指向不存在的治療師: {p.get('therapistId')}")
        if p.get("locationId") not in l_ids:
            errors.append(f"關聯指向不存在的地點: {p.get('locationId')}")

    # 4. 無關聯的孤兒
    locs_in_practice = {p["locationId"] for p in practices}
    therapists_in_practice = {p["therapistId"] for p in practices}
    for l in locations:
        if l["id"] not in locs_in_practice:
            warnings.append(f"地點無任何治療師關聯: {l['id']} — {l.get('name')}")
    for t in therapists:
        if t["id"] not in therapists_in_practice:
            warnings.append(f"治療師無任何執業地點: {t.get('id')} — {t.get('nameZh')}")

    # 5. 資料漂移守衛（僅在提供 --baseline 時執行）
    if args.baseline:
        errors.extend(check_drift(args.baseline, therapists, locations))

    # 6. 與統計局官方人數交叉比對（僅在有 DSEC_APPCODE 時執行，只發警告）
    official_line = None
    appcode = os.environ.get("DSEC_APPCODE", "").strip()
    if appcode and not args.no_official:
        try:
            period, official = fetch_official_count(appcode)
        except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as e:
            warnings.append(f"統計局官方人數 API 呼叫失敗，略過比對: {e}")
        else:
            official_line = f"  統計局官方心理治療師人數（{period}）: {official}"
            warnings.extend(compare_official(len(therapists), official, period))

    # 報告
    print("=" * 56)
    print("  data.json 校驗報告")
    print("=" * 56)
    stats = data.get("meta", {}).get("stats", {})
    print(f"  治療師: {len(therapists)}  地點: {len(locations)}  關聯: {len(practices)}")
    geocoded = sum(1 for l in locations if l.get("lng") is not None)
    print(f"  已定位地點: {geocoded}/{len(locations)}")
    if official_line:
        print(official_line)
    print("-" * 56)

    if errors:
        print(f"\n✗ 錯誤 ({len(errors)}):")
        for e in errors:
            print(f"  • {e}")

    if warnings:
        print(f"\n⚠ 警告 ({len(warnings)}):")
        for w in warnings:
            print(f"  • {w}")

    if not errors and not warnings:
        print("\n✓ 一切正常，無錯誤無警告。")
    elif not errors:
        print(f"\n✓ 無錯誤（{len(warnings)} 項警告可忽略或後續處理）")

    print("=" * 56)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
