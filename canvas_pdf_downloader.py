import os
import re
import requests
from urllib.parse import urlparse


while True:
    raw_url = input("Canvas URL (or full course URL): ").strip().rstrip("/")
    if not raw_url:
        print("Canvas URL is required.")
        continue
    if not raw_url.startswith("http"):
        raw_url = "https://" + raw_url
    parsed = urlparse(raw_url)
    CANVAS_URL = f"{parsed.scheme}://{parsed.netloc}"
    AUTO_COURSE_ID = None
    path_parts = [p for p in parsed.path.split("/") if p]
    if len(path_parts) >= 2 and path_parts[0] == "courses" and path_parts[1].isdigit():
        AUTO_COURSE_ID = path_parts[1]
    print(f"Using {CANVAS_URL}")
    break

while True:
    API_TOKEN = input("API token: ").strip()
    if API_TOKEN:
        break
    print("API token is required.")

if AUTO_COURSE_ID:
    use_auto = input(f"Detected course ID {AUTO_COURSE_ID}. Use it? (Y/n): ").strip().lower()
    if use_auto in ("", "y", "yes"):
        COURSE_ID = AUTO_COURSE_ID
    else:
        COURSE_ID = input("Course ID: ").strip()
else:
    while True:
        COURSE_ID = input("Course ID: ").strip()
        if COURSE_ID:
            break
        print("Course ID is required.")

OUTPUT_DIR = input("Output folder (Enter for ./canvas_pdfs): ").strip()
if not OUTPUT_DIR:
    OUTPUT_DIR = os.path.join(os.getcwd(), "canvas_pdfs")

HEADERS = {"Authorization": f"Bearer {API_TOKEN}"}
BASE_API = f"{CANVAS_URL}/api/v1"
os.makedirs(OUTPUT_DIR, exist_ok=True)


def next_link(resp):
    for part in resp.headers.get("Link", "").split(","):
        if 'rel="next"' in part:
            return part.split("<")[1].split(">")[0]
    return None


def get_paginated(url, params=None):
    results = []
    params = dict(params or {})
    params["per_page"] = 100
    while url:
        resp = requests.get(url, headers=HEADERS, params=params)
        if not resp.ok:
            print(f"  {resp.status_code} on {url}: {resp.text[:200]}")
            break
        data = resp.json()
        if isinstance(data, list):
            results.extend(data)
        else:
            results.append(data)
        url = next_link(resp)
        params = {}
    return results


def sanitize_filename(name):
    return re.sub(r'[<>:"/\\|?*]', '_', name).strip().rstrip('.')


def get_course_name():
    url = f"{BASE_API}/courses/{COURSE_ID}"
    resp = requests.get(url, headers=HEADERS)
    if resp.status_code == 401:
        print("Auth failed — check your API token.")
        exit(1)
    if resp.status_code == 404:
        print(f"Course {COURSE_ID} not found.")
        exit(1)
    if not resp.ok:
        print(f"{resp.status_code}: {resp.text[:300]}")
        exit(1)
    return resp.json().get("name", f"course_{COURSE_ID}")


def get_file_info(file_id):
    resp = requests.get(f"{BASE_API}/files/{file_id}", headers=HEADERS)
    return resp.json() if resp.ok else None


def get_all_pdfs():
    url = f"{BASE_API}/courses/{COURSE_ID}/files"
    resp = requests.get(url, headers=HEADERS, params={"content_types[]": "application/pdf", "per_page": 100})
    if not resp.ok:
        print(f"  /files returned {resp.status_code}, falling back to modules.")
        return None
    results = resp.json() if isinstance(resp.json(), list) else []
    while True:
        nxt = next_link(resp)
        if not nxt:
            break
        resp = requests.get(nxt, headers=HEADERS)
        if not resp.ok:
            break
        data = resp.json()
        if isinstance(data, list):
            results.extend(data)
    return results


def get_pdf_file_ids_from_page(page_url):
    resp = requests.get(page_url, headers=HEADERS)
    if not resp.ok:
        return []
    body = resp.json().get("body") or ""
    ids = re.findall(r'/files/(\d+)', body) + re.findall(r'/files/(\d+)/download', body)
    seen = set()
    out = []
    for fid in ids:
        if fid not in seen:
            seen.add(fid)
            out.append(int(fid))
    return out


