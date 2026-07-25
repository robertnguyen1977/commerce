"""Đăng bài tự động lên Fanpage Facebook theo lịch trong Google Sheet.

Cách hoạt động:
- Đọc các dòng trong Google Sheet lịch đăng bài (cột: Tuần, Ngày đăng, Giờ đăng,
  Kênh, Chủ đề, Format, Tiêu đề bài, Caption, Hashtag, Gợi ý ảnh/video,
  Trạng thái, Reach, Engagement, ER%, Inbox, Ghi chú).
- Với mỗi dòng có Trạng thái = "Chờ đăng" và thời điểm đăng (Ngày đăng + Giờ
  đăng) đã đến (nằm trong khung [now - POST_WINDOW_MINUTES, now]), đăng bài
  lên Fanpage qua Facebook Graph API rồi cập nhật lại Trạng thái + Ghi chú
  trong Sheet để không đăng trùng lần sau.
- Facebook Graph API chỉ cho phép app đăng bài tự động lên Trang (Page), không
  hỗ trợ đăng lên Trang cá nhân. Với các dòng có Kênh = "Cả 2", script chỉ
  đăng lên Fanpage và ghi chú nhắc chia sẻ thủ công sang trang cá nhân.
- Chạy định kỳ (khuyến nghị mỗi 15 phút) bằng cron/GitHub Actions để bắt đúng
  các khung giờ đăng rải rác trong tuần.

Xem README.md trong thư mục này để biết cách cấu hình.
"""

import json
import os
import sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import gspread
import requests
from google.oauth2.service_account import Credentials

TIMEZONE = ZoneInfo(os.environ.get("POST_TIMEZONE", "Asia/Ho_Chi_Minh"))
WINDOW_MINUTES = int(os.environ.get("POST_WINDOW_MINUTES", "20"))
DRY_RUN = os.environ.get("DRY_RUN", "false").lower() == "true"

SHEET_ID = os.environ["GOOGLE_SHEET_ID"]
FB_PAGE_ID = os.environ["FACEBOOK_PAGE_ID"]
FB_PAGE_ACCESS_TOKEN = os.environ["FACEBOOK_PAGE_ACCESS_TOKEN"]
GRAPH_API_VERSION = os.environ.get("FACEBOOK_GRAPH_API_VERSION", "v21.0")

STATUS_PENDING = "Chờ đăng"
STATUS_POSTED = "Đã đăng"
STATUS_FAILED = "Lỗi đăng"

COLUMNS = [
    "Tuần", "Ngày đăng", "Giờ đăng", "Kênh", "Chủ đề", "Format",
    "Tiêu đề bài", "Caption", "Hashtag", "Gợi ý ảnh/video", "Trạng thái",
    "Reach", "Engagement", "ER%", "Inbox", "Ghi chú",
]
COL_INDEX = {name: i + 1 for i, name in enumerate(COLUMNS)}


def get_sheet():
    creds_json = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON")
    scopes = ["https://www.googleapis.com/auth/spreadsheets"]
    if creds_json:
        creds = Credentials.from_service_account_info(json.loads(creds_json), scopes=scopes)
    else:
        creds_path = os.environ["GOOGLE_SERVICE_ACCOUNT_FILE"]
        creds = Credentials.from_service_account_file(creds_path, scopes=scopes)
    client = gspread.authorize(creds)
    return client.open_by_key(SHEET_ID).sheet1


def parse_scheduled_time(ngay_dang, gio_dang):
    ngay_dang = ngay_dang.strip()
    gio_dang = gio_dang.strip()
    if not ngay_dang or not gio_dang:
        return None
    if ":" not in gio_dang:
        gio_dang = f"{gio_dang}:00"
    try:
        dt = datetime.strptime(f"{ngay_dang} {gio_dang}", "%d/%m/%Y %H:%M")
    except ValueError:
        return None
    return dt.replace(tzinfo=TIMEZONE)


def build_message(row):
    parts = [str(row.get("Tiêu đề bài", "")).strip()]
    caption = str(row.get("Caption", "")).strip()
    if caption:
        parts.append(caption)
    hashtag = str(row.get("Hashtag", "")).strip()
    if hashtag:
        parts.append(hashtag.replace("\\#", "#"))
    return "\n\n".join(p for p in parts if p)


def post_to_facebook_page(message):
    url = f"https://graph.facebook.com/{GRAPH_API_VERSION}/{FB_PAGE_ID}/feed"
    resp = requests.post(
        url,
        data={"message": message, "access_token": FB_PAGE_ACCESS_TOKEN},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def main():
    sheet = get_sheet()
    records = sheet.get_all_records(expected_headers=COLUMNS)
    now = datetime.now(TIMEZONE)
    window_start = now - timedelta(minutes=WINDOW_MINUTES)

    posted = 0
    for idx, row in enumerate(records, start=2):  # dòng 1 là header
        status = str(row.get("Trạng thái", "")).strip()
        if status != STATUS_PENDING:
            continue

        kenh = str(row.get("Kênh", "")).strip()
        if kenh not in ("Fanpage", "Cả 2"):
            continue

        scheduled_at = parse_scheduled_time(
            str(row.get("Ngày đăng", "")), str(row.get("Giờ đăng", ""))
        )
        if scheduled_at is None:
            continue
        if not (window_start <= scheduled_at <= now):
            continue

        message = build_message(row)
        if not message:
            continue

        print(f"[Dòng {idx}] Đăng bài: {row.get('Tiêu đề bài')!r} (lịch {scheduled_at:%d/%m/%Y %H:%M})")
        if DRY_RUN:
            print("  DRY_RUN=true -> bỏ qua gọi Facebook API")
            continue

        try:
            result = post_to_facebook_page(message)
            post_id = result.get("id", "")
            post_url = f"https://www.facebook.com/{post_id}" if post_id else ""
            note = f"Đăng lúc {now:%d/%m/%Y %H:%M} - {post_url}"
            if kenh == "Cả 2":
                note += " | Cần tự chia sẻ thủ công sang trang cá nhân"
            sheet.update_cell(idx, COL_INDEX["Trạng thái"], STATUS_POSTED)
            sheet.update_cell(idx, COL_INDEX["Ghi chú"], note)
            posted += 1
        except requests.HTTPError as exc:
            error_detail = exc.response.text if exc.response is not None else str(exc)
            print(f"[Dòng {idx}] Lỗi đăng bài: {error_detail}", file=sys.stderr)
            sheet.update_cell(idx, COL_INDEX["Trạng thái"], STATUS_FAILED)
            sheet.update_cell(idx, COL_INDEX["Ghi chú"], f"Lỗi lúc {now:%d/%m/%Y %H:%M}: {error_detail[:400]}")

    print(f"Hoàn tất. Đã đăng {posted} bài.")


if __name__ == "__main__":
    main()
