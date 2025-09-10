# Batch Processing Implementation Plan for PDF Extraction

## Overview
This plan outlines the refactoring of `pdf_extractor.py` to support batch processing of all PDF files in the target directory using Gemini API's Batch Mode. The implementation will leverage Gemini's batch processing capabilities to process multiple PDFs efficiently at 50% of the standard cost.

## Current State Analysis
- **Current Implementation**: Single PDF processing using `gemini-2.5-pro` model
- **Target Directory**: Contains 95+ PDF files (snow removal contracts)
- **Current Schema**: Well-defined Pydantic models for structured output
- **Current Prompt**: Comprehensive extraction instructions for snow removal contracts

## Implementation Strategy

### 1. Architecture Overview
The refactored solution will support both:
- **Batch Mode**: For processing all PDFs in the target directory (recommended for large volumes)
- **Single Mode**: For processing individual PDFs (backward compatibility)

### 2. Key Components

#### 2.1 File Discovery and Management
- **PDF Discovery**: Scan target directory for all `.pdf` files
- **File Validation**: Check file accessibility and size limits
- **Progress Tracking**: Track processing status for each file

#### 2.2 Batch Processing Implementation
- **JSONL File Generation**: Create input file for batch processing
- **File Upload**: Use Gemini File API for large files (>20MB total)
- **Batch Job Management**: Create, monitor, and retrieve batch results
- **Error Handling**: Comprehensive error handling for failed requests

#### 2.3 Output Management
- **Structured Results**: Parse and validate JSON responses
- **Error Reporting**: Track and report failed extractions
- **Export Options**: Save results to JSON, CSV, or database

### 3. Technical Implementation Details

#### 3.1 Batch Mode Configuration
```python
# Batch processing configuration
BATCH_CONFIG = {
    "model": "gemini-2.5-flash",  # Use Flash for batch processing (cost-effective)
    "display_name": "snow-contract-extraction-batch",
    "max_file_size": "2GB",  # Gemini batch limit
    "target_turnaround": "24_hours"
}
```

#### 3.2 File Processing Strategy
- **Small Batches** (<20MB total): Use inline requests
- **Large Batches** (>20MB total): Use JSONL file upload
- **Individual Files** (>20MB): Use File API for upload

#### 3.3 Error Handling Strategy
- **File Access Errors**: Skip inaccessible files, log errors
- **Processing Errors**: Track failed requests in batch results
- **Validation Errors**: Validate extracted data against schema
- **Retry Logic**: Implement retry for transient failures

### 4. Implementation Steps

#### Phase 1: Core Refactoring
1. **Extract Configuration**: Move hardcoded values to configuration
2. **Create File Discovery**: Implement PDF file scanning
3. **Refactor Main Function**: Support both single and batch modes
4. **Add Progress Tracking**: Implement progress monitoring

#### Phase 2: Batch Processing Implementation
1. **JSONL Generation**: Create batch request file
2. **Batch Job Management**: Implement job creation and monitoring
3. **Result Processing**: Parse and validate batch results
4. **Error Handling**: Comprehensive error management

#### Phase 3: Output and Reporting
1. **Result Export**: Multiple output formats (JSON, CSV)
2. **Summary Reports**: Processing statistics and error summaries
3. **Logging**: Comprehensive logging for debugging
4. **Documentation**: Update usage documentation

### 5. File Structure Changes

#### 5.1 New Files
```
pdf_extractor/
├── config.py              # Configuration management
├── batch_processor.py     # Batch processing logic
├── file_manager.py        # File discovery and management
├── result_processor.py    # Result parsing and validation
├── utils.py              # Utility functions
└── requirements.txt      # Dependencies
```

#### 5.2 Modified Files
```
pdf_extractor.py          # Main entry point (refactored)
```

### 6. Configuration Options

#### 6.1 Environment Variables
```bash
GEMINI_API_KEY=your_api_key
TARGET_DIRECTORY=path_to_pdf_directory
OUTPUT_DIRECTORY=path_for_results
BATCH_SIZE=50  # Optional: process in smaller batches
```

#### 6.2 Configuration File
```python
# config.py
class Config:
    # API Configuration
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
    MODEL_NAME = "gemini-2.5-flash"  # Use Flash for batch processing
    
    # Directory Configuration
    TARGET_DIRECTORY = os.getenv("TARGET_DIRECTORY", "default_path")
    OUTPUT_DIRECTORY = os.getenv("OUTPUT_DIRECTORY", "./results")
    
    # Processing Configuration
    BATCH_SIZE = int(os.getenv("BATCH_SIZE", "50"))
    MAX_FILE_SIZE_MB = 20
    MAX_BATCH_SIZE_MB = 2000
    
    # Output Configuration
    OUTPUT_FORMATS = ["json", "csv"]
    INCLUDE_ERRORS = True
```

