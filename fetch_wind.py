import csv
import json
import os
import re
import ssl
import urllib.request

URL = "https://service.taipower.com.tw/data/opendata/apply/file/d006001/001.json"
# 使用絕對路徑確保從任何資料夾執行或排程時，CSV 都會固定存在專案資料夾內
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_FILE = os.path.join(BASE_DIR, "taipower_wind.csv")


def clean_html(text):
    """移除欄位中可能夾雜的 HTML 標籤與多餘空白"""
    return re.sub(r"<[^>]+>", "", str(text)).strip()


def get_last_timestamp(filepath):
    """讀取 CSV 最後一筆的資料更新時間，用來判斷是否重複"""
    if not os.path.exists(filepath):
        return None
    with open(filepath, "r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
        if len(rows) > 1:
            return rows[-1][0]
    return None

import time
from urllib.error import URLError


def fetch_json_with_retry(url, headers, ctx, retries=3, timeout=30):
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                return json.loads(resp.read().decode("utf-8-sig"))
        except (TimeoutError, URLError, ssl.SSLError) as exc:
            last_err = exc
            print(f"第 {attempt}/{retries} 次連線逾時或失敗：{exc}")
            if attempt < retries:
                time.sleep(3 * attempt)
    raise last_err

def main():
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        ),
        "Referer": "https://data.gov.tw/",
        "Accept": "application/json, */*; q=0.8",
        "Accept-Language": "zh-TW,zh;q=0.9,en-US;q=0.8,en;q=0.7",
    }
    req = urllib.request.Request(URL, headers=headers)
    with urllib.request.urlopen(req, timeout=20, context=ctx) as resp:
        data = json.loads(resp.read().decode("utf-8-sig"))

    # 1. 取得台電官方資料更新時間（例如 2026-12-11T10:50:00）
    timestamp = clean_html(data.get("DateTime", ""))
    if not timestamp:
        print("找不到 DateTime 時間戳記，略過本次執行。")
        return

    # 2. 比對時間戳記去重（同一時段資料不重複寫入）
    if get_last_timestamp(CSV_FILE) == timestamp:
        print(f"資料尚未更新（{timestamp}），跳過寫入。")
        return

    # 3. 篩選「風力」各機組資料（排除「小計」列）
    rows_to_add = []
    for row in data.get("aaData", []):
        unit_type = clean_html(row.get("機組類型", ""))
        unit_name = clean_html(row.get("機組名稱", ""))
        if "風力" in unit_type and not unit_name.startswith("小計"):
            rows_to_add.append([
                timestamp,
                unit_type,
                unit_name,
                clean_html(row.get("裝置容量(MW)", "")),
                clean_html(row.get("淨發電量(MW)", "")),
                clean_html(row.get("淨發電量/裝置容量比(%)", "")),
                clean_html(row.get("備註", "")),
            ])

    if not rows_to_add:
        print("本次未找到風力機組資料。")
        return

    # 4. 邊抓邊存（附加模式寫入 CSV）
    file_exists = os.path.exists(CSV_FILE)
    with open(CSV_FILE, "a", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow([
                "資料時間", "機組類型", "機組名稱",
                "裝置容量(MW)", "淨發電量(MW)", "發電比(%)", "備註"
            ])
        writer.writerows(rows_to_add)

    print(f"成功寫入 {len(rows_to_add)} 筆風力機組資料（{timestamp}）。")


if __name__ == "__main__":
    main()