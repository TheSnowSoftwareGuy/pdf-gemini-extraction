# To run this code you need to install the following dependencies:
# pip install google-genai

import argparse
import logging
import sys
from pathlib import Path
from typing import Optional, List, Literal
from pydantic import BaseModel, Field

from config import Config
from file_manager import FileManager, PDFFile
from batch_processor import BatchProcessor
from result_processor import ResultProcessor
from utils import Logger, ProgressTracker, TimeUtils, BatchResult, ProcessingResult, FileUtils


# Pydantic Schema Definitions - WITHOUT numeric constraints for Gemini compatibility
class Address(BaseModel):
    street: str = Field(..., description="Complete street address")
    city: str = Field(..., description="City name")
    state: str = Field(..., description="2-letter state abbreviation")  # Removed min/max_length
    zip: str = Field(..., description="5 or 9 digit ZIP code")


class CustomerInfo(BaseModel):
    name: str = Field(..., description="Full legal entity name")
    address: Address
    property_manager: Optional[str] = Field(None, description="Property management company if mentioned")
    contact_person: Optional[str] = Field(None, description="Contact person if mentioned")


class ContractPeriod(BaseModel):
    start_date: str = Field(..., description="Contract start date in YYYY-MM format")
    end_date: str = Field(..., description="Contract end date in YYYY-MM format")


class ContractDetails(BaseModel):
    contract_period: ContractPeriod
    billing_email: Optional[str] = Field(None, description="Billing email address")
    billing_address: Optional[Address] = Field(None, description="Billing address if different from service address")


class PaymentStructure(BaseModel):
    number_of_payments: int = Field(..., description="Number of payments")  # Removed gt=0
    payment_amount: float = Field(..., description="Amount per payment")  # Removed gt=0
    payment_frequency: str = Field(..., description="Payment frequency (e.g., monthly)")


class FixedSeasonal(BaseModel):
    season_year: str = Field(..., description="Season year (e.g., 2024/2025)")
    total_amount: float = Field(..., description="Total contract amount for the season")  # Removed gt=0
    payment_structure: PaymentStructure
    included_services: str = Field(..., description="Description of included services")
    excluded_services: Optional[str] = Field(None, description="Description of excluded services")


class SnowPlowing(BaseModel):
    snow_depth_range: str = Field(..., description="Snow depth range")
    service_type: str = Field(..., description="Type of plowing service")
    price: float = Field(..., description="Service price")  # Removed ge=0
    price_unit: Literal["per_occurrence", "per_app", "per_hour", "T&M"] = Field(
        ..., description="Pricing unit"
    )


class SaltService(BaseModel):
    service_name: str = Field(..., description="Salt service description")
    price: float = Field(..., description="Service price")  # Removed ge=0
    price_unit: str = Field(..., description="Pricing unit")
    condition: Optional[str] = Field(None, description="Conditions for service")


class SidewalkService(BaseModel):
    snow_depth_range: str = Field(..., description="Snow depth range")
    service_type: str = Field(..., description="Type of sidewalk service")
    price: float = Field(..., description="Service price")  # Removed ge=0
    price_unit: str = Field(..., description="Pricing unit")


class SpecialService(BaseModel):
    service_name: str = Field(..., description="Special service name")
    price: float = Field(..., description="Service price")  # Removed ge=0
    price_unit: str = Field(..., description="Pricing unit")


class AdditionalService(BaseModel):
    service_name: str = Field(..., description="Additional service name")
    price: Optional[float] = Field(None, description="Service price if available")  # Removed ge=0
    price_unit: Optional[str] = Field(None, description="Pricing unit if applicable")
    notes: Optional[str] = Field(None, description="Additional notes about the service")


class PricingData(BaseModel):
    fixed_seasonal: List[FixedSeasonal] = Field(default_factory=list, description="Fixed seasonal contracts")
    snow_plowing: List[SnowPlowing] = Field(default_factory=list, description="Snow plowing services by depth")
    salt_services: List[SaltService] = Field(default_factory=list, description="Salt and de-icing services")
    sidewalk_services: List[SidewalkService] = Field(default_factory=list, description="Sidewalk clearing services")
    special_services: List[SpecialService] = Field(default_factory=list, description="Special services")
    additional_services: List[AdditionalService] = Field(default_factory=list, description="Other services")


