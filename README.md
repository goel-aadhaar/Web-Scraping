# Structured Web Data Extraction Pipeline

This project implements a polite, structured web data extraction pipeline using Python (`requests` and `BeautifulSoup`). It is designed to respect site policies (robots.txt), rate limit politely, handle errors gracefully using exponential backoff, detect CAPTCHA pages, and extract both visible and structured (JSON-LD) web data into cleanly formatted JSON and CSV outputs.

## Architecture & Request Lifecycle

The system is organized into decoupled modules:
- `main.py`: Orchestrates the pipeline—loading URLs, applying delays/retries, checking rules, and exporting data.
- `utils/robots.py`: Checks domain permissions against `robots.txt` and caches the parsers to prevent redundant fetches.
- `utils/parser.py`: Uses `BeautifulSoup` to find structure DOM elements. Extracts JSON-LD schema objects when available. Detects specific keywords indicating blocking or CAPTCHAs.
- `utils/logger.py`: Provides centralized logging configuration for both console and file output (`scraper.log`).

**Flow Diagram:**
```mermaid
graph TD
    A[Start: Read URLs] --> B{Check robots.txt}
    B -- Disallowed --> C[Log & Skip]
    B -- Allowed --> D[Polite Delay 2-5s]
    D --> E[HTTP GET Request]
    E --> F{Check Status Code}
    F -- 5xx, 429 --> G[Exponential Backoff]
    G --> E
    F -- 200 OK --> H{Block/CAPTCHA keyword present?}
    H -- Yes --> I[Mark Domain Blocked & Log]
    H -- No --> J[Parse HTML/JSON-LD]
    J --> K[Extract structured metadata]
    K --> L[Export to JSON & CSV]
```

## Assumptions & Limitations
- **Assumptions**: 
  - Rating, review counts, and pricing are primarily located in JSON-LD schemas mapping `Product` or `SoftwareApplication`. A fallback DOM regex is used if they aren't structured, assuming basic naming conventions (`rating`, `price`, `$`).
  - H1 tags are typically singular or the first one is the most significant.
  - CTAs are primarily constructed using `<a>` or `<button>` elements.
- **Limitations**:
  - The script relies on static HTML processing. Dynamic Single Page Applications (SPAs) that load pricing or metadata via JavaScript after page load will not be parsed properly.
  - Basic keyword detection for CAPTCHAs might yield false positives on articles talking about "CAPTCHAs".

## Ethical Considerations
- Web scraping consumes target server resources. We explicitly throttle requests (polite delays and exponential backoff) to strictly adhere to the golden rule of ethical web scraping: **Do no harm.**
- We check `robots.txt` automatically before every domain access, respecting bot exclusion standards.
- We identify as `ScraperInternBot/1.0`, ensuring transparency about our traffic.

---

## Evaluation Questions & Answers

### 1. Functional Requirements Output
**Q: Explain how robots.txt rules differ for User-agent: * and specific user agents. Which one does your scraper follow and why?**
`User-agent: *` acts as a catch-all for any bot that hasn't been explicitly named. Specific user agents (e.g., `User-agent: Googlebot`) define rules tailored to that particular bot, which override the `*` rules. Our scraper, by default, identifies as `ScraperInternBot/1.0`. We look for specific rules for our bot. If none exist, we fall back to obeying the `*` rules using Python's `urllib.robotparser`. This ensures we are as compliant as possible.

### 2. Data to Extract
**Q: How do you distinguish between visible pricing and hidden structured data?**
We prioritize hidden structured data (JSON-LD matching `@type: Product`, etc.) because it is meant explicitly for machine consumption and is heavily standardized (schema.org). If missing, we fall back to scraping visible text nodes matching regex representations of currency (e.g., `\$[0-9]+`), stripping out invisible nodes (`<script>`, `<style>`).

**Q: If multiple H1 tags exist, how does your parser decide which one to return?**
The parser returns the *first* `<h1>` tag encountered in the document flow. Though modern HTML5 allows multiple `<header>` contexts, the chronologically first `<h1>` typically represents the primary title of the page or article.

**Q: If ratings are embedded in JSON-LD, how do you extract them? Explain your approach.**
I search the DOM for `<script type="application/ld+json">`. Then, I load the string using `json.loads()` and traverse the dictionary. I look for items where `@type` is `Product` or `SoftwareApplication`. Within those objects, I extract `aggregateRating.ratingValue` and `aggregateRating.reviewCount`.

