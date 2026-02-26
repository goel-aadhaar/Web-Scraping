from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser
from .logger import logger

class RobotChecker:
    def __init__(self, user_agent="*"):
        self.user_agent = user_agent
        self.parsers = {}

    def is_allowed(self, url):
        """
        Checks if the provided URL is allowed to be crawled according to its robots.txt.
        Uses caching to avoid fetching robots.txt multiple times for the same domain.
        """
        parsed_url = urlparse(url)
        domain = f"{parsed_url.scheme}://{parsed_url.netloc}"
        
        if domain not in self.parsers:
            robots_url = f"{domain}/robots.txt"
            parser = RobotFileParser()
            parser.set_url(robots_url)
            try:
                # Read rules from robots.txt URL
                # Note: read() uses urllib.request.urlopen internally which is synchronous.
                # Adding a timeout is highly recommended in production, but we keep it simple here.
                logger.info(f"Fetching robots.txt for domain: {domain}")
                parser.read()
                self.parsers[domain] = parser
            except Exception as e:
                logger.warning(f"Failed to fetch robots.txt for {domain}: {e}. Defaulting to allowed.")
                # If we cannot fetch robots.txt, default to allowed or keep an empty parser
                # An empty parser will return True for is_allowed by default.
                self.parsers[domain] = parser

        parser = self.parsers[domain]
        allowed = parser.can_fetch(self.user_agent, url)
        
        if not allowed:
            logger.info(f"Access to {url} is disallowed by robots.txt for User-Agent: {self.user_agent}")
            
        return allowed