class Metadata(BaseModel):
    document_type: Literal["proposal", "agreement", "amendment"] = Field(
        ..., description="Type of document"
    )
    contractor: str = Field(default="Full Care, Inc.", description="Contractor name")
    extraction_confidence: Literal["high", "medium", "low"] = Field(
        ..., description="Confidence level of extraction"
    )


class SnowRemovalContract(BaseModel):
    """Complete snow removal contract extraction schema"""
    customer_info: CustomerInfo
    contract_details: ContractDetails
    pricing_data: PricingData
    metadata: Metadata


class PDFExtractor:
    """Main PDF extraction class supporting both single and batch processing."""
    
    def __init__(self, config: Config = None):
        self.config = config or Config
        self.logger = Logger.setup_logging(
            log_level=self.config.LOG_LEVEL,
            log_file=self.config.get_log_file_path()
        )
        
        self.file_manager = FileManager(self.config)
        self.batch_processor = BatchProcessor(self.config)
        self.result_processor = ResultProcessor(self.config, self.file_manager)
        
        # Create output directory structure
        self.file_manager.create_output_directory_structure()
    
    def get_extraction_prompt(self) -> str:
        """Get the extraction prompt for snow removal contracts."""
        return """
    # Snow Removal Contract Data Extraction Task

    You are an expert data extraction specialist. Extract structured information from the provided snow removal service contract PDF and output it as JSON following the exact schema below.

    ## EXTRACTION PROCESS
    Follow these steps in order:
    1. First, identify the document type (proposal, agreement, amendment)
    2. Locate and extract customer information section
    3. Identify pricing structure type (fixed seasonal vs. per-occurrence)
    4. Extract all pricing tables systematically
    5. Verify all extracted data against the source
    6. Output final JSON with complete information

    ## JSON SCHEMA DEFINITION

    ```json
    {
    "customer_info": {
        "name": "string - Full legal entity name",
        "address": {
        "street": "string - Complete street address",
        "city": "string",
        "state": "string - 2-letter abbreviation",
        "zip": "string - 5 or 9 digit format"
        },
        "property_manager": "string or null - If mentioned",
        "contact_person": "string or null - If mentioned"
    },
    "contract_details": {
        "contract_period": {
        "start_date": "string - Format: YYYY-MM",
        "end_date": "string - Format: YYYY-MM"
        },
        "billing_email": "string or null",
        "billing_address": "object or null - Same structure as customer address"
    },
    "pricing_data": {
        "fixed_seasonal": [
        {
            "season_year": "string - e.g., '2024/2025'",
            "total_amount": "number - Total contract amount for the season",
            "payment_structure": {
            "number_of_payments": "number",
            "payment_amount": "number - Amount per payment",
            "payment_frequency": "string - e.g., 'monthly'"
            },
            "included_services": "string - Description of what's included",
            "excluded_services": "string or null - Description of what's NOT included"
        }
        ],
        "snow_plowing": [
        {
            "snow_depth_range": "string - e.g., '2\" - 3.99\"'",
            "service_type": "string - e.g., 'snowplow entire lot'",
            "price": "number - Numeric value only",
            "price_unit": "string - 'per_occurrence' or 'per_app' or 'per_hour' or 'T&M'"
        }
        ],
        "salt_services": [
        {
            "service_name": "string - Exact service description",
            "price": "number",
            "price_unit": "string",
            "condition": "string or null - e.g., 'when temp is below 18°F'"
        }
        ],
        "sidewalk_services": [
        {
            "snow_depth_range": "string",
            "service_type": "string",
            "price": "number",
            "price_unit": "string"
        }
        ],
        "special_services": [
        {
            "service_name": "string",
            "price": "number",
            "price_unit": "string"
        }
        ],
        "additional_services": [
        {
            "service_name": "string",
            "price": "number or null",
            "price_unit": "string or null",
            "notes": "string or null"
        }
        ]
    },
    "metadata": {
        "document_type": "string - 'proposal' or 'agreement' or 'amendment'",
        "contractor": "Full Care, Inc.",
        "extraction_confidence": "high|medium|low"
    }
    }
    ```

    ## EXTRACTION RULES

    ### Identifying Fixed Seasonal Pricing
    Fixed seasonal pricing has these characteristics:
    - Labeled as "All In Contract", "Annual Contract", "Seasonal Contract", or similar
    - Shows a total amount for an entire season/year
    - Includes monthly/periodic payment breakdown
    - Lists specific season years (e.g., "2024/2025", "2025/2026")
    - Often includes language about what services are included/excluded

    **IMPORTANT**: If you find fixed seasonal pricing, extract it to the `fixed_seasonal` array, NOT to `additional_services`.

    ### Customer Information
    - Extract the COMPLETE legal entity name (e.g., "Mary Institute Country Day School" not just "Mary Institute")
    - For addresses, separate street number, street name, suite/unit into the street field
    - Property management companies should be captured if mentioned (e.g., "c/o Novus Management Company")

    ### Pricing Extraction
    1. **Fixed Seasonal Contracts**: 
    - Extract each season as a separate entry in `fixed_seasonal`
    - Calculate total from monthly payments if only monthly amounts are shown
    - Note what's included (e.g., "plowing, sidewalk clearing, first refreeze salting")
    - Note what's excluded if mentioned

    2. **Snow Plowing**: Capture each depth range as a separate entry
    - Include trace amounts if listed
    - Preserve exact depth ranges (e.g., "2\" - 3.99\"")
    - Only include per-occurrence/per-app pricing here, NOT seasonal
    
    3. **Price Standardization**:
    - Convert all prices to numeric values (remove $ and commas)
    - For "T&M" (Time & Materials), use null for price and note "T&M" in price_unit
    - For percentages (e.g., "50% of..."), calculate if base price is available, otherwise note in service_name

    4. **Service Categories**:
    - Fixed annual/seasonal contracts → `fixed_seasonal`
    - Per-occurrence plowing by depth → `snow_plowing`
    - "salt", "calcium chloride", "brine" → `salt_services`
    - "sidewalk", "shovel", "path" → `sidewalk_services`
    - "storm watch", "equipment" → `special_services`
    - Everything else not fitting above → `additional_services`

    ### Missing Data Handling
    - Use null for any field that is not present in the document
    - Do not infer or estimate missing values
    - If billing address is same as service address, set billing_address to null

    ## VALIDATION CHECKLIST
    Before outputting JSON, verify:
    ☐ Fixed seasonal contracts are in `fixed_seasonal`, not `additional_services`
    ☐ All prices are numeric (no $ symbols or text)
    ☐ Dates are in YYYY-MM format
    ☐ State codes are 2 letters
    ☐ Each service has both price and price_unit
    ☐ No duplicate entries in any service category

    ## EXAMPLES

    ### Example Fixed Seasonal Input:
    "All In Contract
    Years 2024/2025 - Number of Monthly Payments: 5 - Monthly Payment Amount: $2,969.80 - Total Contract Amount: $14,849.00
    Services INCLUDED: Opening entrances, plowing snow, de-icing parking lots, shoveling sidewalks
    Services NOT included: Subsequent refreeze saltings, gutter run off"

    ### Example Output for Above:
    ```json
    {
    "pricing_data": {
        "fixed_seasonal": [
        {
            "season_year": "2024/2025",
            "total_amount": 14849.00,
            "payment_structure": {
            "number_of_payments": 5,
            "payment_amount": 2969.80,
            "payment_frequency": "monthly"
            },
            "included_services": "Opening entrances, plowing snow, de-icing parking lots, shoveling sidewalks",
            "excluded_services": "Subsequent refreeze saltings, gutter run off"
        }
        ]
    }
    }
    ```
    ### Example Input Text Snippet:
    "Pioneer Place - 333 S Kirkwood Blvd, St Louis, MO 63122
    November 2024 to December 2027
    PLOW SNOW - on main driveways minimum of 1 ½" snow
    a. 2" – 3.99" snowplow entire lot $542.00"
    b. 4" – 5.99" snowplow entire lot $678.00"
    Example Output for Above:
    json{
    "customer_info": {
        "name": "Pioneer Place",
        "address": {
        "street": "333 S Kirkwood Blvd",
        "city": "St Louis",
        "state": "MO",
        "zip": "63122"
        }
    },
    "contract_details": {
        "contract_period": {
        "start_date": "2024-11",
        "end_date": "2027-12"
        }
    },
    "pricing_data": {
        "snow_plowing": [
        {
            "snow_depth_range": "2\" - 3.99\"",
            "service_type": "snowplow entire lot",
            "price": 542.00,
            "price_unit": "per_occurrence"
        },
        {
            "snow_depth_range": "4\" - 5.99\"",
            "service_type": "snowplow entire lot",
            "price": 678.00,
            "price_unit": "per_occurrence"
        }
        ]
    }
    }

    ## FINAL INSTRUCTIONS
    1. Read the ENTIRE document before starting extraction
    2. Identify pricing structure type first (fixed seasonal vs. per-occurrence)
    3. Extract data progressively, section by section
    4. Double-check all numeric values against the source
    5. Ensure fixed seasonal contracts are NOT in additional_services
    6. Set extraction_confidence based on document clarity:
    - "high" = all data clearly visible
    - "medium" = some interpretation required
    - "low" = significant portions unclear/missing

    Output ONLY the JSON object. Do not include any explanatory text or markdown formatting around the JSON.
"""

    def process_single_pdf(self, pdf_path: str) -> dict:
        """
        Process a single PDF file.
        
        Args:
            pdf_path: Path to the PDF file.
            
        Returns:
            Extracted data dictionary.
        """
        from google import genai
        from google.genai import types
        
        self.logger.info(f"Processing single PDF: {pdf_path}")
        
        client = genai.Client(api_key=self.config.GEMINI_API_KEY)
        filepath = Path(pdf_path)
        
        if not filepath.exists():
            raise FileNotFoundError(f"PDF file not found: {pdf_path}")
        
        try:
            response = client.models.generate_content(
                        model=self.config.SINGLE_MODEL_NAME,
                contents=[
                    types.Part.from_bytes(
                        data=filepath.read_bytes(),
                        mime_type='application/pdf',
                    ),
                            self.get_extraction_prompt()
                        ],
                config={
                    "response_mime_type": "application/json",
                    "response_schema": SnowRemovalContract,
                    "temperature": 0.2,
                }
            )

            result = response.parsed
            self.logger.info(f"Successfully processed: {pdf_path}")
            return result.model_dump() if hasattr(result, 'model_dump') else result
            
        except Exception as e:
            self.logger.error(f"Failed to process {pdf_path}: {str(e)}")
            raise
    
    def process_directory_linear(self, directory: str = None) -> dict:
        """
        Process all PDF files in a directory linearly (one by one) using single file processing.
        
        Args:
            directory: Directory path. Uses config default if not provided.
            
        Returns:
            Summary of linear processing results.
        """
        self.logger.info("Starting linear processing of PDF directory")
        
        # Discover PDF files
        pdf_files = self.file_manager.discover_pdf_files(directory)
        accessible_files, inaccessible_files = self.file_manager.validate_files(pdf_files)
        
        if not accessible_files:
            self.logger.error("No accessible PDF files found")
            return {"error": "No accessible PDF files found"}
        
        # Filter out already processed files
        unprocessed_files = self.file_manager.get_unprocessed_files(accessible_files)
        
        if not unprocessed_files:
            self.logger.info("All files have already been processed")
            return {
                "message": "All files have already been processed",
                "total_files": len(accessible_files),
                "processed_files": len(accessible_files),
                "unprocessed_files": 0
            }
        
        # Get file statistics
        stats = self.file_manager.get_file_statistics(pdf_files)
        self.logger.info(f"File statistics: {stats}")
        self.logger.info(f"Processing {len(unprocessed_files)} unprocessed files out of {len(accessible_files)} total files")
        
        # Process files linearly
        results = []
        progress_tracker = ProgressTracker(len(unprocessed_files), self.logger)
        
        for i, pdf_file in enumerate(unprocessed_files, 1):
            self.logger.info(f"Processing file {i}/{len(unprocessed_files)}: {pdf_file.filename}")
            
            try:
                # Process single PDF
                result_data = self.process_single_pdf(str(pdf_file.path))
                
                # Save individual result to JSON file
                output_path = self.file_manager.get_individual_output_path(pdf_file.filename, "json")
                FileUtils.save_json(result_data, output_path)
                
                # Create processing result
                processing_result = ProcessingResult(
                    filename=pdf_file.filename,
                    success=True,
                    data=result_data,
                    processing_time_seconds=None,  # Could add timing if needed
                    file_size_mb=pdf_file.size_mb
                )
                
                results.append(processing_result)
                progress_tracker.update(True, pdf_file.filename)
                
                self.logger.info(f"Successfully processed and saved: {pdf_file.filename}")
                
            except Exception as e:
                self.logger.error(f"Failed to process {pdf_file.filename}: {str(e)}")
                
                # Create failed processing result
                processing_result = ProcessingResult(
                    filename=pdf_file.filename,
                    success=False,
                    error_message=str(e),
                    processing_time_seconds=None,
                    file_size_mb=pdf_file.size_mb
                )
                
                results.append(processing_result)
                progress_tracker.update(False, pdf_file.filename)
        
        # Create batch result for consistency with batch processing
        batch_result = BatchResult(
            batch_number=1,
            total_files=len(accessible_files),
            successful_files=sum(1 for r in results if r.success),
            failed_files=sum(1 for r in results if not r.success),
            processing_time_seconds=0,  # Could add total timing if needed
            results=results
        )
        
        # Save summary results
        saved_files = self.result_processor.save_batch_results(batch_result)
        
        # Create summary report
        summary_report = self.result_processor.create_summary_report([batch_result])
        summary_files = self.result_processor.save_summary_report(summary_report)
        
        self.logger.info(f"Linear processing complete. Summary saved: {summary_files}")
        
        return {
            "summary": summary_report,
            "batch_results": [batch_result],
            "inaccessible_files": [f.filename for f in inaccessible_files],
            "progress_summary": progress_tracker.get_summary(),
            "individual_files_saved": len([r for r in results if r.success])
        }

    def process_directory(self, directory: str = None) -> dict:
        """
        Process all PDF files in a directory using batch processing.
        
        Args:
            directory: Directory path. Uses config default if not provided.
            
        Returns:
            Summary of batch processing results.
        """
        self.logger.info("Starting batch processing of PDF directory")
        
        # Discover PDF files
        pdf_files = self.file_manager.discover_pdf_files(directory)
        accessible_files, inaccessible_files = self.file_manager.validate_files(pdf_files)
        
        if not accessible_files:
            self.logger.error("No accessible PDF files found")
            return {"error": "No accessible PDF files found"}
        
        # Get file statistics
        stats = self.file_manager.get_file_statistics(pdf_files)
        self.logger.info(f"File statistics: {stats}")
        
        # Organize files into batches
        batches = self.file_manager.organize_files_for_batching(accessible_files)
        
        # Process batches
        all_batch_results = []
        progress_tracker = ProgressTracker(len(accessible_files), self.logger)
        
        for batch_num, batch_files in enumerate(batches, 1):
            self.logger.info(f"Processing batch {batch_num}/{len(batches)} with {len(batch_files)} files")
            
            try:
                # Create batch requests
                requests = self.batch_processor.create_batch_requests(
                    batch_files, 
                    self.get_extraction_prompt(), 
                    SnowRemovalContract
                )
                
                if not requests:
                    self.logger.error(f"No requests created for batch {batch_num}")
                    continue
                
                # Create and monitor batch job
                job_name = self.batch_processor.create_batch_job(requests, batch_num)
                batch_job_result = self.batch_processor.monitor_batch_job(job_name)
                
                # Process results
                batch_result = self.batch_processor.process_batch_results(batch_job_result, batch_files)
                batch_result.batch_number = batch_num
                
                # Validate results
                batch_result.results = self.result_processor.validate_results(
                    batch_result.results, 
                    SnowRemovalContract
                )
                
                # Save batch results
                saved_files = self.result_processor.save_batch_results(batch_result)
                self.logger.info(f"Saved batch {batch_num} results: {saved_files}")
                
                all_batch_results.append(batch_result)
                
                # Update progress
                for result in batch_result.results:
                    progress_tracker.update(result.success, result.filename)
                
            except Exception as e:
                self.logger.error(f"Failed to process batch {batch_num}: {str(e)}")
                # Create failed batch result
                failed_batch = BatchResult(
                    batch_number=batch_num,
                    total_files=len(batch_files),
                    successful_files=0,
                    failed_files=len(batch_files),
                    processing_time_seconds=0,
                    results=[],
                    error_message=str(e)
                )
                all_batch_results.append(failed_batch)
        
        # Create summary report
        summary_report = self.result_processor.create_summary_report(all_batch_results)
        summary_files = self.result_processor.save_summary_report(summary_report)
        
        self.logger.info(f"Batch processing complete. Summary saved: {summary_files}")
        
        return {
            "summary": summary_report,
            "batch_results": all_batch_results,
            "inaccessible_files": [f.filename for f in inaccessible_files],
            "progress_summary": progress_tracker.get_summary()
        }


