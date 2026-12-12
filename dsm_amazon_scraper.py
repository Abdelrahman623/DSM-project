
import os
import re
import time
import random
import pandas as pd
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright
from concurrent.futures import ThreadPoolExecutor
try:
    from curl_cffi import requests as curl_requests
except ImportError:
    curl_requests = None

url = "https://www.amazon.com/amz-books/store?ccs_id=5ea17f7c-c5b8-4e39-b63b-cdb78b842d9c"
target_books = 1100
max_pages_per_category = 7
go_deeper = True
max_categories = 60
books_to_open = 1500
backup_keywords = [
    "arts photography", "biographies memoirs", "business money", "childrens books", "computers technology",
    "cookbooks food wine", "history", "health fitness dieting", "literature fiction", "mystery thriller suspense",
    "parenting relationships", "reference", "religion spirituality", "romance", "science fiction fantasy",
    "sports outdoors", "travel", "teen young adult", "science math", "humor entertainment",
    "crafts hobbies home", "self help", "medical books", "comics graphic novels", "data science",
    "python programming", "machine learning", "statistics", "personal finance", "psychology",
    "philosophy", "politics social sciences", "law", "education teaching", "engineering transportation",
    "christian books", "gay lesbian", "test preparation", "calendars", "cooking baking",
    "photography", "architecture", "music", "poetry", "true crime",
    "fantasy", "horror", "war history", "economics", "mathematics",
    "nutrition", "yoga meditation", "gardening", "pets animals", "art design",
    "movies television", "marketing", "leadership management", "entrepreneurship", "biology",
]
min_wait = 2
max_wait = 4
detail_min_wait = 1.5
detail_max_wait = 3
workers = 1
download_method = "page"
save_debug = False
show_browser = False


os.makedirs("data", exist_ok=True)
log = open("data/scrape_log.txt", "w")

if curl_requests is None:
    download_method = "page"
if download_method != "curl":
    workers = 1

p = sync_playwright().start()
browser = p.chromium.launch(headless=not show_browser)
context = browser.new_context(
    viewport={"width": 1400, "height": 900},
    locale="en-US",
    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36",
)
page = context.new_page()
context.route("**/*", lambda route: route.abort() if route.request.resource_type in ["image", "font", "media"] else route.continue_())

print("Opening the store page...")
log.write("GET " + url + "\n")
page.goto(url, wait_until="domcontentloaded", timeout=60000)

try:
    page.wait_for_selector('a[href*="/dp/"]', timeout=30000)
except Exception:
    print("No book links appeared after 30 seconds")

for i in range(5):
    page.mouse.wheel(0, 3000)
    time.sleep(1)

page_title = page.title()
html = page.content()
print("Page title:", page_title)
print("Current address:", page.url)
print("Book links seen by Playwright:", page.locator('a[href*="/dp/"]').count())
if save_debug:
    open("data/debug_page.html", "w", encoding="utf-8").write(html)
    page.screenshot(path="data/debug_page.png", full_page=True)

if "captcha" in html.lower() or "robot check" in page_title.lower():
    print("Amazon showed a robot check. Stopping. Try again later or from another network.")
    log.write("BLOCKED on store page\n")
    browser.close()
    p.stop()
    log.close()
    raise SystemExit

links = page.locator('a[href*="/dp/"]')
number_of_links = links.count()
print("Found", number_of_links, "book links on the store page")

rows = []
position = 0
scrape_time = time.strftime("%Y-%m-%d %H:%M:%S")

for i in range(number_of_links):
    link = links.nth(i)
    href = link.get_attribute("href")
    if href is None:
        continue
    found = re.search(r"/(?:dp|gp/product)/([A-Z0-9]{10})", href)
    if not found:
        continue
    asin = found.group(1)

    position = position + 1

    title = None
    image_url = None
    if link.locator("img").count() > 0:
        title = link.locator("img").first.get_attribute("alt")
        image_url = link.locator("img").first.get_attribute("src")
        if title == "":
            title = None

    section_code = None
    rank_in_section = None
    found = re.search(r"ref=books_amz-books_d_(.+?)_(\d+)\?", href)
    if found:
        section_code = found.group(1)
        rank_in_section = found.group(2)

    url_slug = None
    if "/dp/" in href:
        url_slug = href.split("/dp/")[0].split("/")[-1]
        if url_slug == "":
            url_slug = None

    row = {
        "position": position,
        "section_code_raw": section_code,
        "rank_in_section_raw": rank_in_section,
        "asin": asin,
        "title_raw": title,
        "url_slug_raw": url_slug,
        "url": "https://www.amazon.com/dp/" + asin,
        "image_url": image_url,
        "scraped_at": scrape_time,
        "source_raw": "store_page",
    }
    rows.append(row)

