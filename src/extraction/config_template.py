"""
Configuration template for PDF extraction batch processing.
Copy this file to config.py and fill in your values.
"""
import os
from typing import List, Optional
from pathlib import Path


class Config:
    """Configuration class for PDF extraction batch processing."""
    
    # API Configuration
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "your_api_key_here")
    MODEL_NAME: str = "gemini-2.5-pro"  # Use Flash for batch processing (cost-effective)
    SINGLE_MODEL_NAME: str = "gemini-2.5-pro"  # Use Pro for single file processing
    
    # Directory Configuration
    TARGET_DIRECTORY: str = os.getenv(
        "TARGET_DIRECTORY", 
        r"C:\path\to\your\pdf\directory"
    )
    OUTPUT_DIRECTORY: str = os.getenv("OUTPUT_DIRECTORY", "./results")
    
    # Processing Configuration
    BATCH_SIZE: int = int(os.getenv("BATCH_SIZE", "50"))
    MAX_FILE_SIZE_MB: int = 20
    MAX_BATCH_SIZE_MB: int = 2000
    MAX_FILES_PER_BATCH: int = 100
    
    # Output Configuration
    OUTPUT_FORMATS: List[str] = ["json", "csv"]
    INCLUDE_ERRORS: bool = True
    CREATE_SUMMARY_REPORT: bool = True
    
    # Batch Processing Configuration
    BATCH_DISPLAY_NAME_PREFIX: str = "snow-contract-extraction"
    POLLING_INTERVAL_SECONDS: int = 30
    MAX_POLLING_ATTEMPTS: int = 2880  # 24 hours with 30-second intervals
    
    # Logging Configuration
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    LOG_FILE: str = "pdf_extraction.log"
    
    # File Processing Configuration
    SUPPORTED_EXTENSIONS: List[str] = [".pdf"]
    MAX_PDF_PAGES: int = 1000  # Gemini limit
    
    @classmethod
    def validate(cls) -> bool:
        """Validate configuration settings."""
        if not cls.GEMINI_API_KEY or cls.GEMINI_API_KEY == "your_api_key_here":
            raise ValueError("GEMINI_API_KEY environment variable is required")
        
        if not Path(cls.TARGET_DIRECTORY).exists():
            raise ValueError(f"Target directory does not exist: {cls.TARGET_DIRECTORY}")
        
        # Create output directory if it doesn't exist
        Path(cls.OUTPUT_DIRECTORY).mkdir(parents=True, exist_ok=True)
        
        return True
    
    @classmethod
    def get_batch_display_name(cls, batch_number: int) -> str:
        """Generate display name for batch job."""
        return f"{cls.BATCH_DISPLAY_NAME_PREFIX}-batch-{batch_number}"
    
    @classmethod
    def get_output_file_path(cls, filename: str, format_type: str = "json") -> str:
        """Generate output file path."""
        output_dir = Path(cls.OUTPUT_DIRECTORY)
        return str(output_dir / f"{filename}.{format_type}")
    
    @classmethod
    def get_log_file_path(cls) -> str:
        """Get log file path."""
        return str(Path(cls.OUTPUT_DIRECTORY) / cls.LOG_FILE)


# Validate configuration on import
try:
    Config.validate()
except ValueError as e:
    print(f"Configuration validation failed: {e}")
    print("Please set the required environment variables and ensure directories exist.")
