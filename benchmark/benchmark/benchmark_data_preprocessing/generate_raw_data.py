import os
import time
import json
from datetime import datetime
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException

def init_driver():
    options = Options()
    options.add_argument('--headless')
    options.add_argument('--disable-gpu')
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-dev-shm-usage')
    options.add_argument('user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36')
    options.page_load_strategy = 'eager'
    driver = webdriver.Chrome(options=options)
    return driver

def fetch_html(driver, url, wait_for_classname=None, timeout=15):
    try:
        driver.set_page_load_timeout(timeout)
        driver.get(url)
    except TimeoutException:
        print(f"  [-] Timeout khi tải: {url} (Vẫn tiếp tục đọc HTML hiện tại)")
    
    if wait_for_classname:
        try:
            WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.CLASS_NAME, wait_for_classname))
            )
        except TimeoutException:
            print(f"  [-] Không đợi được element '{wait_for_classname}' trên {url}")
            return None
    time.sleep(1)
    
    return driver.page_source

def extract_article_metadata(article_soup):
    link_tag = article_soup.find("a", class_="title-link")
    if not link_tag or not link_tag.get("href"):
        return None, [], None
        
    article_url = link_tag["href"]
    if article_url.startswith("/"):
        article_url = "https://thuvienphapluat.vn" + article_url
        
    keyword_container = article_soup.find("div", class_="keyword")
    article_tags = []
    if keyword_container:
        span_tags = keyword_container.find_all("span")
        article_tags = [span.get_text(strip=True).lower() for span in span_tags]
        
    time_tag = article_soup.find("span", class_="sub-time")
    article_date = ""
    if time_tag:
        time_text = time_tag.get_text(strip=True)
        parts = time_text.split('|')
        if len(parts) > 1:
            article_date = parts[1].strip()
        else:
            article_date = time_text.strip()
            
    return article_url, article_tags, article_date

def is_article_matching_tags(article_tags, target_tags):
    for tag in article_tags:
        for target in target_tags:
            if target in tag:
                return True
    return False

def get_valid_links_from_page(html_source, target_tags, min_date_str="01/01/2025"):
    if not html_source:
        return []
        
    soup = BeautifulSoup(html_source, "html.parser")
    articles = soup.find_all("article", class_="news-card")
    
    try:
        min_date_obj = datetime.strptime(min_date_str, "%d/%m/%Y")
    except ValueError:
        min_date_obj = None
        
    valid_links = []
    reached_end_date = False
    
    for article in articles:
        url, tags, date_str = extract_article_metadata(article)
        
        if min_date_obj and date_str:
            try:
                article_date_obj = datetime.strptime(date_str, "%d/%m/%Y")
                if article_date_obj < min_date_obj:
                    reached_end_date = True
                    continue 
            except ValueError:
                pass
                
        if url and is_article_matching_tags(tags, target_tags):
            valid_links.append((url, date_str))
            
    return valid_links, reached_end_date

def clean_html_content(content_soup):
    for tag in content_soup(["script", "style"]):
        tag.decompose()
    return content_soup

def extract_context_sapo(content_soup):
    strong_tags = content_soup.find_all("strong")
    if strong_tags:
        return strong_tags[0].get_text(strip=True)
    return ""

def extract_qna_pairs(title_text, content_soup, sapo_text):
    pairs = []
    current_question = title_text
    current_answer = []
    
    for element in content_soup.children:
        if element.name not in ['p', 'div', 'h2', 'h3', 'h4', 'ul', 'ol', 'table', 'blockquote']:
            continue
            
        text = element.get_text(strip=True)
        if not text:
            continue
            
        if sapo_text and text == sapo_text:
            continue
            
        is_new_question = False
        
        if element.name in ['h2', 'h3', 'h4']:
            is_new_question = True
        elif element.name in ['p', 'div']:
            strong_tag = element.find(['strong', 'b'])
            if strong_tag:
                strong_text = strong_tag.get_text(strip=True)
                if len(strong_text) > 5 and len(strong_text) >= len(text) * 0.8:
                    if strong_text.endswith('?') or strong_text.lower().startswith('câu '):
                        is_new_question = True

        if is_new_question:
            if current_answer and ''.join(current_answer).strip():
                pairs.append({
                    "question": current_question,
                    "answer": "\n\n".join(current_answer)
                })
            current_question = text
            current_answer = []
        else:
            current_answer.append(text)
                
    if current_question and current_answer:
        pairs.append({
            "question": current_question,
            "answer": "\n\n".join(current_answer)
        })
        
    return pairs