print("Found", len(rows), "book rows on the store page")
if len(rows) == 0:
    print("No books on the store page. I will continue with the search pages.")

browser_cookies = {}
for cookie in context.cookies():
    browser_cookies[cookie["name"]] = cookie["value"]
executor = ThreadPoolExecutor(max_workers=workers)

def fetch(page_url, low, high):
    time.sleep(random.uniform(low, high))
    try:
        if download_method == "curl":
            r = curl_requests.get(page_url, cookies=browser_cookies, impersonate="chrome", timeout=30)
            return r.status_code, r.text
        response = page.goto(page_url, wait_until="domcontentloaded", timeout=60000)
        try:
            page.wait_for_selector('div[data-component-type="s-search-result"], #productTitle, #departments', timeout=8000)
        except Exception:
            pass
        status_number = 200
        if response is not None:
            status_number = response.status
        return status_number, page.content()
    except Exception as e:
        return 0, "ERROR " + str(e)

class Later:
    def __init__(self, func, args):
        self.func = func
        self.args = args
    def result(self):
        return self.func(*self.args)
    def cancel(self):
        pass

def begin_download(func, *args):
    if download_method == "curl":
        return executor.submit(func, *args)
    return Later(func, args)

def fetch_search(page_url):
    status, html_text = fetch(page_url, min_wait, max_wait)
    if 's-search-result' not in html_text and "captcha" not in html_text.lower() and status != 503:
        time.sleep(3)
        status, html_text = fetch(page_url, min_wait, max_wait)
    return status, html_text

categories = []
category_links = []
root_url = "https://www.amazon.com/s?k=books&i=stripbooks"

print("Reading the category list from the left menu...")
log.write("GET " + root_url + "\n")
status, root_html = fetch(root_url, 0, 0)
menu_soup = BeautifulSoup(root_html, "lxml")
for a_tag in menu_soup.select("#departments a, #s-refinements a"):
    name = a_tag.get_text(" ", strip=True)
    href = a_tag.get("href")
    if not href or name == "":
        continue
    if "n%3A" not in href and "node=" not in href:
        continue
    if name.startswith("\u2039") or name.startswith("<") or name == "Any Department":
        continue
    if href.startswith("/"):
        href = "https://www.amazon.com" + href
    href = href.split("&page=")[0]
    if href not in category_links:
        category_links.append(href)
        categories.append({"name": name, "url": href})

if len(categories) == 0:
    open("data/debug_categories.html", "w", encoding="utf-8").write(root_html)
    print("Could not read the menu (status", status, "). Saved data/debug_categories.html")

print("Main categories found:", len(categories))

if go_deeper and len(categories) > 0:
    main_categories = list(categories)
    futures = []
    for main_cat in main_categories:
        log.write("GET " + main_cat["url"] + "\n")
        futures.append(begin_download(fetch, main_cat["url"], min_wait, max_wait))
    for i in range(len(main_categories)):
        main_cat = main_categories[i]
        status, sub_html = futures[i].result()
        sub_soup = BeautifulSoup(sub_html, "lxml")
        for a_tag in sub_soup.select("#departments a, #s-refinements a"):
            name = a_tag.get_text(" ", strip=True)
            href = a_tag.get("href")
            if not href or name == "":
                continue
            if "n%3A" not in href and "node=" not in href:
                continue
            if name.startswith("\u2039") or name.startswith("<") or name == "Any Department":
                continue
            if href.startswith("/"):
                href = "https://www.amazon.com" + href
            href = href.split("&page=")[0]
            if href not in category_links and len(categories) < max_categories:
                category_links.append(href)
                categories.append({"name": main_cat["name"] + " > " + name, "url": href})

print("Categories read from the menu:", len(categories))
for keyword in backup_keywords:
    keyword_url = "https://www.amazon.com/s?k=" + keyword.replace(" ", "+") + "&i=stripbooks"
    if keyword_url not in category_links:
        category_links.append(keyword_url)
        categories.append({"name": "topic: " + keyword, "url": keyword_url})

print("Total categories to search:", len(categories))
pd.DataFrame(categories).to_csv("data/categories_found.csv", index=False, encoding="utf-8-sig")

all_asins = set()
for row in rows:
    all_asins.add(row["asin"])
blocked_in_a_row = 0
stop_searching = False
finished_categories = []
chunk_size = 12