### 3. Technical Constraints
**Q: How does exponential backoff improve stability compared to fixed retry delays?**
Fixed delays can cause "thundering herd" problems where multiple failing clients continuously hammer a struggling server at the exact same synchronized intervals. Exponential backoff (e.g., waiting 2s, then 4s, then 8s) combined with "jitter" (random offset) significantly reduces immediate, concentrated load on an overwhelmed server, actively giving it room to recover.

**Q: What HTTP status codes trigger a retry in your implementation? Why?**
I trigger retries on `429 Too Many Requests` (indicates rate limiting, meaning a delay helps), and server errors: `500 Internal Server Error`, `502 Bad Gateway`, `503 Service Unavailable`, and `504 Gateway Timeout`. I do *not* retry `400`, `401`, `403`, or `404` errors because these are definitive client-side configurations or missing resources that will not resolve on their own by simply waiting.

**Q: How do you programmatically detect that a page is blocked? Is keyword detection sufficient?**
Currently, we detect blocks using keyword identification (e.g., 'captcha', 'unusual traffic') inside the HTML payload. While straightforward, keyword detection is inherently brittle and prone to false positives on certain websites. A more robust programmatic method involves checking HTTP Status codes (like `403 Forbidden` from WAFs like Cloudflare/Akamai) or analyzing the HTML structure for explicit CAPTCHA `<iframe>` implementations (like `g-recaptcha`).

**Q: What are the risks of not implementing rate limiting?**
Without rate limiting, your script can issue hundreds of simultaneous requests, behaving identically to a Denial-of-Service (DoS) attack. This can take down smaller servers, spike the target's bandwidth costs, and virtually guarantees that your IP will be permanently blacklisted by basic firewalls shortly after starting.

### 4. CAPTCHA and Blocking Detection
**Q: Why should the scraper stop instead of retrying indefinitely when CAPTCHA is detected?**
Retrying against a CAPTCHA simply confirms to the target server's WAF that you are indeed an automated bot operating maliciously. It achieves nothing but wasting your bandwidth and permanently burning your IP reputation. A CAPTCHA represents an intentional access hurdle; automated systems should halt and record the block for human intervention.

### 5. Output Format
**Q: How do you handle missing fields in CSV format?**
In `.csv`, missing fields are handled by explicitly mapping dictionary keys with standard values (e.g., empty strings `""`). Using `csv.DictWriter`, if a key is absent, it defaults cleanly, preventing misaligned columns.

**Q: Why is structured JSON better suited for nested CTA data than CSV?**
CTAs have a one-to-many relationship with a Page (one page has multiple CTAs, and each CTA has a text + link). JSON handles nested objects/lists natively without data truncation. To store nested CTAs in a flat CSV, you must either serialize the array into a single delimited string (making it hard to parse later) or create sparse duplicate rows for the same URL, breaking the 1-URL-to-1-Row data integrity.

### 6. Additional Logical Challenge Section
**Q: If a website allows crawling but rate-limits aggressively, how should your scraper adapt without violating policy?**
The scraper should dynamically scale its `POLITE_DELAY_MIN` and `MAX` based on `429 Too Many Requests` headers. If a `Retry-After` header is present, the scraper must explicitly sleep for that exact duration before making any subsequent requests to that domain.

**Q: What is the difference between scraping visible DOM content and consuming structured schema data?**
Visible DOM scraping involves writing volatile regex patterns or CSS Selectors to target UI classes (e.g., `<div class="price-big">$10</div>`). This breaks instantly if the UI redesigns. Structured Schema Data (JSON-LD) is an invisible API standard (schema.org) embedded inside the HTML explicitly designed for SEO bots to consistently understand relationships, making it thousands of times more durable than DOM scraping.

**Q: When would you choose Playwright over requests and BeautifulSoup?**
When the target data exists inside a Single Page Application (SPA) (React, Angular, Vue) where the initial HTML payload is mostly empty and data is populated via asynchronous JavaScript execution. `requests` only pulls the initial HTML, whereas Playwright operates a full headless browser that executes JS and renders the final DOM state.

**Q: How would your system behave if JavaScript dynamically loads pricing after page load?**
As implemented (`requests` + `BeautifulSoup`), the system would fail to locate the pricing. The initial HTML payload returned by `requests` would likely contain an empty `<div id="price-container"></div>`, and our script evaluates the page purely statically. The pricing string would simply remain `null`.

**Q: What would break if robots.txt changes after deployment?**
Because the scraper retrieves and parses `robots.txt` dynamically at runtime using `RobotChecker`, it adapts seamlessly to changes. If a site updates `robots.txt` to disallow `/products/`, our scraper will fetch that updated rule right before scraping and automatically log a "skipped" message without us needing to redeploy or modify our code.

---