def get_module_items():
    modules = get_paginated(f"{BASE_API}/courses/{COURSE_ID}/modules")
    ordered = []
    for module in sorted(modules, key=lambda m: m.get("position", 0)):
        items = get_paginated(f"{BASE_API}/courses/{COURSE_ID}/modules/{module['id']}/items")
        for item in sorted(items, key=lambda i: i.get("position", 0)):
            mod_name = module.get("name", "")
            mod_pos = module.get("position", 0)
            item_pos = item.get("position", 0)
            if item.get("type") == "File":
                fid = item.get("content_id")
                if fid:
                    ordered.append({"file_id": fid, "module_name": mod_name,
                                    "module_position": mod_pos, "item_position": item_pos})
            elif item.get("type") == "Page":
                page_url = item.get("url")
                if not page_url:
                    continue
                for idx, fid in enumerate(get_pdf_file_ids_from_page(page_url)):
                    ordered.append({"file_id": fid, "module_name": mod_name,
                                    "module_position": mod_pos, "item_position": item_pos + idx * 0.01})
    return ordered


def download_file(url, filepath):
    resp = requests.get(url, headers=HEADERS, stream=True)
    if not resp.ok:
        resp = requests.get(url, stream=True)
    resp.raise_for_status()
    with open(filepath, "wb") as f:
        for chunk in resp.iter_content(chunk_size=8192):
            f.write(chunk)


def main():
    print("\nFetching course...")
    course_name = get_course_name()
    course_dir = os.path.join(OUTPUT_DIR, sanitize_filename(course_name))
    os.makedirs(course_dir, exist_ok=True)
    print(f"{course_name} -> {course_dir}\n")

    print("Fetching modules...")
    module_items = get_module_items()
    print(f"  {len(module_items)} file(s) in modules.")

    print("Fetching files endpoint...")
    all_pdfs = get_all_pdfs()
    pdf_map = {}
    if all_pdfs is not None:
        pdf_map = {f["id"]: f for f in all_pdfs}
        print(f"  {len(all_pdfs)} PDF(s) listed.")

    downloaded = 0
    counter = 1
    seen_ids = set()
    current_module = None

    for mf in module_items:
        file_id = mf["file_id"]
        if file_id in seen_ids:
            continue
        seen_ids.add(file_id)

        file_info = pdf_map.pop(file_id, None) or get_file_info(file_id)
        if not file_info:
            continue

        content_type = file_info.get("content-type", file_info.get("mime_class", ""))
        display_name = file_info.get("display_name", file_info.get("filename", ""))
        if "pdf" not in content_type.lower() and not display_name.lower().endswith(".pdf"):
            continue

        module_name = mf["module_name"]
        if module_name:
            module_dir = os.path.join(course_dir, f"{mf['module_position']:02d}_{sanitize_filename(module_name)}")
            os.makedirs(module_dir, exist_ok=True)
            save_dir = module_dir
        else:
            save_dir = course_dir

        if module_name != current_module:
            current_module = module_name
            if module_name:
                print(f"\n[{module_name}]")

        filename = f"{int(mf['item_position']):02d}_{sanitize_filename(display_name)}"
        filepath = os.path.join(save_dir, filename)

        print(f"  {counter}. {display_name}")
        try:
            download_file(file_info["url"], filepath)
            downloaded += 1
        except Exception as e:
            print(f"     failed: {e}")
        counter += 1

    if pdf_map:
        other_dir = os.path.join(course_dir, "other_files")
        os.makedirs(other_dir, exist_ok=True)
        print("\n[other files]")
        for pdf in sorted(pdf_map.values(), key=lambda f: f.get("display_name", "")):
            filepath = os.path.join(other_dir, sanitize_filename(pdf["display_name"]))
            print(f"  {counter}. {pdf['display_name']}")
            try:
                download_file(pdf["url"], filepath)
                downloaded += 1
            except Exception as e:
                print(f"     failed: {e}")
            counter += 1

    if downloaded == 0:
        print("\nNothing downloaded.")
    else:
        print(f"\nDone. {downloaded} PDF(s) in {course_dir}")


if __name__ == "__main__":
    main()
