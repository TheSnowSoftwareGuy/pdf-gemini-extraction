"""
Batch processing implementation for PDF extraction using Gemini API.
"""
import json
import logging
import time
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from google import genai
from google.genai import types

from config import Config
from file_manager import PDFFile
from utils import ProgressTracker, ProcessingResult, BatchResult, TimeUtils, ErrorHandler


class BatchProcessor:
    """Handles batch processing of PDF files using Gemini API."""
    
    def __init__(self, config: Config = None):
        self.config = config or Config
        self.logger = logging.getLogger(__name__)
        self.client = genai.Client(api_key=self.config.GEMINI_API_KEY)
    
    def create_batch_requests(self, pdf_files: List[PDFFile], prompt: str, schema: Any) -> List[Dict]:
        """
        Create batch requests for PDF files.
        
        Args:
            pdf_files: List of PDFFile objects to process.
            prompt: Extraction prompt to use.
            schema: Pydantic schema for structured output.
            
        Returns:
            List of batch request dictionaries.
        """
        requests = []
        
        for i, pdf_file in enumerate(pdf_files):
            try:
                # Read PDF file
                pdf_data = pdf_file.path.read_bytes()
                
                # Create request
                request = {
                    'contents': [
                        types.Part.from_bytes(
                            data=pdf_data,
                            mime_type='application/pdf',
                        ),
                        prompt
                    ],
                    'config': {
                        'response_mime_type': 'application/json',
                        'response_schema': schema,
                        'temperature': 0.2,
                    }
                }
                
                requests.append(request)
                self.logger.debug(f"Created request for {pdf_file.filename}")
                
            except Exception as e:
                self.logger.error(f"Failed to create request for {pdf_file.filename}: {str(e)}")
                continue
        
        self.logger.info(f"Created {len(requests)} batch requests from {len(pdf_files)} files")
        return requests
    
    def create_jsonl_file(self, requests: List[Dict], output_path: str) -> str:
        """
        Create JSONL file for batch processing.
        
        Args:
            requests: List of batch request dictionaries.
            output_path: Path to save the JSONL file.
            
        Returns:
            Path to the created JSONL file.
        """
        jsonl_path = Path(output_path)
        jsonl_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(jsonl_path, 'w', encoding='utf-8') as f:
            for i, request in enumerate(requests):
                jsonl_entry = {
                    "key": f"request-{i+1:04d}",
                    "request": request
                }
                f.write(json.dumps(jsonl_entry) + '\n')
        
        self.logger.info(f"Created JSONL file: {jsonl_path} with {len(requests)} requests")
        return str(jsonl_path)
    
    def upload_jsonl_file(self, jsonl_path: str) -> str:
        """
        Upload JSONL file to Gemini File API.
        
        Args:
            jsonl_path: Path to the JSONL file.
            
        Returns:
            Name of the uploaded file.
        """
        try:
            uploaded_file = self.client.files.upload(
                file=jsonl_path,
                config=types.UploadFileConfig(
                    display_name=f'batch-requests-{TimeUtils.get_timestamp()}',
                    mime_type='application/jsonl'
                )
            )
            
            self.logger.info(f"Uploaded JSONL file: {uploaded_file.name}")
            return uploaded_file.name
            
        except Exception as e:
            self.logger.error(f"Failed to upload JSONL file: {str(e)}")
            raise
    
    def create_batch_job(self, requests: List[Dict], batch_number: int) -> str:
        """
        Create a batch job for processing requests.
        
        Args:
            requests: List of batch request dictionaries.
            batch_number: Batch number for display name.
            
        Returns:
            Batch job name.
        """
        try:
            # Calculate total size to determine if we need file upload
            total_size_mb = sum(len(json.dumps(req).encode('utf-8')) / (1024 * 1024) for req in requests)
            
            if total_size_mb > self.config.MAX_FILE_SIZE_MB:
                # Use file upload for large batches
                jsonl_path = self.create_jsonl_file(
                    requests, 
                    f"{self.config.OUTPUT_DIRECTORY}/batch_requests_{batch_number:03d}.jsonl"
                )
                uploaded_file_name = self.upload_jsonl_file(jsonl_path)
                
                batch_job = self.client.batches.create(
                    model=self.config.MODEL_NAME,
                    src=uploaded_file_name,
                    config={
                        'display_name': self.config.get_batch_display_name(batch_number),
                    }
                )
            else:
                # Use inline requests for small batches
                batch_job = self.client.batches.create(
                    model=self.config.MODEL_NAME,
                    src=requests,
                    config={
                        'display_name': self.config.get_batch_display_name(batch_number),
                    }
                )
            
            self.logger.info(f"Created batch job: {batch_job.name}")
            return batch_job.name
            
        except Exception as e:
            self.logger.error(f"Failed to create batch job: {str(e)}")
            raise
    
    def monitor_batch_job(self, job_name: str) -> Dict[str, Any]:
        """
        Monitor batch job until completion.
        
        Args:
            job_name: Name of the batch job to monitor.
            
        Returns:
            Batch job result dictionary.
        """
        self.logger.info(f"Monitoring batch job: {job_name}")
        
        completed_states = {
            'JOB_STATE_SUCCEEDED',
            'JOB_STATE_FAILED',
            'JOB_STATE_CANCELLED',
            'JOB_STATE_EXPIRED'
        }
        
        attempt = 0
        while attempt < self.config.MAX_POLLING_ATTEMPTS:
            try:
                batch_job = self.client.batches.get(name=job_name)
                current_state = batch_job.state.name
                
                self.logger.info(f"Batch job state: {current_state} (attempt {attempt + 1})")
                
                if current_state in completed_states:
                    self.logger.info(f"Batch job completed with state: {current_state}")
                    return {
                        'state': current_state,
                        'job': batch_job,
                        'success': current_state == 'JOB_STATE_SUCCEEDED'
                    }
                
                # Wait before next poll
                time.sleep(self.config.POLLING_INTERVAL_SECONDS)
                attempt += 1
                
            except Exception as e:
                self.logger.error(f"Error monitoring batch job: {str(e)}")
                if attempt >= self.config.MAX_POLLING_ATTEMPTS - 1:
                    raise
                time.sleep(self.config.POLLING_INTERVAL_SECONDS)
                attempt += 1
        
        # Timeout
        self.logger.error(f"Batch job monitoring timed out after {attempt} attempts")
        return {
            'state': 'JOB_STATE_TIMEOUT',
            'job': None,
            'success': False
        }
    
    def process_batch_results(self, batch_job_result: Dict[str, Any], pdf_files: List[PDFFile]) -> BatchResult:
        """
        Process batch job results and create BatchResult.
        
        Args:
            batch_job_result: Result from monitor_batch_job.
            pdf_files: List of PDFFile objects that were processed.
            
        Returns:
            BatchResult object.
        """
        start_time = time.time()
        results = []
        
        if not batch_job_result['success'] or not batch_job_result['job']:
            # Batch job failed
            return BatchResult(
                batch_number=0,  # Will be set by caller
                total_files=len(pdf_files),
                successful_files=0,
                failed_files=len(pdf_files),
                processing_time_seconds=time.time() - start_time,
                results=[],
                batch_job_name=batch_job_result.get('job', {}).get('name') if batch_job_result.get('job') else None,
                error_message=f"Batch job failed with state: {batch_job_result['state']}"
            )
        
        batch_job = batch_job_result['job']
        
        try:
            # Process results based on batch type
            if batch_job.dest and batch_job.dest.inlined_responses:
                # Inline responses
                results = self._process_inline_responses(
                    batch_job.dest.inlined_responses, 
                    pdf_files
                )
            elif batch_job.dest and batch_job.dest.file_name:
                # File responses
                results = self._process_file_responses(
                    batch_job.dest.file_name,
                    pdf_files
                )
            else:
                self.logger.error("No results found in batch job response")
                results = []
        
        except Exception as e:
            self.logger.error(f"Error processing batch results: {str(e)}")
            results = []
        
        # Calculate statistics
        successful_files = sum(1 for r in results if r.success)
        failed_files = len(results) - successful_files
        
        return BatchResult(
            batch_number=0,  # Will be set by caller
            total_files=len(pdf_files),
            successful_files=successful_files,
            failed_files=failed_files,
            processing_time_seconds=time.time() - start_time,
            results=results,
            batch_job_name=batch_job.name
        )
    
    def _process_inline_responses(self, responses: List, pdf_files: List[PDFFile]) -> List[ProcessingResult]:
        """Process inline responses from batch job."""
        results = []
        
        for i, response in enumerate(responses):
            if i >= len(pdf_files):
                break
            
            pdf_file = pdf_files[i]
            
            if response.response:
                try:
                    # Parse JSON response
                    data = json.loads(response.response.text)
                    results.append(ProcessingResult(
                        filename=pdf_file.filename,
                        success=True,
                        data=data,
                        file_size_mb=pdf_file.size_mb
                    ))
                except Exception as e:
                    results.append(ProcessingResult(
                        filename=pdf_file.filename,
                        success=False,
                        error_message=f"Failed to parse response: {str(e)}",
                        file_size_mb=pdf_file.size_mb
                    ))
            elif response.error:
                results.append(ProcessingResult(
                    filename=pdf_file.filename,
                    success=False,
                    error_message=f"API error: {response.error}",
                    file_size_mb=pdf_file.size_mb
                ))
            else:
                results.append(ProcessingResult(
                    filename=pdf_file.filename,
                    success=False,
                    error_message="No response or error in batch result",
                    file_size_mb=pdf_file.size_mb
                ))
        
        return results
    
    def _process_file_responses(self, file_name: str, pdf_files: List[PDFFile]) -> List[ProcessingResult]:
        """Process file responses from batch job."""
        results = []
        
        try:
            # Download result file
            file_content = self.client.files.download(file=file_name)
            content_str = file_content.decode('utf-8')
            
            # Parse JSONL content
            for line_num, line in enumerate(content_str.strip().split('\n')):
                if line_num >= len(pdf_files):
                    break
                
                pdf_file = pdf_files[line_num]
                
                try:
                    line_data = json.loads(line)
                    
                    if 'response' in line_data:
                        # Successful response
                        response_data = line_data['response']
                        if 'text' in response_data:
                            data = json.loads(response_data['text'])
                            results.append(ProcessingResult(
                                filename=pdf_file.filename,
                                success=True,
                                data=data,
                                file_size_mb=pdf_file.size_mb
                            ))
                        else:
                            results.append(ProcessingResult(
                                filename=pdf_file.filename,
                                success=False,
                                error_message="No text in response",
                                file_size_mb=pdf_file.size_mb
                            ))
                    elif 'error' in line_data:
                        # Error response
                        results.append(ProcessingResult(
                            filename=pdf_file.filename,
                            success=False,
                            error_message=f"API error: {line_data['error']}",
                            file_size_mb=pdf_file.size_mb
                        ))
                    else:
                        results.append(ProcessingResult(
                            filename=pdf_file.filename,
                            success=False,
                            error_message="Unknown response format",
                            file_size_mb=pdf_file.size_mb
                        ))
                
                except json.JSONDecodeError as e:
                    results.append(ProcessingResult(
                        filename=pdf_file.filename,
                        success=False,
                        error_message=f"Failed to parse JSONL line: {str(e)}",
                        file_size_mb=pdf_file.size_mb
                    ))
        
        except Exception as e:
            self.logger.error(f"Error processing file responses: {str(e)}")
            # Create failed results for all files
            for pdf_file in pdf_files:
                results.append(ProcessingResult(
                    filename=pdf_file.filename,
                    success=False,
                    error_message=f"Failed to process file responses: {str(e)}",
                    file_size_mb=pdf_file.size_mb
                ))
        
        return results
