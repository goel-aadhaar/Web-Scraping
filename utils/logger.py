import logging
import os

def setup_logger(name="scraper", log_file="scraper.log", level=logging.INFO):
    """
    Sets up a logger that outputs to both a file and the console.
    """
    logger = logging.getLogger(name)
    
    if not logger.handlers:
        logger.setLevel(level)

        # Create formatters
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )

        # File handler
        file_handler = logging.FileHandler(log_file, mode='a', encoding='utf-8')
        file_handler.setFormatter(formatter)

        # Console handler
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)

        # Add handlers
        logger.addHandler(file_handler)
        logger.addHandler(console_handler)

    return logger

# Global logger instance
logger = setup_logger()
