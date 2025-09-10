"""
Utility functions for PDF extraction batch processing.
"""
import json
import logging
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Union, Tuple
from dataclasses import dataclass, asdict
from pydantic import BaseModel, ValidationError


@dataclass
class ProcessingResult:
    """Represents the result of processing a single PDF file."""
    filename: str
    success: bool
    data: Optional[Dict] = None
    error_message: Optional[str] = None
    processing_time_seconds: Optional[float] = None
    file_size_mb: Optional[float] = None


@dataclass
class BatchResult:
    """Represents the result of processing a batch of PDF files."""
    batch_number: int
    total_files: int
    successful_files: int
    failed_files: int
    processing_time_seconds: float
    results: List[ProcessingResult]
    batch_job_name: Optional[str] = None
    error_message: Optional[str] = None


class ProgressTracker:
    """Tracks progress of batch processing operations."""
    
    def __init__(self, total_items: int, logger: Optional[logging.Logger] = None):
        self.total_items = total_items
        self.completed_items = 0
        self.failed_items = 0
        self.start_time = time.time()
        self.logger = logger or logging.getLogger(__name__)
    
    def update(self, success: bool = True, item_name: Optional[str] = None) -> None:
        """Update progress with a completed item."""
        if success:
            self.completed_items += 1
        else:
            self.failed_items += 1
        
        if item_name:
            self.logger.info(f"Completed: {item_name} ({'SUCCESS' if success else 'FAILED'})")
        
        self._log_progress()
    
    def _log_progress(self) -> None:
        """Log current progress."""
        elapsed_time = time.time() - self.start_time
        total_processed = self.completed_items + self.failed_items
        progress_percent = (total_processed / self.total_items) * 100 if self.total_items > 0 else 0
        
        if total_processed > 0:
            avg_time_per_item = elapsed_time / total_processed
            estimated_remaining = avg_time_per_item * (self.total_items - total_processed)
            eta = datetime.now() + timedelta(seconds=estimated_remaining)
        else:
            eta = None
        
        self.logger.info(
            f"Progress: {total_processed}/{self.total_items} ({progress_percent:.1f}%) | "
            f"Success: {self.completed_items} | Failed: {self.failed_items} | "
            f"Elapsed: {self._format_time(elapsed_time)} | "
            f"ETA: {eta.strftime('%H:%M:%S') if eta else 'N/A'}"
        )
    
    def _format_time(self, seconds: float) -> str:
        """Format time in seconds to human-readable format."""
        if seconds < 60:
            return f"{seconds:.1f}s"
        elif seconds < 3600:
            return f"{seconds/60:.1f}m"
        else:
            return f"{seconds/3600:.1f}h"
    
    def get_summary(self) -> Dict[str, Any]:
        """Get progress summary."""
        elapsed_time = time.time() - self.start_time
        total_processed = self.completed_items + self.failed_items
        
        return {
            "total_items": self.total_items,
            "completed_items": self.completed_items,
            "failed_items": self.failed_items,
            "success_rate": (self.completed_items / total_processed * 100) if total_processed > 0 else 0,
            "elapsed_time_seconds": elapsed_time,
            "elapsed_time_formatted": self._format_time(elapsed_time),
            "items_per_second": total_processed / elapsed_time if elapsed_time > 0 else 0
        }


class DataValidator:
    """Validates extracted data against Pydantic schemas."""
    
    def __init__(self, schema_class: type[BaseModel]):
        self.schema_class = schema_class
    
    def validate_data(self, data: Dict[str, Any]) -> Tuple[bool, Optional[str], Optional[BaseModel]]:
        """
        Validate data against the schema.
        
        Args:
            data: Dictionary containing extracted data.
            
        Returns:
            Tuple of (is_valid, error_message, validated_object).
        """
        try:
            validated_obj = self.schema_class(**data)
            return True, None, validated_obj
        except ValidationError as e:
            error_msg = f"Validation error: {str(e)}"
            return False, error_msg, None
        except Exception as e:
            error_msg = f"Unexpected validation error: {str(e)}"
            return False, error_msg, None