try:
    for page_number in range(1, max_pages_per_category + 1):
        if stop_searching:
            break

        todo = []
        for category in categories:
            if category["url"] not in finished_categories:
                todo.append(category)

        for start in range(0, len(todo), chunk_size):
            if len(all_asins) >= target_books:
                stop_searching = True
                break

            chunk = todo[start:start + chunk_size]
            futures = []
            for category in chunk:
                search_url = category["url"] + "&page=" + str(page_number)
                log.write("GET " + search_url + "\n")
                futures.append(begin_download(fetch_search, search_url))

            for j in range(len(chunk)):
                category = chunk[j]
                search_url = category["url"] + "&page=" + str(page_number)
                status, search_html = futures[j].result()
                print("Page", page_number, "|", category["name"], "| different books collected before this page:", len(all_asins))

                search_soup = BeautifulSoup(search_html, "lxml")
                items = search_soup.select('div[data-component-type="s-search-result"]')

                if len(items) == 0:
                    if "captcha" in search_html.lower() or status == 503:
                        blocked_in_a_row = blocked_in_a_row + 1
                        log.write("BLOCKED " + search_url + "\n")
                        print("  blocked by amazon (", blocked_in_a_row, "in a row )")
                        if blocked_in_a_row >= 3:
                            print("Blocked 3 times in a row. Stopping the search and saving what I have.")
                            stop_searching = True
                            break
                        time.sleep(random.uniform(15, 30))
                        continue
                    finished_categories.append(category["url"])
                    continue
                blocked_in_a_row = 0

                for item in items:
                    asin = item.get("data-asin")
                    if not asin:
                        continue
                    text = item.get_text(" ", strip=True)

                    title = None
                    tag = item.select_one("h2")
                    if tag is not None:
                        title = tag.get_text(strip=True)

                    image_url = None
                    tag = item.select_one("img.s-image")
                    if tag is not None:
                        image_url = tag.get("src")

                    price = None
                    tag = item.select_one("span.a-price:not(.a-text-price) span.a-offscreen")
                    if tag is not None:
                        price = tag.get_text(strip=True)

                    list_price = None
                    tag = item.select_one("span.a-price.a-text-price span.a-offscreen")
                    if tag is not None:
                        list_price = tag.get_text(strip=True)

                    rating = None
                    tag = item.select_one("span.a-icon-alt")
                    if tag is not None:
                        rating = tag.get_text(strip=True)

                    reviews = None
                    tag = item.select_one("span.s-underline-text")
                    if tag is not None:
                        reviews = tag.get_text(strip=True)

                    badge = None
                    tag = item.select_one("span.a-badge-text")
                    if tag is not None:
                        badge = tag.get_text(strip=True)

                    author = None
                    if " by " in text:
                        author = text.split(" by ")[1][:40]

                    book_format = None
                    for word in ["Kindle", "Paperback", "Hardcover", "Audiobook", "Audible", "Board book", "Mass Market"]:
                        if word in text:
                            book_format = word
                            break

                    date_text = None
                    found = re.search(r"[A-Z][a-z]{2} \d{1,2}, \d{4}", text)
                    if found:
                        date_text = found.group(0)

                    sponsored = None
                    if "Sponsored" in text:
                        sponsored = "Sponsored"

                    position = position + 1
                    row = {
                        "position": position,
                        "asin": asin,
                        "title_raw": title,
                        "author_raw": author,
                        "format_raw": book_format,
                        "price_raw": price,
                        "list_price_raw": list_price,
                        "rating_raw": rating,
                        "reviews_raw": reviews,
                        "badge_raw": badge,
                        "publication_date_listing_raw": date_text,
                        "sponsored_raw": sponsored,
                        "card_text_raw": text[:300],
                        "url": "https://www.amazon.com/dp/" + asin,
                        "image_url": image_url,
                        "scraped_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                        "source_raw": "search",
                        "search_keyword": category["name"],
                        "category_url_raw": category["url"],
                        "search_page": page_number,
                    }
                    rows.append(row)
                    all_asins.add(asin)


            if stop_searching:
                for f in futures:
                    f.cancel()
                break
except KeyboardInterrupt:
    print("Stopped by me. I will save what I already collected.")
    executor.shutdown(wait=False, cancel_futures=True)
    executor = ThreadPoolExecutor(max_workers=workers)

print("Total rows:", len(rows), "| different books:", len(all_asins))
if len(rows) == 0:
    print("No books found. Set save_debug = True at the top and run again to see what the browser saw.")
    browser.close()
    p.stop()
    log.close()
    raise SystemExit

pd.DataFrame(rows).to_csv("data/raw_books_listing_backup.csv", index=False, encoding="utf-8-sig")

unique_asins = []
for row in rows:
    if row["asin"] not in unique_asins:
        unique_asins.append(row["asin"])

