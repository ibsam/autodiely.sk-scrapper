# 🚗 Autodiely.sk Web Scraper

A high-performance, multi-threaded web scraper for extracting automotive parts data from Autodiely.sk. Built with Python and Selenium, optimized for large-scale data collection with parallel processing capabilities.

## ✨ Features

- **🚀 High Performance**: Multi-threaded architecture with configurable parallelism
- **📊 Smart ID Management**: Automatic generation of unique IDs for brands, models, and engines
- **💾 Batch Processing**: Efficient CSV writing with configurable batch sizes
- **🔄 Resume Support**: Brand range selection for running multiple instances
- **🛡️ Robust Error Handling**: Graceful shutdown on interruption with data preservation
- **📈 Real-time Monitoring**: Memory usage tracking and progress logging
- **🎯 Data Categories**: Extracts 5 filter types (Oil, Air, Cabin, Fuel, Transmission)

## 📋 Requirements

```bash
Python 3.8+
Google Chrome/Chromium Browser
```

## 🚀 Quick Start

### 1. Clone the Repository

```bash
git clone https://github.com/ibsam/autodiely.sk-scrapper
cd autodiely-scraper
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Run the Scraper

**Basic usage (scrape all brands):**
```bash
python autodiely_scrapper.py
```

**With command-line arguments:**
```bash
# Scrape specific brand range
python autodiely_scrapper.py --start 0 --end 5

# Custom configuration
python autodiely_scrapper.py --model-threads 5 --engine-threads 8 --batch-size 100

# Run with visible browser
python autodiely_scrapper.py --no-headless

# Enable memory monitoring
python autodiely_scrapper.py --monitor-memory

# Custom output files
python autodiely_scrapper.py --output my_data.csv --log my_scraper.log
```

### 4. Command-Line Arguments

| Argument | Type | Default | Description |
|----------|------|---------|-------------|
| `--start` | int | None | Starting brand index (inclusive) |
| `--end` | int | None | Ending brand index (exclusive) |
| `--output` | str | autodiely_data.csv | Output CSV file path |
| `--log` | str | autodiely_scraper.log | Log file path |
| `--model-threads` | int | 3 | Number of parallel model threads |
| `--engine-threads` | int | 5 | Number of parallel engine threads |
| `--batch-size` | int | 50 | Batch size for CSV writing |
| `--no-headless` | flag | False | Run Chrome in visible mode |
| `--monitor-memory` | flag | False | Enable memory monitoring |

**Note:** Both `--start` and `--end` must be specified together for brand range filtering.

## 📊 Data Structure

The scraper extracts the following data:

| Column | Description |
|--------|-------------|
| Brand | Car manufacturer name (e.g., BMW, AUDI) |
| BRAND_ID | Unique brand identifier |
| Model | Car model with year range |
| MODEL_ID | Unique model identifier |
| Engine | Engine specification with power |
| engine_Id | Unique engine identifier |
| category_ID | Filter category ID (1-5) |
| Category | Filter type (Oil/Air/Cabin/Fuel/Transmission) |
| Product Code | Part number |
| manufacturer | Part manufacturer name |

## ⚙️ Configuration Options

### Threading Configuration

```python
# Conservative (Low RAM)
Model threads: 3
Engine threads: 3
Expected RAM: ~3-4 GB

# Balanced (Medium RAM)
Model threads: 5
Engine threads: 5
Expected RAM: ~6-8 GB

# Aggressive (High RAM)
Model threads: 8
Engine threads: 7
Expected RAM: ~12-15 GB
```

### Running Multiple Instances

For faster scraping, run multiple instances with different brand ranges:

```bash
# Terminal 1 - Brands 0-30
python autodiely_scrapper.py --start 0 --end 30 --output data_0_30.csv --log scraper_1.log

# Terminal 2 - Brands 30-60
python autodiely_scrapper.py --start 30 --end 60 --output data_30_60.csv --log scraper_2.log

# Terminal 3 - Brands 60-90
python autodiely_scrapper.py --start 60 --end 90 --output data_60_90.csv --log scraper_3.log
```

## 📁 Project Structure

```
autodiely-scraper/
├── autodiely_scrapper.py         # Main scraper script
├── merge_and_format.py           # CSV merging and Excel formatting
├── requirements.txt              # Python dependencies
├── README.md                      
└── output/
    ├── autodiely_data.csv        # Default output CSV
    ├── data_0_30.csv             # Instance-specific outputs
    ├── autodiely_scraper.log     # Default log file
    └── autodiely_data_formatted.xlsx
```

## 🔧 Post-Processing

### Merge Multiple CSV Files

After running multiple instances, merge the results:

```bash
python merge_and_format.py
```

This script will:
- ✅ Merge all `autodiely_data_*.csv` files
- ✅ Fix duplicate IDs (assign unique sequential IDs)
- ✅ Remove duplicate records
- ✅ Sort data by Brand → Model → Engine → Category
- ✅ Create formatted Excel file with styling

### Output Files

- `autodiely_data_merged.csv` - Cleaned merged data
- `autodiely_data_formatted.xlsx` - Formatted Excel with styling

## 📊 Performance Benchmarks

Tested on Oracle Cloud VM.Standard.E2.4 (4 OCPUs, 32GB RAM):

| Configuration | Brands | Time | Records |
|--------------|--------|------|---------|
| Single Instance (5×5) | 24 | ~2.5 hrs | ~200,000 |
| 3 Instances (5×5 each) | 72 | ~3.5 hrs | ~850,000 |

## 🛠️ Troubleshooting

### Chrome/ChromeDriver Issues

```bash
# Install Chrome
wget https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb
sudo dpkg -i google-chrome-stable_current_amd64.deb
sudo apt install -f -y

# Verify
google-chrome --version
```

### Memory Issues

If you see "LOW MEMORY" warnings:
1. Reduce thread counts (Model=3, Engine=3)
2. Decrease batch size to 30
3. Run fewer instances simultaneously

### Interrupted Scraping

Data is automatically saved in batches. To resume:
1. Check last completed brand in log file
2. Start new instance with remaining brand range
3. Merge CSV files after completion

## 🤝 Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

1. Fork the repository
2. Create your feature branch (`git checkout -b feature/YourFeature`)
3. Commit your changes (`git commit -m 'Add some commit message'`)
4. Push to the branch (`git push origin feature/YourFeature`)
5. Open a Pull Request

## 📝 License

This project is licensed under the MIT License.

## ⚠️ Disclaimer

This scraper is for educational purposes only. Please ensure you comply with Autodiely.sk's Terms of Service and robots.txt before scraping. Respect rate limits and use responsibly.

## 👨‍💻 Author

**Abdul Ibrahim Soomro**
- GitHub: [@ibsam](https://github.com/ibsam/autodiely.sk-scrapper)
- LinkedIn: [@ibrahim soomro](https://www.linkedin.com/in/ibrahim-soomro-5a5bb0124/)

## 📈 Roadmap

- [ ] Add proxy support for distributed scraping
- [ ] Implement retry mechanism for failed requests
- [ ] Add database storage option (PostgreSQL/MongoDB)
- [ ] Create web dashboard for monitoring progress
- [ ] Add Docker containerization
- [ ] Implement API for programmatic access

---

⭐ Star this repo if you found it helpful!