class FileUtils:
    """Utility functions for file operations."""
    
    @staticmethod
    def save_json(data: Any, file_path: str, indent: int = 2) -> None:
        """Save data as JSON file."""
        Path(file_path).parent.mkdir(parents=True, exist_ok=True)
        
        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=indent, ensure_ascii=False, default=str)
    
    @staticmethod
    def load_json(file_path: str) -> Any:
        """Load data from JSON file."""
        with open(file_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    
    @staticmethod
    def save_csv(data: List[Dict], file_path: str) -> None:
        """Save data as CSV file."""
        import csv
        
        if not data:
            return
        
        Path(file_path).parent.mkdir(parents=True, exist_ok=True)
        
        # Get all unique fieldnames from all rows
        all_fieldnames = set()
        for row in data:
            all_fieldnames.update(row.keys())
        
        with open(file_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=sorted(all_fieldnames))
            writer.writeheader()
            writer.writerows(data)
    
    @staticmethod
    def flatten_dict(d: Dict, parent_key: str = '', sep: str = '_') -> Dict:
        """Flatten nested dictionary."""
        items = []
        for k, v in d.items():
            new_key = f"{parent_key}{sep}{k}" if parent_key else k
            if isinstance(v, dict):
                items.extend(FileUtils.flatten_dict(v, new_key, sep=sep).items())
            elif isinstance(v, list):
                # Convert list to string representation
                items.append((new_key, str(v)))
            else:
                items.append((new_key, v))
        return dict(items)


class TimeUtils:
    """Utility functions for time operations."""
    
    @staticmethod
    def format_duration(seconds: float) -> str:
        """Format duration in seconds to human-readable format."""
        if seconds < 60:
            return f"{seconds:.1f} seconds"
        elif seconds < 3600:
            minutes = seconds / 60
            return f"{minutes:.1f} minutes"
        else:
            hours = seconds / 3600
            return f"{hours:.1f} hours"
    
    @staticmethod
    def get_timestamp() -> str:
        """Get current timestamp as string."""
        return datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    
    @staticmethod
    def sleep_with_progress(seconds: int, message: str = "Waiting") -> None:
        """Sleep with progress indication."""
        for i in range(seconds):
            print(f"\r{message}... {i+1}/{seconds} seconds", end="", flush=True)
            time.sleep(1)
        print()  # New line after progress


class ErrorHandler:
    """Handles and categorizes errors."""
    
    @staticmethod
    def categorize_error(error: Exception) -> str:
        """Categorize error type."""
        error_type = type(error).__name__
        error_message = str(error).lower()
        
        if "file not found" in error_message or "no such file" in error_message:
            return "FILE_NOT_FOUND"
        elif "permission denied" in error_message or "access denied" in error_message:
            return "PERMISSION_DENIED"
        elif "network" in error_message or "connection" in error_message:
            return "NETWORK_ERROR"
        elif "timeout" in error_message:
            return "TIMEOUT_ERROR"
        elif "rate limit" in error_message or "quota" in error_message:
            return "RATE_LIMIT_ERROR"
        elif "validation" in error_message or "schema" in error_message:
            return "VALIDATION_ERROR"
        elif "api" in error_message or "http" in error_message:
            return "API_ERROR"
        else:
            return "UNKNOWN_ERROR"
    
    @staticmethod
    def should_retry(error: Exception, retry_count: int, max_retries: int = 3) -> bool:
        """Determine if an error should be retried."""
        if retry_count >= max_retries:
            return False
        
        error_category = ErrorHandler.categorize_error(error)
        retryable_errors = ["NETWORK_ERROR", "TIMEOUT_ERROR", "RATE_LIMIT_ERROR", "API_ERROR"]
        
        return error_category in retryable_errors


class Logger:
    """Enhanced logging utility."""
    
    @staticmethod
    def setup_logging(log_level: str = "INFO", log_file: Optional[str] = None) -> logging.Logger:
        """Setup logging configuration."""
        logger = logging.getLogger("pdf_extraction")
        logger.setLevel(getattr(logging, log_level.upper()))
        
        # Clear existing handlers
        logger.handlers.clear()
        
        # Console handler
        console_handler = logging.StreamHandler()
        console_handler.setLevel(getattr(logging, log_level.upper()))
        console_formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        )
        console_handler.setFormatter(console_formatter)
        logger.addHandler(console_handler)
        
        # File handler
        if log_file:
            file_handler = logging.FileHandler(log_file)
            file_handler.setLevel(logging.DEBUG)
            file_formatter = logging.Formatter(
                '%(asctime)s - %(name)s - %(levelname)s - %(funcName)s:%(lineno)d - %(message)s'
            )
            file_handler.setFormatter(file_formatter)
            logger.addHandler(file_handler)
        
        return logger