def find_article_content(soup):
    selectors = [
        "div.news-content",
        "div#news-content",
        "div.content-news",
        "div.detail-content",
        "div.article-content",
        "article",
        "main",
    ]

    for selector in selectors:
        content = soup.select_one(selector)
        if content:
            return content

    return soup.body

def parse_article_detail(html_source, url, article_date):
    if not html_source:
        return []
        
    soup = BeautifulSoup(html_source, "html.parser")
    title_element = soup.select_one("h1.title")
    if not title_element:
        return []
        
    title_text = title_element.get_text(strip=True)
    content_soup = find_article_content(soup)
    if not content_soup:
        return []
        
    content_soup = clean_html_content(content_soup)
    sapo_text = extract_context_sapo(content_soup)
    
    qna_pairs = extract_qna_pairs(title_text, content_soup, sapo_text)
    
    results = []
    for pair in qna_pairs:
        results.append({
            "question": pair["question"],
            "context": sapo_text,
            "answer": pair["answer"],
            "date": article_date,
            "url": url
        })
        
    return results

def save_results_to_json(data, output_file):
    if not data:
        return

    existing_data = []
    if os.path.exists(output_file):
        try:
            with open(output_file, "r", encoding="utf-8") as f:
                existing_data = json.load(f)
        except json.JSONDecodeError:
            print(f"  [-] Lỗi đọc file cũ (file bị lỗi cấu trúc), hệ thống sẽ ghi đè file mới.")

    existing_data.extend(data)
    
    try:
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(existing_data, f, ensure_ascii=False, indent=4)
        print(f"  [+] Nối thêm thành công! Tổng số Q&A trong file hiện là: {len(existing_data)}")
    except Exception as e:
        print(f"  [-] Lỗi khi lưu file {output_file}: {e}")

def main():
    target_tags = [
        "xe ô tô", "biển số xe", "xe máy", "vi phạm giao thông", 
        "biển số xe ô tô", "đăng kiểm xe", "chạy quá tốc độ", 
        "giao thông đường bộ", "nồng độ cồn", "giấy phép lái xe"
    ]
    base_url = "https://thuvienphapluat.vn/hoi-dap-phap-luat/giao-thong-van-tai"
    current_dir = os.path.dirname(os.path.abspath(__file__))
    base_dir = os.path.dirname(os.path.dirname(current_dir))
    data_dir = os.path.join(base_dir, "benchmark", "benchmark_data")
    output_file = os.path.join(data_dir, "raw", "raw_benchmark_data.json")
    
    filter_min_date = "01/01/2025"
    
    driver = init_driver()
    all_results = []
    
    start_page = 1
    end_page = 50
    
    try:
        for page in range(start_page, end_page + 1):
            url = f"{base_url}?page={page}" if page > 1 else base_url
            print(f"==> Đang quét trang {page}: {url} (Lấy từ ngày {filter_min_date})")
            
            html_list = fetch_html(driver, url, wait_for_classname="news-card")
            
            if not html_list:
                print("  --> Không có dữ liệu HTML hoặc lỗi mạng. Bỏ qua trang này!")
                continue
                
            valid_links, reached_end_date = get_valid_links_from_page(html_list, target_tags, min_date_str=filter_min_date)
            print(f"  --> Tìm thấy {len(valid_links)} bài viết khớp tags.")
            
            for link, article_date in valid_links:
                print(f"  [+] Đang lấy chi tiết: {link} (Ngày: {article_date})")
                
                time.sleep(5)
                
                html_detail = fetch_html(driver, link)
                
                article_qnas = parse_article_detail(html_detail, link, article_date)
                if article_qnas:
                    print(f"    --> Trích xuất được {len(article_qnas)} câu hỏi/trả lời từ bài viết này.")
                    all_results.extend(article_qnas)
                else:
                    print(f"    --> Không trích xuất được dữ liệu cho link này.")

            time.sleep(5)

    finally:
        driver.quit()
        
    print(f"\n==============================================")
    print(f"Hoàn thành! Tổng cộng đã cào được {len(all_results)} câu hỏi/đáp.")
    print(f"==============================================")
    
    save_results_to_json(all_results, output_file)

if __name__ == "__main__":
    main()
