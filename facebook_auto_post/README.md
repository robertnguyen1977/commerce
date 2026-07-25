# Đăng bài tự động lên Fanpage Facebook theo lịch (Google Sheet)

Script này đọc lịch đăng bài từ Google Sheet:
https://docs.google.com/spreadsheets/d/1whm1FaUOjWL8xH140BAPimaT-VvjVhuBpqd2YFs1-TI

và tự động đăng lên Fanpage Facebook đúng ngày/giờ đã lên lịch trong sheet,
sau đó cập nhật lại cột `Trạng thái` (Chờ đăng → Đã đăng / Lỗi đăng) và
`Ghi chú` (link bài viết) để không đăng trùng.

## Yêu cầu cấu trúc sheet

Dòng đầu tiên (header) phải đúng theo thứ tự này:

```
Tuần | Ngày đăng | Giờ đăng | Kênh | Chủ đề | Format | Tiêu đề bài | Caption | Hashtag | Gợi ý ảnh/video | Trạng thái | Reach | Engagement | ER% | Inbox | Ghi chú
```

- `Ngày đăng`: định dạng `dd/mm/yyyy` (VD `30/06/2026`)
- `Giờ đăng`: định dạng `H:mm` hoặc `HH:mm` (VD `20:00` hoặc `8:00`)
- `Kênh`: `Fanpage`, `Trang cá nhân`, hoặc `Cả 2`
- `Trạng thái`: script chỉ xử lý các dòng có giá trị đúng bằng `Chờ đăng`

**Giới hạn quan trọng**: Facebook Graph API chỉ cho phép ứng dụng đăng bài tự
động lên **Trang (Page)**, không hỗ trợ đăng lên **Trang cá nhân** (Meta đã
gỡ quyền `publish_actions` cho profile cá nhân). Vì vậy với dòng có
`Kênh = Cả 2` hoặc `Trang cá nhân`, script:
- `Fanpage` / `Cả 2`: tự động đăng lên Fanpage.
- `Cả 2`: sau khi đăng Fanpage, ghi chú nhắc tự chia sẻ thủ công sang trang
  cá nhân (không tự đăng được).
- `Trang cá nhân` (không kèm Fanpage): script bỏ qua, không xử lý.

Script hiện đăng bài dạng text (tiêu đề + caption + hashtag). Cột
`Gợi ý ảnh/video` chỉ là mô tả gợi ý cho người quay/dựng hình, không phải file
ảnh/video nên chưa được đính kèm tự động — muốn tự động đính kèm ảnh, thêm một
cột chứa URL ảnh công khai và gọi endpoint `/{page-id}/photos` thay vì
`/{page-id}/feed`.

## Cài đặt

### 1. Google Sheets API (service account)

1. Vào [Google Cloud Console](https://console.cloud.google.com/) → tạo project
   → bật **Google Sheets API**.
2. Tạo **Service Account** → tạo key dạng JSON → tải file `key.json` về.
3. Mở Google Sheet → **Share** → thêm email của service account
   (dạng `...@...iam.gserviceaccount.com`) với quyền **Editor**.

### 2. Facebook Page Access Token

1. Tạo app tại [Meta for Developers](https://developers.facebook.com/apps/).
2. Xin quyền `pages_manage_posts` và `pages_read_engagement` cho Page cần đăng
   (cần Facebook review nếu dùng cho fanpage không phải của bạn quản lý; nếu
   là admin của page, có thể lấy token qua Graph API Explorer).
3. Đổi sang **Page Access Token dài hạn** (never-expire) bằng cách trao đổi
   qua User long-lived token → Page token (xem hướng dẫn Meta: "Long-Lived
   Access Tokens").
4. Lấy `Page ID` tại phần **About** của Fanpage hoặc qua Graph API
   `GET /me/accounts`.

### 3. Cấu hình biến môi trường

```bash
cd facebook_auto_post
cp .env.example .env
# điền GOOGLE_SHEET_ID, GOOGLE_SERVICE_ACCOUNT_JSON, FACEBOOK_PAGE_ID,
# FACEBOOK_PAGE_ACCESS_TOKEN
pip install -r requirements.txt
```

### 4. Chạy thử (không đăng thật)

```bash
export $(cat .env | xargs)
DRY_RUN=true python post_scheduler.py
```

### 5. Chạy thật

```bash
python post_scheduler.py
```

## Chạy tự động theo lịch mỗi tuần (GitHub Actions)

Đã có sẵn workflow `.github/workflows/facebook-auto-post.yml`, chạy mỗi 15
phút để bắt đúng các khung giờ đăng bài rải rác trong tuần (VD 8:00 và 20:00
các ngày). Cần khai báo Secrets trong repo Settings → Secrets and variables →
Actions:

- `GOOGLE_SHEET_ID`
- `GOOGLE_SERVICE_ACCOUNT_JSON` (dán nguyên nội dung file `key.json`)
- `FACEBOOK_PAGE_ID`
- `FACEBOOK_PAGE_ACCESS_TOKEN`

Có thể chạy thủ công qua tab **Actions** → chọn workflow → **Run workflow**
(có tuỳ chọn `dry_run`).

## Chạy bằng cron trên máy chủ riêng (thay thế GitHub Actions)

```cron
*/15 * * * * cd /path/to/facebook_auto_post && /usr/bin/python3 post_scheduler.py >> post_scheduler.log 2>&1
```