def main():
    """Main entry point for the application."""
    parser = argparse.ArgumentParser(description="PDF Extraction Tool for Snow Removal Contracts")
    parser.add_argument("--mode", choices=["single", "batch", "linear", "cleanup"], default="batch", 
                       help="Processing mode: single file, batch directory, linear directory, or cleanup processed files")
    parser.add_argument("--file", type=str, help="Path to single PDF file (for single mode)")
    parser.add_argument("--directory", type=str, help="Path to directory containing PDFs (for batch/linear mode)")
    parser.add_argument("--output", type=str, help="Output directory path")
    
    args = parser.parse_args()
    
    try:
        # Initialize configuration
        config = Config()
        if args.output:
            config.OUTPUT_DIRECTORY = args.output
        if args.directory:
            config.TARGET_DIRECTORY = args.directory
        
        # Initialize extractor
        extractor = PDFExtractor(config)
        
        if args.mode == "single":
            if not args.file:
                print("Error: --file argument is required for single mode")
                sys.exit(1)
            
            result = extractor.process_single_pdf(args.file)
            print("Extraction Result:")
            print(result)
            
        elif args.mode == "linear":
            result = extractor.process_directory_linear(args.directory)
            if "summary" in result:
                print("Linear Processing Summary:")
                print(f"Total files processed: {result['summary']['overview']['total_files_processed']}")
                print(f"Success rate: {result['summary']['overview']['overall_success_rate']:.1f}%")
                print(f"Individual files saved: {result['individual_files_saved']}")
                print(f"Processing time: {result['summary']['overview']['total_processing_time_formatted']}")
            else:
                print("Linear Processing Summary:")
                print(f"Message: {result.get('message', 'Processing completed')}")
                print(f"Total files: {result.get('total_files', 0)}")
                print(f"Processed files: {result.get('processed_files', 0)}")
                print(f"Unprocessed files: {result.get('unprocessed_files', 0)}")
            
        elif args.mode == "cleanup":
            result = extractor.file_manager.remove_processed_files(args.directory)
            print("Cleanup Summary:")
            print(f"Processed files found: {result['processed_files_found']}")
            print(f"Files removed: {result['files_removed']}")
            print(f"Files skipped: {result['files_skipped']}")
            print(f"Errors: {result['errors']}")
            
        else:  # batch mode
            result = extractor.process_directory(args.directory)
            print("Batch Processing Summary:")
            print(f"Total files processed: {result['summary']['overview']['total_files_processed']}")
            print(f"Success rate: {result['summary']['overview']['overall_success_rate']:.1f}%")
            print(f"Processing time: {result['summary']['overview']['total_processing_time_formatted']}")
            
    except Exception as e:
        print(f"Error: {str(e)}")
        sys.exit(1)


if __name__ == "__main__":
    main()