### 7. Usage Examples

#### 7.1 Batch Processing All PDFs
```python
from pdf_extractor import BatchProcessor

processor = BatchProcessor()
results = processor.process_directory(
    directory="C:/path/to/pdfs",
    output_dir="./results"
)
```

#### 7.2 Single PDF Processing (Backward Compatibility)
```python
from pdf_extractor import PDFExtractor

extractor = PDFExtractor()
result = extractor.process_single_pdf("path/to/single.pdf")
```

### 8. Error Handling and Monitoring

#### 8.1 Error Categories
- **File Errors**: Inaccessible files, corrupted PDFs
- **API Errors**: Rate limits, authentication, service errors
- **Processing Errors**: Invalid responses, schema validation failures
- **System Errors**: Memory, disk space, network issues

#### 8.2 Monitoring and Logging
- **Progress Tracking**: Real-time progress updates
- **Error Logging**: Detailed error logs with context
- **Performance Metrics**: Processing time, success rates
- **Result Validation**: Schema validation and data quality checks

### 9. Performance Considerations

#### 9.1 Batch Size Optimization
- **Small Batches**: 10-20 files for faster results
- **Large Batches**: 50+ files for cost efficiency
- **File Size Limits**: Respect 20MB inline limit, 2GB file limit

#### 9.2 Cost Optimization
- **Model Selection**: Use `gemini-2.5-flash` for batch processing (50% cost)
- **Batch Processing**: 50% cost reduction vs. individual requests
- **Efficient Prompting**: Optimize prompt length for token efficiency

### 10. Testing Strategy

#### 10.1 Unit Tests
- File discovery and validation
- JSONL generation
- Result parsing and validation
- Error handling scenarios

#### 10.2 Integration Tests
- End-to-end batch processing
- Error recovery scenarios
- Performance under load
- Schema validation

#### 10.3 Test Data
- Sample PDF files of various sizes
- Mock API responses
- Error scenarios and edge cases

### 11. Deployment Considerations

#### 11.1 Dependencies
```txt
google-genai>=0.8.0
pydantic>=2.0.0
pathlib
typing
os
json
time
logging
```

#### 11.2 Environment Setup
- Python 3.8+
- Valid Gemini API key
- Sufficient disk space for results
- Network access to Gemini API

### 12. Success Metrics

#### 12.1 Processing Metrics
- **Success Rate**: >95% successful extractions
- **Processing Time**: Complete batch within 24 hours
- **Cost Efficiency**: 50% cost reduction vs. individual processing
- **Data Quality**: >90% schema validation success

#### 12.2 User Experience
- **Ease of Use**: Simple command-line interface
- **Progress Visibility**: Clear progress tracking
- **Error Reporting**: Actionable error messages
- **Result Quality**: Accurate and complete data extraction

## Implementation Timeline

### Week 1: Core Refactoring
- Extract configuration and utilities
- Implement file discovery
- Refactor main processing logic
- Add basic error handling

### Week 2: Batch Processing
- Implement JSONL generation
- Add batch job management
- Create result processing logic
- Implement comprehensive error handling

### Week 3: Testing and Optimization
- Unit and integration testing
- Performance optimization
- Error handling refinement
- Documentation updates

### Week 4: Deployment and Validation
- Deploy to production environment
- Process sample batch
- Validate results and performance
- Final documentation and training

## Risk Mitigation

### Technical Risks
- **API Rate Limits**: Implement exponential backoff and retry logic
- **File Size Limits**: Use File API for large files, batch splitting
- **Memory Issues**: Process files in chunks, stream large responses
- **Network Failures**: Implement robust retry mechanisms

### Business Risks
- **Cost Overruns**: Monitor usage, implement cost controls
- **Data Quality**: Comprehensive validation and error reporting
- **Processing Delays**: Set realistic expectations, provide progress updates
- **Security**: Secure API key management, data privacy compliance

## Conclusion

This implementation plan provides a comprehensive approach to refactoring the PDF extraction system for batch processing. The solution will be cost-effective, scalable, and maintainable while preserving the existing functionality for single PDF processing.

The key benefits include:
- **50% cost reduction** through batch processing
- **Scalable processing** of large PDF collections
- **Robust error handling** and monitoring
- **Flexible output formats** for downstream processing
- **Backward compatibility** with existing single-file processing

The implementation follows Gemini API best practices and leverages the full capabilities of the batch processing system for optimal performance and cost efficiency.
