"""
Autodiely.sk Web Scraper - Production Version
A high-performance multi-threaded scraper for automotive parts data

Features:
- Multi-threaded parallel processing
- Automatic ID generation for brands, models, and engines
- Batch CSV writing for efficiency
- Graceful shutdown with data preservation
- Memory monitoring and resource management
- Support for multiple concurrent instances

Author: Abdul Rafay Ahmed
GitHub: https://github.com/yourusername/autodiely-scraper
"""

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager
from concurrent.futures import ThreadPoolExecutor, as_completed
from threading import Lock, Event
import csv
import time
import os
import signal
import sys
import atexit
import psutil
import logging

# Suppress verbose logging from external libraries
logging.getLogger('WDM').setLevel(logging.WARNING)
logging.getLogger('selenium').setLevel(logging.WARNING)
logging.getLogger('urllib3').setLevel(logging.WARNING)


class AutodielyScraperV2:
    """
    Main scraper class for Autodiely.sk website
    Handles multi-threaded data extraction with resource management
    """
    
    def __init__(self, headless=True, output_file='autodiely_data.csv', 
                 log_file='autodiely_scraper.log', model_threads=3, 
                 engine_threads=5, batch_size=50):
        """
        Initialize the scraper with configuration
        
        Args:
            headless (bool): Run Chrome in headless mode
            output_file (str): Path to output CSV file
            log_file (str): Path to log file
            model_threads (int): Number of parallel model threads
            engine_threads (int): Number of parallel engine threads per model
            batch_size (int): Number of records to buffer before writing
        """
        self.base_url = "https://www.autodiely.sk"
        self.headless = headless
        self.output_file = output_file
        self.log_file = log_file
        self.model_threads = model_threads
        self.engine_threads = engine_threads
        self.batch_size = batch_size
        self.chromedriver_path = None
        
        # Setup logging
        self._setup_logging()
        
        # Thread-safe batch buffer for CSV writing
        self.batch_buffer = []
        self.buffer_lock = Lock()
        
        # Thread-safe ID counters
        self.brand_id_counter = 1
        self.model_id_counter = 1
        self.engine_id_counter = 1
        self.id_lock = Lock()
        
        # ID mappings to ensure uniqueness
        self.brand_ids = {}
        self.model_ids = {}
        self.engine_ids = {}
        
        # Shutdown handling
        self.shutdown_event = Event()
        self.active_drivers = []
        self.drivers_lock = Lock()
        self.active_executors = []
        self.executors_lock = Lock()
        
        # Statistics tracking
        self.total_records = 0
        self.models_completed = 0
        self.stats_lock = Lock()
        
        # Memory monitoring
        self.enable_memory_monitoring = False
        self.memory_warnings = 0
        
        # Initialize CSV file
        self._init_csv()
        
        # Register cleanup handler
        atexit.register(self.emergency_cleanup)
    
    def _setup_logging(self):
        """Configure logging for this scraper instance"""
        logger = logging.getLogger()
        logger.handlers = []
        logger.setLevel(logging.INFO)
        
        formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
        
        # File handler
        file_handler = logging.FileHandler(self.log_file)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
        
        # Console handler
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)
    
    def _init_csv(self):
        """Initialize CSV file with headers if it doesn't exist"""
        if not os.path.exists(self.output_file):
            with open(self.output_file, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow([
                    'Brand', 'BRAND_ID', 'Model ', 'MODEL_ID', 'Engine', 
                    'engine_Id', 'category_ID', 'Category', 'Product Code', 'manufacturer'
                ])
            logging.info(f"Created new CSV file: {self.output_file}")
    
    def create_driver(self):
        """
        Create and configure a Chrome WebDriver instance
        
        Returns:
            WebDriver: Configured Chrome driver or None on failure
        """
        if self.shutdown_event.is_set():
            return None
        
        options = webdriver.ChromeOptions()
        
        # Performance optimizations
        if self.headless:
            options.add_argument('--headless=new')
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')
        options.add_argument('--disable-blink-features=AutomationControlled')
        options.add_argument('--disable-gpu')
        options.add_argument('--disable-extensions')
        options.add_argument('--disable-logging')
        options.add_argument('--log-level=3')
        options.add_argument('user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36')
        options.page_load_strategy = 'eager'
        
        try:
            # Cache ChromeDriver path to avoid repeated downloads
            if self.chromedriver_path is None:
                self.chromedriver_path = ChromeDriverManager().install()
                logging.info(f"ChromeDriver cached at: {self.chromedriver_path}")
            
            service = Service(self.chromedriver_path)
            driver = webdriver.Chrome(service=service, options=options)
            driver.set_page_load_timeout(30)
            
            # Track active drivers for cleanup
            with self.drivers_lock:
                self.active_drivers.append(driver)
            
            return driver
        except Exception as e:
            logging.error(f"Failed to create driver: {e}")
            return None
    
    def cleanup_driver(self, driver):
        """Safely cleanup a WebDriver instance"""
        if driver:
            try:
                with self.drivers_lock:
                    if driver in self.active_drivers:
                        self.active_drivers.remove(driver)
                driver.quit()
            except:
                pass
    
    def cleanup_all_drivers(self):
        """Force quit all active WebDriver instances"""
        with self.drivers_lock:
            drivers_to_close = self.active_drivers.copy()
            self.active_drivers.clear()
        
        for driver in drivers_to_close:
            try:
                driver.quit()
            except:
                pass
    
    def shutdown_executors(self):
        """Shutdown all thread pool executors"""
        with self.executors_lock:
            executors_to_shutdown = self.active_executors.copy()
            self.active_executors.clear()
        
        for executor in executors_to_shutdown:
            try:
                executor.shutdown(wait=False, cancel_futures=True)
            except:
                pass
    
    def emergency_cleanup(self):
        """Emergency cleanup on exit - saves data and closes resources"""
        if not self.shutdown_event.is_set():
            self.shutdown_event.set()
            self.flush_batch()
            self.shutdown_executors()
            self.cleanup_all_drivers()
    
    def get_brand_id(self, brand_name):
        """Get or create unique brand ID (thread-safe)"""
        with self.id_lock:
            if brand_name not in self.brand_ids:
                self.brand_ids[brand_name] = float(self.brand_id_counter)
                self.brand_id_counter += 1
            return self.brand_ids[brand_name]
    
    def get_model_id(self, model_name):
        """Get or create unique model ID (thread-safe)"""
        with self.id_lock:
            if model_name not in self.model_ids:
                self.model_ids[model_name] = float(self.model_id_counter)
                self.model_id_counter += 1
            return self.model_ids[model_name]
    
    def get_engine_id(self, engine_name):
        """Get or create unique engine ID (thread-safe)"""
        with self.id_lock:
            if engine_name not in self.engine_ids:
                self.engine_ids[engine_name] = float(self.engine_id_counter)
                self.engine_id_counter += 1
            return self.engine_ids[engine_name]
    
    def add_to_batch(self, records):
        """Add records to batch buffer and auto-flush when full"""
        with self.buffer_lock:
            self.batch_buffer.extend(records)
            if len(self.batch_buffer) >= self.batch_size:
                self._flush_batch_unsafe()
    
    def _flush_batch_unsafe(self):
        """Flush batch buffer to CSV (must be called with buffer_lock held)"""
        if not self.batch_buffer:
            return
        
        try:
            with open(self.output_file, 'a', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                for record in self.batch_buffer:
                    writer.writerow([
                        record['Brand'], record['BRAND_ID'], record['Model '], 
                        record['MODEL_ID'], record['Engine'], record['engine_Id'],
                        record['category_ID'], record['Category'], 
                        record['Product Code'], record['manufacturer']
                    ])
            
            count = len(self.batch_buffer)
            with self.stats_lock:
                self.total_records += count
            
            self.batch_buffer.clear()
            logging.info(f"✓ Flushed {count} records (Total: {self.total_records})")
            
        except Exception as e:
            logging.error(f"Error flushing batch: {e}")
    
    def flush_batch(self):
        """Public method to manually flush batch buffer"""
        with self.buffer_lock:
            self._flush_batch_unsafe()
    
    def _check_memory(self):
        """Monitor memory usage and warn if running low"""
        try:
            process = psutil.Process()
            memory_info = process.memory_info()
            memory_mb = memory_info.rss / 1024 / 1024
            
            system_memory = psutil.virtual_memory()
            available_gb = system_memory.available / 1024 / 1024 / 1024
            
            if available_gb < 2.0:
                self.memory_warnings += 1
                logging.warning(f"⚠️  LOW MEMORY: {available_gb:.1f} GB available")
                if self.memory_warnings >= 3:
                    logging.error("❌ CRITICAL: Memory critically low! Consider reducing threads.")
            else:
                logging.info(f"💾 Memory OK: {available_gb:.1f} GB available, Process: {memory_mb:.0f} MB")
        except:
            pass
    
    def close_cookie_banner(self, driver):
        """Close cookie consent banner if present"""
        try:
            wait = WebDriverWait(driver, 5)
            cookie_btn = wait.until(EC.element_to_be_clickable(
                (By.XPATH, "//button[contains(text(), 'Súhlasím') or contains(text(), 'Potrebné')]")
            ))
            cookie_btn.click()
            time.sleep(0.5)
        except:
            pass
    
    def get_brands(self):
        """Extract all car brands from the catalog"""
        logging.info("Fetching car brands...")
        
        driver = self.create_driver()
        if not driver:
            return []
        
        try:
            driver.get(f"{self.base_url}/sk/katalog/tecdoc/osobne")
            time.sleep(2)
            self.close_cookie_banner(driver)
            
            brands = []
            brand_links = driver.find_elements(By.CSS_SELECTOR, 
                "a[href*='/sk/katalog/tecdoc/osobni/'], a[href*='/sk/katalog/tecdoc/osobne/']")
            
            seen_brands = set()
            
            for link in brand_links:
                try:
                    href = link.get_attribute('href')
                    parts = href.split('/')
                    
                    if len(parts) >= 9 and parts[6] in ['osobni', 'osobne']:
                        brand_name = parts[7].upper()
                        
                        if brand_name not in seen_brands:
                            seen_brands.add(brand_name)
                            brands.append({
                                'name': brand_name,
                                'url': href.replace('osobne', 'osobni')
                            })
                except:
                    continue
            
            logging.info(f"✓ Found {len(brands)} brands")
            return brands
            
        except Exception as e:
            logging.error(f"Error fetching brands: {e}")
            return []
        finally:
            self.cleanup_driver(driver)
    
    def get_models(self, driver, brand_url, brand_name):
        """Extract all models for a given brand"""
        if self.shutdown_event.is_set():
            return []
        
        try:
            driver.get(brand_url)
            time.sleep(2)
            
            WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.ID, "modelPageContainer"))
            )
            
            model_links = driver.find_elements(By.CSS_SELECTOR, 
                f"a[href*='/sk/katalog/tecdoc/osobni/{brand_name.lower()}/']")
            
            models = []
            seen_models = set()
            
            for link in model_links:
                try:
                    href = link.get_attribute('href')
                    parts = href.split('/')
                    
                    if len(parts) >= 11 and href not in seen_models:
                        seen_models.add(href)
                        
                        # Extract model name and date range
                        try:
                            spans = link.find_elements(By.TAG_NAME, "span")
                            if len(spans) >= 2:
                                model_name = spans[0].text.strip()
                                date_range = spans[1].text.strip()
                                model_display = f"{model_name} ({date_range})"
                            else:
                                model_display = link.text.strip().split('\n')[0] or parts[8]
                        except:
                            model_display = link.text.strip().split('\n')[0] or parts[8]
                        
                        models.append({'name': model_display, 'url': href})
                except:
                    continue
            
            return models
            
        except Exception as e:
            logging.error(f"Error fetching models for {brand_name}: {e}")
            return []
    
    def get_engines(self, driver, model_url, model_name):
        """Extract all engines for a given model"""
        if self.shutdown_event.is_set():
            return []
        
        try:
            driver.get(model_url)
            time.sleep(2)
            
            engine_links = driver.find_elements(By.CSS_SELECTOR, 
                "a[href*='/sk/katalog/tecdoc/osobni/']")
            
            engines = []
            seen_engines = set()
            model_slug = model_url.split('/')[8] if len(model_url.split('/')) > 8 else ''
            
            for link in engine_links:
                try:
                    href = link.get_attribute('href')
                    parts = href.split('/')
                    
                    if (len(parts) >= 13 and model_slug and model_slug in href 
                        and href != model_url and href not in seen_engines):
                        seen_engines.add(href)
                        
                        # Extract engine specifications
                        try:
                            name_span = link.find_element(By.CSS_SELECTOR, "span.flex-name")
                            power_span = link.find_element(By.CSS_SELECTOR, "span.flex-power")
                            manufactured_span = link.find_element(By.CSS_SELECTOR, "span.flex-manufactured")
                            engine_name = f"{name_span.text.strip()} ({manufactured_span.text.strip()}) {power_span.text.strip().replace(' ','')}"
                        except:
                            text = link.text.strip()
                            engine_name = text.split('\n')[0] if text else parts[9]
                        
                        engines.append({'name': engine_name, 'url': href})
                except:
                    continue
            
            return engines
            
        except Exception as e:
            logging.error(f"Error fetching engines for {model_name}: {e}")
            return []
    
    def extract_products_from_page(self, driver, brand_name, brand_id, model_name, 
                                   model_id, engine_name, engine_id, category_name, category_id):
        """Extract product codes and manufacturers from current page"""
        products = []
        
        if self.shutdown_event.is_set():
            return products
        
        try:
            # Try to load all products
            try:
                load_all_button = driver.find_element(By.CSS_SELECTOR, "a.flex-load-all-items")
                driver.execute_script("arguments[0].scrollIntoView({block: 'center'}); arguments[0].click();", 
                                    load_all_button)
                
                # Wait for products to load
                for i in range(4):
                    if self.shutdown_event.is_set():
                        break
                    time.sleep(2)
                    current_products = driver.find_elements(By.CSS_SELECTOR, ".flex-item.catalog-view")
                    if len(current_products) > 16:
                        break
            except:
                pass
            
            # Extract product information
            product_items = driver.find_elements(By.CSS_SELECTOR, ".flex-item.catalog-view")
            
            for item in product_items:
                try:
                    code_elem = item.find_element(By.CSS_SELECTOR, "span.code")
                    product_code = code_elem.text.strip()
                    
                    manufacturer = None
                    try:
                        manufacturer_elem = item.find_element(By.CSS_SELECTOR, "span.manufacturer")
                        manufacturer = manufacturer_elem.text.strip()
                    except:
                        pass
                    
                    if product_code:
                        products.append({
                            'Brand': brand_name,
                            'BRAND_ID': brand_id,
                            'Model ': model_name,
                            'MODEL_ID': model_id,
                            'Engine': engine_name,
                            'engine_Id': engine_id,
                            'category_ID': float(category_id),
                            'Category': category_name,
                            'Product Code': product_code,
                            'manufacturer': manufacturer
                        })
                except:
                    continue
            
            if products:
                logging.info(f"  → Extracted {len(products)} products for {category_name}")
          
        except Exception as e:
            logging.error(f"Error extracting products: {e}")
        
        return products
    
    def process_engine(self, engine_url, brand_name, model_name, engine_name):
        """Process a single engine and extract all filter categories"""
        if self.shutdown_event.is_set():
            return []
        
        driver = None
        engine_data = []
        
        try:
            driver = self.create_driver()
            if not driver:
                return []
            
            brand_id = self.get_brand_id(brand_name)
            model_id = self.get_model_id(model_name)
            engine_id = self.get_engine_id(engine_name)
            
            # Define filter categories to scrape
            filter_categories = {
                'Oil filter': ('100259', 'olejovy-filter', 1),
                'Air filter': ('100260', 'vzduchovy-filter', 2),
                'Cabin filter': ('100263', 'filter-vnutorneho-priestoru', 3),
                'Fuel filter': ('100261', 'palivovy-filter', 4),
                'Transmission filter': ('100262', 'filter-automatickej-prevodovky', 5),
            }
            
            parts = engine_url.split('/')
            
            if len(parts) >= 13:
                base_url = '/'.join(parts[:7])
                brand_name_url = parts[7]
                model_slug = parts[8]
                engine_slug = parts[9]
                brand_id_part = parts[10]
                model_id_part = parts[11]
                engine_id_part = parts[12]
                
                for category_name, (node_id, filter_slug, category_id) in filter_categories.items():
                    if self.shutdown_event.is_set():
                        break
                    
                    try:
                        filter_url = f"{base_url}/{brand_name_url}/{model_slug}/{engine_slug}/{filter_slug}/{brand_id_part}/{model_id_part}/{engine_id_part}/{node_id}/?path=100005~{node_id}"
                        
                        driver.get(filter_url)
                        time.sleep(1.5)
                        
                        products = self.extract_products_from_page(
                            driver, brand_name, brand_id, model_name, model_id, 
                            engine_name, engine_id, category_name, category_id
                        )
                        engine_data.extend(products)
                        
                    except:
                        continue
            
            return engine_data
                    
        except Exception as e:
            logging.error(f"Error processing engine {engine_name}: {e}")
            return engine_data
        finally:
            self.cleanup_driver(driver)
    
    def process_model(self, model, brand_name, model_idx, total_models):
        """Process a single model with parallel engine processing"""
        if self.shutdown_event.is_set():
            return False
        
        driver = None
        
        try:
            driver = self.create_driver()
            if not driver:
                return False
            
            logging.info(f"[{brand_name}] Model {model_idx}/{total_models}: {model['name']}")
            
            engines = self.get_engines(driver, model['url'], model['name'])
            total_engines = len(engines)
            
            if total_engines == 0:
                logging.warning(f"[{brand_name}] No engines found for {model['name']}")
                return False
            
            logging.info(f"[{brand_name}] {model['name']} - Found {total_engines} engines")
            
            # Process engines in parallel
            engine_executor = ThreadPoolExecutor(max_workers=self.engine_threads)
            
            with self.executors_lock:
                self.active_executors.append(engine_executor)
            
            try:
                engine_futures = {}
                
                for engine_idx, engine in enumerate(engines, 1):
                    if self.shutdown_event.is_set():
                        break
                    
                    future = engine_executor.submit(
                        self.process_engine,
                        engine['url'],
                        brand_name,
                        model['name'],
                        engine['name']
                    )
                    engine_futures[future] = engine['name']
                
                # Collect results
                completed_engines = 0
                all_engine_data = []
                
                for future in as_completed(engine_futures):
                    if self.shutdown_event.is_set():
                        for f in engine_futures:
                            if not f.done():
                                f.cancel()
                        break
                    
                    try:
                        engine_data = future.result(timeout=600)
                        all_engine_data.extend(engine_data)
                        completed_engines += 1
                        
                        if completed_engines % 5 == 0 or completed_engines == total_engines:
                            logging.info(f"[{brand_name}] {model['name']} - Progress: {completed_engines}/{total_engines} engines")
                    except Exception as e:
                        engine_name = engine_futures[future]
                        logging.warning(f"Engine failed: {engine_name}: {e}")
                
                # Add to batch buffer
                if all_engine_data:
                    self.add_to_batch(all_engine_data)
                
                with self.stats_lock:
                    self.models_completed += 1
                
                logging.info(f"[{brand_name}] ✓ Completed {model['name']} ({len(all_engine_data)} records)")
                return True
            
            finally:
                engine_executor.shutdown(wait=False, cancel_futures=True)
                with self.executors_lock:
                    if engine_executor in self.active_executors:
                        self.active_executors.remove(engine_executor)
            
        except Exception as e:
            logging.error(f"Error processing model {model['name']}: {e}")
            return False
        finally:
            self.cleanup_driver(driver)
    
    def process_brand(self, brand, brand_idx, total_brands):
        """Process a single brand with parallel model processing"""
        if self.shutdown_event.is_set():
            return False
        
        driver = None
        
        try:
            driver = self.create_driver()
            if not driver:
                return False
            
            logging.info(f"\n{'='*60}")
            logging.info(f"Processing brand {brand_idx}/{total_brands}: {brand['name']}")
            logging.info(f"{'='*60}")
            
            models = self.get_models(driver, brand['url'], brand['name'])
            total_models = len(models)
            
            if total_models == 0:
                logging.warning(f"No models found for {brand['name']}")
                return False
            
            logging.info(f"✓ Found {total_models} models for {brand['name']}")
            
            # Process models in parallel
            model_executor = ThreadPoolExecutor(max_workers=self.model_threads)
            
            with self.executors_lock:
                self.active_executors.append(model_executor)
            
            try:
                model_futures = {}
                
                for model_idx, model in enumerate(models, 1):
                    if self.shutdown_event.is_set():
                        break
                    
                    future = model_executor.submit(
                        self.process_model,
                        model,
                        brand['name'],
                        model_idx,
                        total_models
                    )
                    model_futures[future] = model['name']
                
                # Collect results
                completed_models = 0
                
                for future in as_completed(model_futures):
                    if self.shutdown_event.is_set():
                        for f in model_futures:
                            if not f.done():
                                f.cancel()
                        break
                    
                    try:
                        result = future.result(timeout=1800)
                        if result:
                            completed_models += 1
                        
                        # Periodic batch flush
                        if completed_models % 5 == 0:
                            self.flush_batch()
                        
                        # Memory monitoring
                        if self.enable_memory_monitoring and completed_models % 3 == 0:
                            self._check_memory()
                        
                        logging.info(f"[{brand['name']}] Progress: {completed_models}/{total_models} models")
                    except Exception as e:
                        model_name = model_futures[future]
                        logging.warning(f"Model failed: {model_name}: {e}")
                
                # Final flush for this brand
                self.flush_batch()
                
                logging.info(f"✓ Completed brand: {brand['name']} ({completed_models}/{total_models} models)")
                return True
            
            finally:
                model_executor.shutdown(wait=False, cancel_futures=True)
                with self.executors_lock:
                    if model_executor in self.active_executors:
                        self.active_executors.remove(model_executor)
            
        except Exception as e:
            logging.error(f"Error processing brand {brand['name']}: {e}")
            return False
        finally:
            self.cleanup_driver(driver)
    
    def scrape_all(self, brand_start=None, brand_end=None):
        """
        Main scraping function with optional brand range filtering
        
        Args:
            brand_start (int): Starting brand index (inclusive)
            brand_end (int): Ending brand index (exclusive)
        """
        logging.info(f"\n{'='*60}")
        logging.info(f"AUTODIELY.SK SCRAPER - STARTING")
        logging.info(f"{'='*60}")
        logging.info(f"Configuration:")
        logging.info(f"  Model threads: {self.model_threads}")
        logging.info(f"  Engine threads: {self.engine_threads}")
        logging.info(f"  Batch size: {self.batch_size}")
        logging.info(f"  Output file: {self.output_file}")
        if brand_start is not None and brand_end is not None:
            logging.info(f"  Brand range: {brand_start} to {brand_end}")
        logging.info(f"{'='*60}\n")
        
        # Get all brands
        all_brands = self.get_brands()
        
        if not all_brands:
            logging.error("No brands found! Exiting.")
            return
        
        # Apply brand range filter
        if brand_start is not None and brand_end is not None:
            if brand_start < 0 or brand_end > len(all_brands) or brand_start >= brand_end:
                logging.error(f"Invalid brand range: {brand_start}-{brand_end} (Available: 0-{len(all_brands)})")
                return
            
            brands = all_brands[brand_start:brand_end]
            logging.info(f"✓ Processing brands {brand_start} to {brand_end} of {len(all_brands)} total")
        else:
            brands = all_brands
            logging.info(f"✓ Processing all {len(all_brands)} brands")
        
        total_brands = len(brands)
        
        # Process brands sequentially
        brands_completed = 0
        for brand_idx, brand in enumerate(brands, 1):
            if self.shutdown_event.is_set():
                logging.warning("⚠️  Shutdown signal received, stopping...")
                break
            
            try:
                success = self.process_brand(brand, brand_idx, total_brands)
                if success:
                    brands_completed += 1
            except Exception as e:
                logging.error(f"Failed to process brand {brand['name']}: {e}")
            
            # Progress update
            logging.info(f"\n{'='*60}")
            logging.info(f"OVERALL PROGRESS: {brands_completed}/{total_brands} brands completed")
            logging.info(f"Total records: {self.total_records}")
            logging.info(f"{'='*60}\n")
        
        # Final flush
        self.flush_batch()
        
        # Summary
        logging.info(f"\n{'='*60}")
        logging.info(f"SCRAPING COMPLETED")
        logging.info(f"{'='*60}")
        logging.info(f"Brands processed: {brands_completed}/{total_brands}")
        logging.info(f"Models completed: {self.models_completed}")
        logging.info(f"Total records: {self.total_records}")
        logging.info(f"Output file: {self.output_file}")
        logging.info(f"{'='*60}\n")


