# PDF Extraction Tool for Snow Removal Contracts

A comprehensive tool for extracting structured data from snow removal contract PDFs using Google's Gemini API with support for both single file and batch processing.

## Features

- **Batch Processing**: Process multiple PDFs efficiently using Gemini's Batch Mode (50% cost reduction)
- **Single File Processing**: Process individual PDFs with high accuracy
- **Structured Output**: Extract data into well-defined JSON schemas
- **Progress Tracking**: Real-time monitoring of batch processing
- **Error Handling**: Comprehensive error management and reporting
- **Multiple Output Formats**: Export results as JSON and CSV
- **Validation**: Schema validation for extracted data

## Installation

1. Install dependencies:
```bash
pip install -r requirements.txt
```

2. Set up your Gemini API key:
```bash
export GEMINI_API_KEY="your_api_key_here"
```

## Usage

### Batch Processing (Recommended for Large Volumes)

Process all PDF files in a directory using Gemini's Batch Mode (50% cost savings):

```bash
python pdf_extractor.py --mode batch --directory "path/to/pdf/directory"
```

### Linear Processing (Recommended for Small Volumes)

Process all PDF files in a directory one by one, saving each result to a separate JSON file:

```bash
python pdf_extractor.py --mode linear --directory "path/to/pdf/directory"
```

### Single File Processing

Process a single PDF file:

```bash
python pdf_extractor.py --mode single --file "path/to/single.pdf"
```

### Command Line Options

- `--mode`: Processing mode (`single`, `batch`, `linear`, or `cleanup`, default: `batch`)
- `--file`: Path to single PDF file (required for single mode)
- `--directory`: Path to directory containing PDFs (for batch/linear/cleanup mode)
- `--output`: Output directory path (default: `./results`)

### Environment Variables

- `GEMINI_API_KEY`: Your Gemini API key (required)
- `TARGET_DIRECTORY`: Default directory for PDF files
- `OUTPUT_DIRECTORY`: Default output directory
- `BATCH_SIZE`: Number of files per batch (default: 50)
- `LOG_LEVEL`: Logging level (default: INFO)

## Configuration

The tool uses a configuration system that can be customized via environment variables or by modifying `config.py`:

```python
# Key configuration options
MODEL_NAME = "gemini-2.5-flash"  # For batch processing
SINGLE_MODEL_NAME = "gemini-2.5-pro"  # For single file processing
MAX_FILE_SIZE_MB = 20
MAX_BATCH_SIZE_MB = 2000
BATCH_SIZE = 50
```

## Output Structure

The tool creates the following output structure:

```
results/
├── batch_results/          # Individual batch results
├── individual_results/     # Single file results
├── reports/               # Summary reports
└── logs/                  # Log files
```

## Data Schema

The tool extracts the following structured data from snow removal contracts:

- **Customer Information**: Name, address, property manager, contact person
- **Contract Details**: Period, billing information
- **Pricing Data**: Fixed seasonal contracts, snow plowing, salt services, etc.
- **Metadata**: Document type, contractor, extraction confidence

## Batch Processing Benefits

- **50% Cost Reduction**: Batch processing is priced at 50% of standard API costs
- **Efficient Processing**: Process large volumes of PDFs automatically
- **24-Hour Turnaround**: Target completion time (often much faster)
- **Progress Monitoring**: Real-time status updates

## Error Handling

The tool provides comprehensive error handling:

- **File Access Errors**: Skip inaccessible files, log errors
- **Processing Errors**: Track failed requests in batch results
- **Validation Errors**: Validate extracted data against schema
- **Retry Logic**: Automatic retry for transient failures

## Examples

### Process All PDFs in Default Directory

```bash
python pdf_extractor.py
```

### Process Specific Directory (Batch Mode)

```bash
python pdf_extractor.py --directory "C:/path/to/contracts" --output "C:/path/to/results"
```

### Process Directory Linearly (Individual JSON Files)

```bash
python pdf_extractor.py --mode linear --directory "C:/path/to/contracts"
```

### Process Single File

```bash
python pdf_extractor.py --mode single --file "contract.pdf"
```

### Clean Up Processed Files

Remove PDF files from target directory that have already been processed:

```bash
python pdf_extractor.py --mode cleanup --directory "path/to/pdf/directory"
```

## Logging

The tool provides detailed logging:

- **Console Output**: Real-time progress updates
- **Log Files**: Detailed logs saved to `results/logs/`
- **Error Tracking**: Comprehensive error categorization and reporting

## Performance

- **Batch Size**: Optimized for 50-100 files per batch
- **File Size Limits**: Supports files up to 2GB using File API
- **Processing Speed**: Typically processes 10-20 files per minute
- **Cost Efficiency**: 50% cost reduction through batch processing

## Troubleshooting

### Common Issues

1. **API Key Not Set**: Ensure `GEMINI_API_KEY` environment variable is set
2. **Directory Not Found**: Verify the target directory path exists
3. **File Access Errors**: Check file permissions and accessibility
4. **Batch Job Timeout**: Large batches may take up to 24 hours

### Error Categories

- `FILE_NOT_FOUND`: PDF file not accessible
- `VALIDATION_ERROR`: Extracted data doesn't match schema
- `API_ERROR`: Gemini API issues
- `NETWORK_ERROR`: Connection problems
- `TIMEOUT_ERROR`: Processing timeout

## Support

For issues or questions:

1. Check the log files in `results/logs/`
2. Verify your API key and permissions
3. Ensure PDF files are accessible and valid
4. Review the error categories in the summary report

## License

This tool is designed for processing snow removal contracts and follows Google's Gemini API terms of service.