details = {}
if os.path.exists("data/details_cache.csv"):
    cache_df = pd.read_csv("data/details_cache.csv", dtype=str)
    for i in range(len(cache_df)):
        cached_row = cache_df.iloc[i].dropna().to_dict()
        cached_asin = cached_row.pop("asin")
        if len(cached_row) > 0:
            details[cached_asin] = cached_row
    print("Loaded", len(details), "books from the cache, I will not download them again")
count = 0

new_asins = []
for asin in unique_asins:
    if asin not in details:
        new_asins.append(asin)
books_needed = books_to_open - len(details)
if books_needed < 0:
    books_needed = 0
if len(new_asins) > books_needed:
    new_asins = random.sample(new_asins, books_needed)
unique_asins = new_asins


def get_book(asin):
    d = {}
    status, book_html = fetch("https://www.amazon.com/dp/" + asin, detail_min_wait, detail_max_wait)
    if status == 0:
        return d, "error", book_html
    if "captcha" in book_html.lower() or status == 503:
        return d, "blocked", ""
    soup2 = BeautifulSoup(book_html, "lxml")

    fields = {
        "detail_title_raw": "productTitle",
        "detail_byline_raw": "bylineInfo",
        "detail_reviews_raw": "acrCustomerReviewText",
    }
    for column, element_id in fields.items():
        tag = soup2.find(id=element_id)
        if tag is not None:
            d[column] = tag.get_text(strip=True)

    tag = soup2.find("span", class_="a-offscreen")
    if tag is not None:
        d["detail_price_raw"] = tag.get_text(strip=True)

    tag = soup2.find("span", class_="a-icon-alt")
    if tag is not None:
        d["detail_rating_raw"] = tag.get_text(strip=True)

    for li in soup2.select("#detailBullets_feature_div li"):
        line = li.get_text(" ", strip=True)
        line = line.replace("\u200e", "").replace("\u200f", "")
        if ":" not in line:
            continue
        name = line.split(":", 1)[0]
        value = line.split(":", 1)[1].strip()

        if "Publisher" in name:
            d["publisher_raw"] = value
        elif "Language" in name:
            d["language_raw"] = value
        elif "Print length" in name or "pages" in name.lower():
            d["pages_raw"] = value
        elif "Publication date" in name:
            d["publication_date_raw"] = value
        elif "ISBN-10" in name:
            d["isbn10_raw"] = value
        elif "ISBN-13" in name:
            d["isbn13_raw"] = value
        elif "Dimensions" in name:
            d["dimensions_raw"] = value
        elif "Item Weight" in name:
            d["weight_raw"] = value
        elif "Best Sellers Rank" in name:
            d["best_sellers_rank_raw"] = value


    return d, "ok", ""

blocked_in_a_row = 0
futures = []
for asin in unique_asins:
    log.write("GET https://www.amazon.com/dp/" + asin + "\n")
    futures.append(begin_download(get_book, asin))

try:
    for i in range(len(unique_asins)):
        asin = unique_asins[i]
        d, state, message = futures[i].result()
        print("Book", i + 1, "of", len(unique_asins), asin, state)

        if state == "blocked":
            blocked_in_a_row = blocked_in_a_row + 1
            log.write("BLOCKED " + asin + "\n")
            if blocked_in_a_row >= 3:
                print("Blocked 3 times in a row. Stopping and saving what I have.")
                break
            continue
        blocked_in_a_row = 0

        if state == "error":
            print("  problem with this book:", message)
            log.write("ERROR " + asin + " " + message + "\n")

        details[asin] = d

        if (i + 1) % 25 == 0:
            cache_table = pd.DataFrame.from_dict(details, orient="index")
            cache_table.index.name = "asin"
            cache_table.reset_index().to_csv("data/details_cache.csv", index=False, encoding="utf-8-sig")
except KeyboardInterrupt:
    print("Stopped by me. I will save what I already collected.")

for f in futures:
    f.cancel()
executor.shutdown(wait=False, cancel_futures=True)

browser.close()
p.stop()
log.close()

cache_table = pd.DataFrame.from_dict(details, orient="index")
cache_table.index.name = "asin"
cache_table.reset_index().to_csv("data/details_cache.csv", index=False, encoding="utf-8-sig")

for row in rows:
    if row["asin"] in details:
        row.update(details[row["asin"]])

df = pd.DataFrame(rows)
df.to_csv("data/raw_books.csv", index=False, encoding="utf-8-sig")
writer = pd.ExcelWriter("data/raw_books.xlsx", engine="openpyxl")
df.astype(object).to_excel(writer, index=False, sheet_name="raw_books")
sheet = writer.sheets["raw_books"]
for column_cells in sheet.columns:
    sheet.column_dimensions[column_cells[0].column_letter].width = 22
sheet.freeze_panes = "A2"
writer.close()

print("Saved", df.shape[0], "rows and", df.shape[1], "columns to the data folder")
