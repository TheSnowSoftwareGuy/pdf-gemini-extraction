"""
File discovery and management for PDF extraction batch processing.
"""
import os
import logging
from pathlib import Path
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass
from config import Config


@dataclass
class PDFFile:
    """Represents a PDF file to be processed."""
    path: Path
    filename: str
    size_mb: float
    accessible: bool
    error_message: Optional[str] = None


class FileManager:
    """Manages PDF file discovery, validation, and organization."""
    
    def __init__(self, config: Config = None):
        self.config = config or Config
        self.logger = logging.getLogger(__name__)
    
    def discover_pdf_files(self, directory: Optional[str] = None) -> List[PDFFile]:
        """
        Discover all PDF files in the target directory.
        
        Args:
            directory: Optional directory path. Uses config default if not provided.
            
        Returns:
            List of PDFFile objects representing discovered PDFs.
        """
        target_dir = Path(directory or self.config.TARGET_DIRECTORY)
        
        if not target_dir.exists():
            raise FileNotFoundError(f"Directory does not exist: {target_dir}")
        
        self.logger.info(f"Discovering PDF files in: {target_dir}")
        
        pdf_files = []
        for file_path in target_dir.rglob("*"):
            if file_path.is_file() and file_path.suffix.lower() in self.config.SUPPORTED_EXTENSIONS:
                pdf_file = self._create_pdf_file(file_path)
                pdf_files.append(pdf_file)
        
        self.logger.info(f"Discovered {len(pdf_files)} PDF files")
        return pdf_files
    
    def _create_pdf_file(self, file_path: Path) -> PDFFile:
        """Create a PDFFile object from a file path."""
        try:
            size_mb = file_path.stat().st_size / (1024 * 1024)
            accessible = True
            error_message = None
            
            # Check if file is accessible
            if not os.access(file_path, os.R_OK):
                accessible = False
                error_message = "File is not readable"
            elif size_mb > self.config.MAX_FILE_SIZE_MB:
                accessible = False
                error_message = f"File size ({size_mb:.2f}MB) exceeds limit ({self.config.MAX_FILE_SIZE_MB}MB)"
            
        except Exception as e:
            accessible = False
            error_message = f"Error accessing file: {str(e)}"
            size_mb = 0
        
        return PDFFile(
            path=file_path,
            filename=file_path.name,
            size_mb=size_mb,
            accessible=accessible,
            error_message=error_message
        )
    
    def validate_files(self, pdf_files: List[PDFFile]) -> Tuple[List[PDFFile], List[PDFFile]]:
        """
        Validate PDF files and separate accessible from inaccessible ones.
        
        Args:
            pdf_files: List of PDFFile objects to validate.
            
        Returns:
            Tuple of (accessible_files, inaccessible_files).
        """
        accessible_files = []
        inaccessible_files = []
        
        for pdf_file in pdf_files:
            if pdf_file.accessible:
                accessible_files.append(pdf_file)
            else:
                inaccessible_files.append(pdf_file)
                self.logger.warning(f"Inaccessible file: {pdf_file.filename} - {pdf_file.error_message}")
        
        self.logger.info(f"Validation complete: {len(accessible_files)} accessible, {len(inaccessible_files)} inaccessible")
        return accessible_files, inaccessible_files
    
    def organize_files_for_batching(self, pdf_files: List[PDFFile]) -> List[List[PDFFile]]:
        """
        Organize PDF files into batches based on size and count limits.
        
        Args:
            pdf_files: List of accessible PDFFile objects.
            
        Returns:
            List of batches, where each batch is a list of PDFFile objects.
        """
        if not pdf_files:
            return []
        
        batches = []
        current_batch = []
        current_batch_size_mb = 0
        
        for pdf_file in pdf_files:
            # Check if adding this file would exceed limits
            if (len(current_batch) >= self.config.MAX_FILES_PER_BATCH or
                current_batch_size_mb + pdf_file.size_mb > self.config.MAX_BATCH_SIZE_MB):
                
                # Start a new batch
                if current_batch:
                    batches.append(current_batch)
                    current_batch = []
                    current_batch_size_mb = 0
            
            current_batch.append(pdf_file)
            current_batch_size_mb += pdf_file.size_mb
        
        # Add the last batch if it has files
        if current_batch:
            batches.append(current_batch)
        
        self.logger.info(f"Organized {len(pdf_files)} files into {len(batches)} batches")
        for i, batch in enumerate(batches):
            batch_size_mb = sum(f.size_mb for f in batch)
            self.logger.info(f"Batch {i+1}: {len(batch)} files, {batch_size_mb:.2f}MB")
        
        return batches
    
    def get_file_statistics(self, pdf_files: List[PDFFile]) -> Dict:
        """
        Get statistics about the PDF files.
        
        Args:
            pdf_files: List of PDFFile objects.
            
        Returns:
            Dictionary containing file statistics.
        """
        if not pdf_files:
            return {
                "total_files": 0,
                "accessible_files": 0,
                "inaccessible_files": 0,
                "total_size_mb": 0,
                "average_size_mb": 0,
                "largest_file_mb": 0,
                "smallest_file_mb": 0
            }
        
        accessible_files = [f for f in pdf_files if f.accessible]
        inaccessible_files = [f for f in pdf_files if not f.accessible]
        
        sizes = [f.size_mb for f in accessible_files]
        
        return {
            "total_files": len(pdf_files),
            "accessible_files": len(accessible_files),
            "inaccessible_files": len(inaccessible_files),
            "total_size_mb": sum(sizes),
            "average_size_mb": sum(sizes) / len(sizes) if sizes else 0,
            "largest_file_mb": max(sizes) if sizes else 0,
            "smallest_file_mb": min(sizes) if sizes else 0
        }
    
    def create_output_directory_structure(self) -> None:
        """Create the output directory structure."""
        output_dir = Path(self.config.OUTPUT_DIRECTORY)
        
        # Create main output directory
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Create subdirectories
        subdirs = ["batch_results", "individual_results", "logs", "reports"]
        for subdir in subdirs:
            (output_dir / subdir).mkdir(exist_ok=True)
        
        self.logger.info(f"Created output directory structure: {output_dir}")
    
    def get_batch_output_path(self, batch_number: int, format_type: str = "json") -> str:
        """Get output path for a batch result."""
        output_dir = Path(self.config.OUTPUT_DIRECTORY) / "batch_results"
        return str(output_dir / f"batch_{batch_number:03d}_results.{format_type}")
    
    def get_individual_output_path(self, filename: str, format_type: str = "json") -> str:
        """Get output path for an individual file result."""
        output_dir = Path(self.config.OUTPUT_DIRECTORY) / "individual_results"
        # Remove .pdf extension and add format extension
        base_name = Path(filename).stem
        return str(output_dir / f"{base_name}_result.{format_type}")
    
    def get_report_path(self, report_name: str, format_type: str = "json") -> str:
        """Get output path for a report."""
        output_dir = Path(self.config.OUTPUT_DIRECTORY) / "reports"
        return str(output_dir / f"{report_name}.{format_type}")
    
    def get_processed_files(self) -> set:
        """
        Get a set of PDF filenames that have already been processed.
        
        Returns:
            Set of PDF filenames (without extension) that have been processed.
        """
        individual_results_dir = Path(self.config.OUTPUT_DIRECTORY) / "individual_results"
        
        if not individual_results_dir.exists():
            return set()
        
        processed_files = set()
        for result_file in individual_results_dir.glob("*_result.json"):
            # Extract the original filename from the result filename
            # Format: "original_filename_result.json" -> "original_filename"
            original_name = result_file.stem.replace("_result", "")
            processed_files.add(original_name)
        
        return processed_files
    
    def get_unprocessed_files(self, pdf_files: List[PDFFile]) -> List[PDFFile]:
        """
        Filter out PDF files that have already been processed.
        
        Args:
            pdf_files: List of PDFFile objects to filter.
            
        Returns:
            List of PDFFile objects that haven't been processed yet.
        """
        processed_files = self.get_processed_files()
        unprocessed_files = []
        
        for pdf_file in pdf_files:
            # Get filename without extension
            filename_without_ext = Path(pdf_file.filename).stem
            
            if filename_without_ext not in processed_files:
                unprocessed_files.append(pdf_file)
            else:
                self.logger.info(f"Skipping already processed file: {pdf_file.filename}")
        
        self.logger.info(f"Found {len(unprocessed_files)} unprocessed files out of {len(pdf_files)} total files")
        return unprocessed_files
    
    def remove_processed_files(self, target_directory: str = None) -> dict:
        """
        Remove PDF files from target directory that have already been processed.
        
        Args:
            target_directory: Directory to clean. Uses config default if not provided.
            
        Returns:
            Dictionary with removal statistics.
        """
        target_dir = Path(target_directory or self.config.TARGET_DIRECTORY)
        
        if not target_dir.exists():
            raise FileNotFoundError(f"Target directory does not exist: {target_dir}")
        
        # Get processed files
        processed_files = self.get_processed_files()
        
        if not processed_files:
            self.logger.info("No processed files found. Nothing to remove.")
            return {
                "processed_files_found": 0,
                "files_removed": 0,
                "files_skipped": 0,
                "errors": 0
            }
        
        # Find PDF files in target directory
        pdf_files_in_target = []
        for file_path in target_dir.rglob("*"):
            if file_path.is_file() and file_path.suffix.lower() in self.config.SUPPORTED_EXTENSIONS:
                pdf_files_in_target.append(file_path)
        
        # Remove processed files
        removed_count = 0
        skipped_count = 0
        error_count = 0
        
        for pdf_file_path in pdf_files_in_target:
            filename_without_ext = pdf_file_path.stem
            
            if filename_without_ext in processed_files:
                try:
                    pdf_file_path.unlink()  # Remove the file
                    removed_count += 1
                    self.logger.info(f"Removed processed file: {pdf_file_path.name}")
                except Exception as e:
                    error_count += 1
                    self.logger.error(f"Failed to remove {pdf_file_path.name}: {str(e)}")
            else:
                skipped_count += 1
        
        result = {
            "processed_files_found": len(processed_files),
            "files_removed": removed_count,
            "files_skipped": skipped_count,
            "errors": error_count
        }
        
        self.logger.info(f"Cleanup complete: {removed_count} files removed, {skipped_count} files skipped, {error_count} errors")
        return result
