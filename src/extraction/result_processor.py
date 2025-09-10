"""
Result processing and validation for PDF extraction batch processing.
"""
import json
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime

from config import Config
from file_manager import FileManager
from utils import ProcessingResult, BatchResult, DataValidator, FileUtils, TimeUtils


class ResultProcessor:
    """Processes and validates extraction results."""
    
    def __init__(self, config: Config = None, file_manager: FileManager = None):
        self.config = config or Config
        self.file_manager = file_manager or FileManager(config)
        self.logger = logging.getLogger(__name__)
    
    def validate_results(self, results: List[ProcessingResult], schema_class: type) -> List[ProcessingResult]:
        """
        Validate extraction results against schema.
        
        Args:
            results: List of ProcessingResult objects.
            schema_class: Pydantic schema class for validation.
            
        Returns:
            List of ProcessingResult objects with validation results.
        """
        validator = DataValidator(schema_class)
        validated_results = []
        
        for result in results:
            if result.success and result.data:
                is_valid, error_msg, validated_obj = validator.validate_data(result.data)
                
                if is_valid:
                    # Update result with validated object
                    result.data = validated_obj.model_dump() if hasattr(validated_obj, 'model_dump') else validated_obj
                    validated_results.append(result)
                else:
                    # Mark as failed due to validation error
                    result.success = False
                    result.error_message = error_msg
                    result.data = None
                    validated_results.append(result)
                    self.logger.warning(f"Validation failed for {result.filename}: {error_msg}")
            else:
                validated_results.append(result)
        
        return validated_results
    
    def save_batch_results(self, batch_result: BatchResult, output_formats: List[str] = None) -> Dict[str, str]:
        """
        Save batch results in specified formats.
        
        Args:
            batch_result: BatchResult object to save.
            output_formats: List of output formats (json, csv).
            
        Returns:
            Dictionary mapping format to file path.
        """
        if output_formats is None:
            output_formats = self.config.OUTPUT_FORMATS
        
        saved_files = {}
        timestamp = TimeUtils.get_timestamp()
        
        # Prepare data for export
        export_data = self._prepare_export_data(batch_result)
        
        for format_type in output_formats:
            if format_type == "json":
                file_path = self._save_json_results(batch_result, export_data, timestamp)
                saved_files["json"] = file_path
            elif format_type == "csv":
                file_path = self._save_csv_results(batch_result, export_data, timestamp)
                saved_files["csv"] = file_path
        
        return saved_files
    
    def _prepare_export_data(self, batch_result: BatchResult) -> Dict[str, Any]:
        """Prepare data for export in various formats."""
        return {
            "batch_info": {
                "batch_number": batch_result.batch_number,
                "total_files": batch_result.total_files,
                "successful_files": batch_result.successful_files,
                "failed_files": batch_result.failed_files,
                "success_rate": (batch_result.successful_files / batch_result.total_files * 100) if batch_result.total_files > 0 else 0,
                "processing_time_seconds": batch_result.processing_time_seconds,
                "processing_time_formatted": TimeUtils.format_duration(batch_result.processing_time_seconds),
                "batch_job_name": batch_result.batch_job_name,
                "timestamp": datetime.now().isoformat()
            },
            "results": [
                {
                    "filename": result.filename,
                    "success": result.success,
                    "data": result.data,
                    "error_message": result.error_message,
                    "processing_time_seconds": result.processing_time_seconds,
                    "file_size_mb": result.file_size_mb
                }
                for result in batch_result.results
            ],
            "summary": self._generate_summary(batch_result)
        }
    
    def _save_json_results(self, batch_result: BatchResult, export_data: Dict[str, Any], timestamp: str) -> str:
        """Save results as JSON file."""
        file_path = self.file_manager.get_batch_output_path(batch_result.batch_number, "json")
        FileUtils.save_json(export_data, file_path)
        self.logger.info(f"Saved JSON results: {file_path}")
        return file_path
    
    def _save_csv_results(self, batch_result: BatchResult, export_data: Dict[str, Any], timestamp: str) -> str:
        """Save results as CSV file."""
        # Flatten results for CSV export
        csv_data = []
        for result in batch_result.results:
            row = {
                "filename": result.filename,
                "success": result.success,
                "error_message": result.error_message,
                "processing_time_seconds": result.processing_time_seconds,
                "file_size_mb": result.file_size_mb
            }
            
            # Add extracted data fields if successful
            if result.success and result.data:
                flattened_data = FileUtils.flatten_dict(result.data)
                row.update(flattened_data)
            
            csv_data.append(row)
        
        file_path = self.file_manager.get_batch_output_path(batch_result.batch_number, "csv")
        FileUtils.save_csv(csv_data, file_path)
        self.logger.info(f"Saved CSV results: {file_path}")
        return file_path
    
    def _generate_summary(self, batch_result: BatchResult) -> Dict[str, Any]:
        """Generate summary statistics for batch result."""
        successful_results = [r for r in batch_result.results if r.success]
        failed_results = [r for r in batch_result.results if not r.success]
        
        # Calculate data quality metrics
        total_extracted_fields = 0
        total_possible_fields = 0
        
        for result in successful_results:
            if result.data:
                # Count non-null fields in extracted data
                non_null_fields = sum(1 for v in result.data.values() if v is not None)
                total_extracted_fields += non_null_fields
                # Assume a standard number of fields per contract (adjust as needed)
                total_possible_fields += 20  # Approximate field count
        
        data_completeness = (total_extracted_fields / total_possible_fields * 100) if total_possible_fields > 0 else 0
        
        # Error categorization
        error_categories = {}
        for result in failed_results:
            if result.error_message:
                error_type = self._categorize_error(result.error_message)
                error_categories[error_type] = error_categories.get(error_type, 0) + 1
        
        return {
            "success_rate": (batch_result.successful_files / batch_result.total_files * 100) if batch_result.total_files > 0 else 0,
            "data_completeness": data_completeness,
            "average_processing_time": sum(r.processing_time_seconds or 0 for r in batch_result.results) / len(batch_result.results) if batch_result.results else 0,
            "total_file_size_mb": sum(r.file_size_mb or 0 for r in batch_result.results),
            "error_categories": error_categories,
            "processing_efficiency": batch_result.total_files / batch_result.processing_time_seconds if batch_result.processing_time_seconds > 0 else 0
        }
    
    def _categorize_error(self, error_message: str) -> str:
        """Categorize error message."""
        error_lower = error_message.lower()
        
        if "validation" in error_lower or "schema" in error_lower:
            return "validation_error"
        elif "parse" in error_lower or "json" in error_lower:
            return "parsing_error"
        elif "api" in error_lower or "http" in error_lower:
            return "api_error"
        elif "file" in error_lower or "access" in error_lower:
            return "file_error"
        elif "timeout" in error_lower:
            return "timeout_error"
        else:
            return "unknown_error"
    
    def create_summary_report(self, all_batch_results: List[BatchResult]) -> Dict[str, Any]:
        """
        Create a comprehensive summary report for all batch results.
        
        Args:
            all_batch_results: List of all BatchResult objects.
            
        Returns:
            Summary report dictionary.
        """
        if not all_batch_results:
            return {"error": "No batch results to summarize"}
        
        total_files = sum(br.total_files for br in all_batch_results)
        total_successful = sum(br.successful_files for br in all_batch_results)
        total_failed = sum(br.failed_files for br in all_batch_results)
        total_processing_time = sum(br.processing_time_seconds for br in all_batch_results)
        
        # Aggregate error categories
        all_error_categories = {}
        for batch_result in all_batch_results:
            for result in batch_result.results:
                if not result.success and result.error_message:
                    error_type = self._categorize_error(result.error_message)
                    all_error_categories[error_type] = all_error_categories.get(error_type, 0) + 1
        
        # Calculate overall metrics
        overall_success_rate = (total_successful / total_files * 100) if total_files > 0 else 0
        average_processing_time = total_processing_time / len(all_batch_results) if all_batch_results else 0
        
        summary_report = {
            "overview": {
                "total_batches": len(all_batch_results),
                "total_files_processed": total_files,
                "total_successful": total_successful,
                "total_failed": total_failed,
                "overall_success_rate": overall_success_rate,
                "total_processing_time_seconds": total_processing_time,
                "total_processing_time_formatted": TimeUtils.format_duration(total_processing_time),
                "average_batch_processing_time": average_processing_time,
                "timestamp": datetime.now().isoformat()
            },
            "batch_details": [
                {
                    "batch_number": br.batch_number,
                    "total_files": br.total_files,
                    "successful_files": br.successful_files,
                    "failed_files": br.failed_files,
                    "success_rate": (br.successful_files / br.total_files * 100) if br.total_files > 0 else 0,
                    "processing_time_seconds": br.processing_time_seconds,
                    "batch_job_name": br.batch_job_name
                }
                for br in all_batch_results
            ],
            "error_analysis": {
                "error_categories": all_error_categories,
                "most_common_error": max(all_error_categories.items(), key=lambda x: x[1])[0] if all_error_categories else None,
                "error_rate": (total_failed / total_files * 100) if total_files > 0 else 0
            },
            "performance_metrics": {
                "files_per_second": total_files / total_processing_time if total_processing_time > 0 else 0,
                "average_batch_size": total_files / len(all_batch_results) if all_batch_results else 0,
                "processing_efficiency": total_successful / total_processing_time if total_processing_time > 0 else 0
            }
        }
        
        return summary_report
    
    def save_summary_report(self, summary_report: Dict[str, Any], output_formats: List[str] = None) -> Dict[str, str]:
        """
        Save summary report in specified formats.
        
        Args:
            summary_report: Summary report dictionary.
            output_formats: List of output formats (json, csv).
            
        Returns:
            Dictionary mapping format to file path.
        """
        if output_formats is None:
            output_formats = self.config.OUTPUT_FORMATS
        
        saved_files = {}
        timestamp = TimeUtils.get_timestamp()
        
        for format_type in output_formats:
            if format_type == "json":
                file_path = self.file_manager.get_report_path(f"summary_report_{timestamp}", "json")
                FileUtils.save_json(summary_report, file_path)
                saved_files["json"] = file_path
            elif format_type == "csv":
                # Create CSV version of summary report
                csv_data = self._convert_summary_to_csv(summary_report)
                file_path = self.file_manager.get_report_path(f"summary_report_{timestamp}", "csv")
                FileUtils.save_csv(csv_data, file_path)
                saved_files["csv"] = file_path
        
        return saved_files
    
    def _convert_summary_to_csv(self, summary_report: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Convert summary report to CSV format."""
        csv_data = []
        
        # Add overview row
        overview = summary_report.get("overview", {})
        csv_data.append({
            "section": "overview",
            "metric": "total_batches",
            "value": overview.get("total_batches", 0)
        })
        csv_data.append({
            "section": "overview",
            "metric": "total_files_processed",
            "value": overview.get("total_files_processed", 0)
        })
        csv_data.append({
            "section": "overview",
            "metric": "overall_success_rate",
            "value": overview.get("overall_success_rate", 0)
        })
        
        # Add batch details
        for batch_detail in summary_report.get("batch_details", []):
            csv_data.append({
                "section": "batch_details",
                "batch_number": batch_detail.get("batch_number", 0),
                "total_files": batch_detail.get("total_files", 0),
                "successful_files": batch_detail.get("successful_files", 0),
                "failed_files": batch_detail.get("failed_files", 0),
                "success_rate": batch_detail.get("success_rate", 0),
                "processing_time_seconds": batch_detail.get("processing_time_seconds", 0)
            })
        
        # Add error analysis
        error_categories = summary_report.get("error_analysis", {}).get("error_categories", {})
        for error_type, count in error_categories.items():
            csv_data.append({
                "section": "error_analysis",
                "error_type": error_type,
                "count": count
            })
        
        return csv_data
