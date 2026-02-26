import re
import json
from bs4 import BeautifulSoup
from .logger import logger

class CAPTCHADetectedException(Exception):
    pass

class DataParser:
    def __init__(self, html):
        self.soup = BeautifulSoup(html, 'html.parser')
        self.html_lower = html.lower()

    def check_for_captcha(self):
        """
        Detects keywords indicating a CAPTCHA or blocking page.
        Throws a CAPTCHADetectedException if blocked.
        """
        blocking_keywords = ['captcha', 'blocked', 'access denied', 'unusual traffic']
        
        # We can simply search the raw HTML (lowercased) for these substrings
        for keyword in blocking_keywords:
            if keyword in self.html_lower:
                logger.error(f"Blocking keyword '{keyword}' detected.")
                raise CAPTCHADetectedException(f"Blocked by keyword: {keyword}")

    def get_title(self):
        title_tag = self.soup.find('title')
        return title_tag.get_text(strip=True) if title_tag else None

    def get_h1(self):
        # Multiple H1 tags might exist. Returning the first one encountered is a common heuristic
        # as it usually represents the primary heading.
        h1_tag = self.soup.find('h1')
        return h1_tag.get_text(strip=True) if h1_tag else None

    def get_meta_description(self):
        meta_desc = self.soup.find('meta', attrs={'name': 'description'})
        if not meta_desc:
            meta_desc = self.soup.find('meta', attrs={'property': 'og:description'})
        return meta_desc.get('content', '').strip() if meta_desc else None

    def extract_json_ld(self):
        """
        Extracts all JSON-LD scripts present on the page.
        Useful for extracting structured ratings and review counts.
        """
        schemas = []
        for script in self.soup.find_all('script', type='application/ld+json'):
            try:
                data = json.loads(script.string)
                schemas.append(data)
            except (json.JSONDecodeError, TypeError):
                continue
        return schemas

    def get_rating_and_reviews(self):
        """
        Attempts to extract rating and review count from JSON-LD schema.
        If not found, it could fall back to visible DOM scraping (e.g., regex on certain classes),
        but structured data is more reliable.
        """
        rating, review_count = None, None
        schemas = self.extract_json_ld()
        
        # Searching through extracted structured data
        for schema in schemas:
            # Handle cases where schema is a list or a dict
            items = schema if isinstance(schema, list) else [schema]
            for item in items:
                if isinstance(item, dict) and item.get('@type') in ['Product', 'SoftwareApplication']:
                    agg_rating = item.get('aggregateRating')
                    if agg_rating and isinstance(agg_rating, dict):
                        rating = agg_rating.get('ratingValue')
                        review_count = agg_rating.get('reviewCount')
                        # If found, we can return early
                        if rating and review_count:
                            return rating, review_count
        
        # Fallback to visible DOM scraping for ratings/reviews (heuristic examples)
        if not rating:
            rating_element = self.soup.find(class_=re.compile(r'rating|stars', re.I))
            if rating_element:
                rating_text = rating_element.get_text(strip=True)
                # Attempt to parse a number out of it
                match = re.search(r'(\d[\.\d]*)', rating_text)
                if match:
                    rating = match.group(1)

        if not review_count:
            review_element = self.soup.find(class_=re.compile(r'review.*count', re.I))
            if review_element:
                review_text = review_element.get_text(strip=True)
                match = re.search(r'(\d+)', review_text)
                if match:
                    review_count = match.group(1)

        return rating, review_count

    def get_pricing(self):
        """
        Attempts to extract pricing information.
        First tries from structured data, then falls back to visible text containing '$' or 'price'.
        """
        # Try structured data first
        schemas = self.extract_json_ld()
        for schema in schemas:
            items = schema if isinstance(schema, list) else [schema]
            for item in items:
                if isinstance(item, dict) and item.get('@type') in ['Product', 'SoftwareApplication']:
                    offers = item.get('offers')
                    if offers and isinstance(offers, dict):
                        price = offers.get('price')
                        currency = offers.get('priceCurrency', 'USD')
                        if price:
                            return f"{price} {currency}"

        # Regex fallback on visible text
        price_tags = self.soup.find_all(text=re.compile(r'\$\d+'))
        for tag in price_tags:
            # We skip text inside script/style tags
            if tag.parent.name not in ['script', 'style']:
                return tag.strip()
                
        return None

    def get_ctas(self):
        """
        Extracts all Call-to-Action buttons/links.
        """
        ctas = []
        # Find all link tags or button tags that look like CTAs
        # Might just be all 'a' and 'button' tags, or filter based on classes
        for tag in self.soup.find_all(['a', 'button']):
            text = tag.get_text(strip=True)
            if not text:
                continue
            
            link = tag.get('href') if tag.name == 'a' else None
            ctas.append({
                "text": text,
                "link": link
            })
            
        return ctas

    def extract_all(self, url):
        self.check_for_captcha()
        
        rating, review_count = self.get_rating_and_reviews()
        
        return {
            "url": url,
            "title": self.get_title(),
            "h1": self.get_h1(),
            "meta_description": self.get_meta_description(),
            "rating": rating,
            "review_count": review_count,
            "pricing": self.get_pricing(),
            "ctas": self.get_ctas(),
            "status": "ok"
        }