def signal_handler(signum, frame):
    """Handle interrupt signals gracefully"""
    print("\n⚠️  Interrupt received! Shutting down gracefully...")
    print("Please wait while we save your data...")
    sys.exit(0)


def main():
    """Main entry point with command-line argument support"""
    import argparse
    
    parser = argparse.ArgumentParser(
        description='Autodiely.sk Web Scraper - High-performance automotive parts data extraction',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Scrape all brands
  python autodiely_scrapper.py
  
  # Scrape specific brand range (brands 0-5)
  python autodiely_scrapper.py --start 0 --end 5
  
  # Custom configuration
  python autodiely_scrapper.py --model-threads 5 --engine-threads 8 --batch-size 100
  
  # Run with visible browser
  python autodiely_scrapper.py --no-headless
        """
    )
    
    parser.add_argument('--start', type=int, default=None,
                       help='Starting brand index (inclusive)')
    parser.add_argument('--end', type=int, default=None,
                       help='Ending brand index (exclusive)')
    parser.add_argument('--output', type=str, default='autodiely_data.csv',
                       help='Output CSV file path (default: autodiely_data.csv)')
    parser.add_argument('--log', type=str, default='autodiely_scraper.log',
                       help='Log file path (default: autodiely_scraper.log)')
    parser.add_argument('--model-threads', type=int, default=3,
                       help='Number of parallel model threads (default: 3)')
    parser.add_argument('--engine-threads', type=int, default=5,
                       help='Number of parallel engine threads (default: 5)')
    parser.add_argument('--batch-size', type=int, default=50,
                       help='Batch size for CSV writing (default: 50)')
    parser.add_argument('--no-headless', action='store_true',
                       help='Run Chrome in visible mode (default: headless)')
    parser.add_argument('--monitor-memory', action='store_true',
                       help='Enable memory monitoring (default: disabled)')
    
    args = parser.parse_args()
    
    # Validate brand range
    if (args.start is not None and args.end is None) or (args.start is None and args.end is not None):
        parser.error("Both --start and --end must be specified together")
    
    # Register signal handlers
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    # Create scraper instance
    scraper = AutodielyScraperV2(
        headless=not args.no_headless,
        output_file=args.output,
        log_file=args.log,
        model_threads=args.model_threads,
        engine_threads=args.engine_threads,
        batch_size=args.batch_size
    )
    
    scraper.enable_memory_monitoring = args.monitor_memory
    
    # Start scraping
    try:
        scraper.scrape_all(brand_start=args.start, brand_end=args.end)
    except KeyboardInterrupt:
        logging.info("\n⚠️  Keyboard interrupt detected")
    except Exception as e:
        logging.error(f"Fatal error: {e}")
    finally:
        scraper.emergency_cleanup()
        logging.info("✓ Cleanup completed. Data saved.")


if __name__ == "__main__":
    main()