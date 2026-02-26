import time
import json
import csv
import random
import requests
from urllib.parse import urlparse
from utils.logger import logger
from utils.robots import RobotChecker
from utils.parser import DataParser, CAPTCHADetectedException

# Configuration parameters
MAX_RETRIES = 3
POLITE_DELAY_MIN = 2
POLITE_DELAY_MAX = 5
USER_AGENT = "ScraperInternBot/1.0"
OUTPUT_JSON = "output/results.json"
OUTPUT_CSV = "output/results.csv"

def exponential_backoff(attempt):
    """
    Returns delay based on exponential backoff: 2^attempt + jitter
    Jitter prevents thundering herd problem.
    """
    delay = (2 ** attempt) + random.uniform(0, 1)
    logger.info(f"Exponential backoff applying delay of {delay:.2f} seconds.")
    time.sleep(delay)

def process_url(url, robot_checker, blocked_domains):
    """
    Processes a single URL, applying robots constraint, fetching page with retries processing, and parsing.
    Returns structured dict of data.
    """
    parsed_url = urlparse(url)
    domain = f"{parsed_url.scheme}://{parsed_url.netloc}"

    # If domain is blocked through CAPTCHA previously
    if domain in blocked_domains:
        logger.warning(f"Skipping URL {url}. Domain {domain} is marked as blocked.")
        return {"url": url, "status": "blocked (domain wide)"}

    # 1. Check robots.txt
    if not robot_checker.is_allowed(url):
        logger.warning(f"URL {url} disallowed by robots.txt")
        return {"url": url, "status": "skipped (robots.txt)"}

    # 2. Polite Delay
    delay = random.uniform(POLITE_DELAY_MIN, POLITE_DELAY_MAX)
    logger.info(f"Polite delay for {delay:.2f} seconds before requesting {url}")
    time.sleep(delay)

    # 3. Request page with exponential backoff on specific errors
    headers = {"User-Agent": USER_AGENT}
    
    for attempt in range(MAX_RETRIES):
        try:
            logger.info(f"Fetching URL: {url} (Attempt {attempt+1}/{MAX_RETRIES})")
            response = requests.get(url, headers=headers, timeout=10)

            # Check if status code warrants retry (5xx server errors, 429 rate limits)
            if response.status_code in [429, 500, 502, 503, 504]:
                logger.warning(f"Received status {response.status_code} for {url}. Backing off.")
                exponential_backoff(attempt)
                continue
            
            # Other client errors (4xx except 429) do not warrant a retry
            response.raise_for_status()

            # 4. Parsing HTML
            parser = DataParser(response.text)
            data = parser.extract_all(url)
            logger.info(f"Successfully extracted data from {url}")
            return data

        except requests.exceptions.HTTPError as e:
            logger.error(f"HTTP error fetching {url}: {e}")
            break # No retry for 404, 403, 401
        except requests.exceptions.RequestException as e:
            logger.error(f"Request exception for {url}: {e}")
            exponential_backoff(attempt)
            continue
        except CAPTCHADetectedException as e:
            logger.critical(f"CAPTCHA blocking detected on {url}. Stopping requests for domain {domain}.")
            blocked_domains.add(domain)
            return {"url": url, "status": "blocked (captcha)"}
        except Exception as e:
            logger.error(f"Unexpected error processing {url}: {e}")
            break

    logger.error(f"Failed to fetch {url} after {MAX_RETRIES} retries.")
    return {"url": url, "status": "failed (max retries)"}

def export_to_json(data, filepath):
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=4, ensure_ascii=False)
    logger.info(f"Successfully exported data to {filepath}")

def export_to_csv(data, filepath):
    # Ensure all possible keys exist
    fieldnames = ['url', 'title', 'h1', 'meta_description', 'rating', 'review_count', 'pricing', 'ctas', 'status']
    
    with open(filepath, 'w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        
        for row in data:
            # Flatten ctas for CSV representation
            row_copy = row.copy()
            if 'ctas' in row_copy and isinstance(row_copy['ctas'], list):
                # Represent CTAs as a semi-colon joined string showing text and link
                cta_str = "; ".join([f"{c['text']} ({c['link']})" for c in row_copy['ctas']])
                row_copy['ctas'] = cta_str
            else:
                row_copy['ctas'] = ""

            # Ensure missing fields are handled as empty string (DictWriter handles missing fields if restval is set, or we default them)
            # Default missing fields
            for field in fieldnames:
                if field not in row_copy or row_copy[field] is None:
                    row_copy[field] = ""
                    
            writer.writerow(row_copy)
    logger.info(f"Successfully exported data to {filepath}")

def main():
    # Input URLs for demonstration
    urls_to_scrape = [
        # "https://theresanaiforthat.com/",
        # "https://fakestoreapi.com/products",
        # "https://www.swiggy.com/restaurants",
        "https://www.amazon.in/",
        # "https://www.flipkart.com/",
        "https://httpstat.us/503", 
        "https://httpstat.us/404", 
        "https://example.com/"     
    ]

    results = []
    blocked_domains = set()
    robot_checker = RobotChecker(user_agent=USER_AGENT)

    logger.info("Starting scraper pipeline...")

    for url in urls_to_scrape:
        result = process_url(url, robot_checker, blocked_domains)
        results.append(result)

    # Output data
    export_to_json(results, OUTPUT_JSON)
    export_to_csv(results, OUTPUT_CSV)

    logger.info("Scraper pipeline finished.")

if __name__ == "__main__":
    main()
