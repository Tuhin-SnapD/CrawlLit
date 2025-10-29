#!/usr/bin/env python3
"""
Simple version of the parallel web crawler without ML dependencies
Uses basic text matching for priority scoring
"""

import requests
from bs4 import BeautifulSoup
from queue import Queue, Empty, PriorityQueue
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin, urlparse
import threading
import time
import json
import logging
import os
from datetime import datetime
from typing import List, Dict, Set, Tuple, Optional
from dataclasses import dataclass
from pathlib import Path
import argparse
import sys

@dataclass
class CrawlResult:
    url: str
    title: str
    content: str
    links_found: int
    priority_score: float
    timestamp: datetime
    status_code: int

class SimpleWebScraper:
 
    def __init__(self, base_url: str, query: str, max_pages: int, workers: int, 
                 output_dir: str = "crawl_results", min_priority: float = 0.1,
                 store_links_count: bool = False):
        self.query = query.lower()
        self.query_words = set(self.query.split())
        self.base_url = base_url
        self.root_url = f"{urlparse(self.base_url).scheme}://{urlparse(self.base_url).netloc}"
        self.max_workers = workers
        self.max_pages = max_pages
        self.min_priority = min_priority
        self.store_links_count = store_links_count
        
        # Threading and queues
        self.pool = ThreadPoolExecutor(max_workers=workers)
        self.scraped_pages: Set[str] = set()
        self.to_crawl = PriorityQueue()
        self.results: List[CrawlResult] = []
        self.lock = threading.Lock()
        
        # Output directory (must be set before logging setup)
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)
        
        # Logging setup
        self._setup_logging()
        
        # Add initial URL to queue
        self.to_crawl.put((1.0, self.base_url))
        
        self.logger.info(f"Initialized simple scraper for {base_url} with query: '{query}'")
        self.logger.info(f"Max pages: {max_pages}, Workers: {workers}")
 
    def _setup_logging(self):
        """Setup logging configuration"""
        log_file = self.output_dir / f"crawler_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
        
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler(log_file),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(__name__)
    
    def _calculate_priority(self, text: str) -> float:
        """Calculate priority score using simple text matching"""
        text_lower = text.lower()
        word_count = len(text.split())
        
        if word_count == 0:
            return 0.0
        
        # Count query word matches
        matches = 0
        for word in self.query_words:
            matches += text_lower.count(word)
        
        # Calculate score based on match density
        score = matches / word_count if word_count > 0 else 0.0
        
        # Bonus for exact phrase match
        if self.query in text_lower:
            score += 0.5
        
        # Bonus for title matches
        if text.startswith('title:') or 'title' in text_lower[:100]:
            score += 0.3
        
        return min(1.0, score)  # Cap at 1.0
    
    def _extract_page_info(self, html: str, url: str) -> Tuple[str, str, int]:
        """Extract title, clean text content, and count links from HTML"""
        soup = BeautifulSoup(html, 'html.parser')
        
        # Extract title
        title = soup.find('title')
        title = title.get_text().strip() if title else "No title"
        
        # Remove script and style elements
        for script in soup(["script", "style"]):
            script.decompose()
        
        # Get clean text content
        text = soup.get_text()
        # Clean up whitespace
        lines = (line.strip() for line in text.splitlines())
        chunks = (phrase.strip() for line in lines for phrase in line.split("  "))
        text = ' '.join(chunk for chunk in chunks if chunk)
        
        # Count links found
        links_count = len(soup.find_all('a', href=True))
        
        return title, text, links_count
    
    def parse_links(self, html: str, current_url: str, priority_score: float):
        """Parse links from HTML and add to crawl queue with priority scores"""
        soup = BeautifulSoup(html, 'html.parser')
        links = soup.find_all('a', href=True)
        
        new_links = 0
        for link in links:
            url = link['href']
            if url.startswith('/') or url.startswith(self.root_url):
                url = urljoin(self.root_url, url)
                
                # Check if URL was already processed or queued
                with self.lock:
                    if url not in self.scraped_pages and url != current_url:
                        # Calculate priority based on link text and surrounding context
                        link_text = link.get_text().strip().lower()
                        context_text = ""
                        
                        # Get surrounding text for better context
                        parent = link.parent
                        if parent:
                            context_text = parent.get_text().strip().lower()
                        
                        # Combine link text and context for priority calculation
                        combined_text = f"{link_text} {context_text}"
                        link_priority = self._calculate_priority(combined_text)
                        
                        # Only add high-priority links to reduce noise
                        if link_priority >= self.min_priority:
                            self.to_crawl.put((link_priority, url))
                            new_links += 1
        
        self.logger.info(f"Found {new_links} new links from {current_url}")
        return new_links
 
    def scrape_page(self, url: str) -> Optional[CrawlResult]:
        """Scrape a single page and return result"""
        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
            }
            
            response = requests.get(url, timeout=(5, 30), headers=headers, allow_redirects=True)
            response.raise_for_status()
            
            # Extract page information
            title, content, links_count = self._extract_page_info(response.text, url)
            
            # Calculate priority score for this page
            priority_score = self._calculate_priority(content)
            
            result = CrawlResult(
                url=url,
                title=title,
                content=content,
                links_found=links_count,
                priority_score=priority_score,
                timestamp=datetime.now(),
                status_code=response.status_code
            )
            
            self.logger.info(f"Successfully scraped: {url} (Priority: {priority_score:.3f})")
            return result
            
        except requests.RequestException as e:
            self.logger.warning(f"Request failed for {url}: {e}")
            return None
        except Exception as e:
            self.logger.error(f"Unexpected error scraping {url}: {e}")
            return None
 
    def post_scrape_callback(self, future):
        """Callback function for completed scrape tasks"""
        try:
            result = future.result()
            if result:
                with self.lock:
                    self.results.append(result)
                
                # Parse links from this page
                if result.status_code == 200 and result.priority_score >= self.min_priority:
                    # Re-scrape the page to get HTML for link parsing
                    try:
                        headers = {
                            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
                        }
                        response = requests.get(result.url, timeout=10, headers=headers)
                        if response.status_code == 200:
                            self.parse_links(response.text, result.url, result.priority_score)
                    except Exception as e:
                        self.logger.warning(f"Failed to parse links from {result.url}: {e}")
                
                # Print progress
                with self.lock:
                    progress = len(self.scraped_pages) / self.max_pages * 100
                    print(f"\rProgress: {len(self.scraped_pages)}/{self.max_pages} ({progress:.1f}%) - Last: {result.url[:50]}...", end="", flush=True)
                    
        except Exception as e:
            self.logger.error(f"Error in post_scrape_callback: {e}")
 
    def run_scraper(self):
        """Main scraper loop with improved error handling and progress tracking"""
        print(f"Starting simple crawler with {self.max_workers} workers...")
        print(f"Target: {self.max_pages} pages")
        print(f"Query: '{self.query}'")
        print("-" * 60)
        
        start_time = time.time()
        
        while len(self.scraped_pages) < self.max_pages:
            try:
                # Get next URL from priority queue
                priority, target_url = self.to_crawl.get(timeout=30)
                
                # Check if URL was already processed
                with self.lock:
                    if target_url not in self.scraped_pages:
                        self.scraped_pages.add(target_url)
                        
                        # Submit scraping task
                        future = self.pool.submit(self.scrape_page, target_url)
                        future.add_done_callback(self.post_scrape_callback)
                    else:
                        continue
                        
            except Empty:
                self.logger.info("No more URLs to crawl")
                break
            except Exception as e:
                self.logger.error(f"Error in main scraper loop: {e}")
                continue
        
        # Wait for all tasks to complete
        print(f"\nWaiting for remaining tasks to complete...")
        self.pool.shutdown(wait=True)
        
        end_time = time.time()
        duration = end_time - start_time
        
        print(f"\n{'='*60}")
        print(f"CRAWLING COMPLETED!")
        print(f"Pages crawled: {len(self.results)}")
        print(f"Time taken: {duration:.2f} seconds")
        print(f"Average time per page: {duration/len(self.results):.2f} seconds" if self.results else "No pages crawled")
        
        # Save results
        self.save_results()
        
        return self.results
    
    def save_results(self):
        """Save crawling results to files"""
        if not self.results:
            self.logger.warning("No results to save")
            return
        
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        
        # Save as JSON
        json_file = self.output_dir / f"simple_crawl_results_{timestamp}.json"
        results_data = []
        
        for result in self.results:
            result_item = {
                'url': result.url,
                'title': result.title,
                'content': result.content[:1000] + "..." if len(result.content) > 1000 else result.content,
                'priority_score': result.priority_score,
                'timestamp': result.timestamp.isoformat(),
                'status_code': result.status_code
            }
            # Only store links_found if enabled
            if self.store_links_count:
                result_item['links_found'] = result.links_found
            results_data.append(result_item)
        
        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump(results_data, f, indent=2, ensure_ascii=False)
        
        # Save summary report
        summary_file = self.output_dir / f"simple_crawl_summary_{timestamp}.txt"
        with open(summary_file, 'w', encoding='utf-8') as f:
            f.write(f"Simple Web Crawler Results Summary\n")
            f.write(f"{'='*50}\n\n")
            f.write(f"Query: {self.query}\n")
            f.write(f"Base URL: {self.base_url}\n")
            f.write(f"Pages crawled: {len(self.results)}\n")
            f.write(f"Workers used: {self.max_workers}\n\n")
            
            f.write("Top Results by Priority Score:\n")
            f.write("-" * 30 + "\n")
            
            # Sort by priority score
            sorted_results = sorted(self.results, key=lambda x: x.priority_score, reverse=True)
            
            for i, result in enumerate(sorted_results[:20], 1):
                f.write(f"{i}. {result.title}\n")
                f.write(f"   URL: {result.url}\n")
                f.write(f"   Priority Score: {result.priority_score:.3f}\n")
                if self.store_links_count:
                    f.write(f"   Links Found: {result.links_found}\n")
                f.write("\n")
        
        print(f"Results saved to:")
        print(f"  - JSON: {json_file}")
        print(f"  - Summary: {summary_file}")
        print(f"  - Log: {self.output_dir / '*.log'}")
        
        self.logger.info(f"Results saved to {json_file} and {summary_file}")

def main():
    """Main function with improved CLI interface"""
    # Fix Windows console encoding for emoji/unicode characters
    if sys.platform == 'win32':
        try:
            sys.stdout.reconfigure(encoding='utf-8')
        except (AttributeError, ValueError):
            # Fallback for older Python versions
            import codecs
            sys.stdout = codecs.getwriter('utf-8')(sys.stdout.buffer, 'strict')
            sys.stderr = codecs.getwriter('utf-8')(sys.stderr.buffer, 'strict')
    
    parser = argparse.ArgumentParser(
        description='Simple Parallel Web Crawler with Text-based Priority Scoring',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python scraper.py -w 8 -p 50 -q "machine learning"
  python scraper.py -w 4 -p 100 -u "https://example.com" -q "python programming"
        """
    )
    
    parser.add_argument('-w', '--workers', 
                       type=int, 
                       default=8,
                       help='Number of worker threads (default: 8)')
    
    parser.add_argument('-p', '--pages', 
                       type=int, 
                       default=50,
                       help='Maximum number of pages to crawl (default: 50)')
    
    parser.add_argument('-q', '--query', 
                       type=str,
                       help='Search query for priority scoring (required)')
    
    parser.add_argument('-u', '--url', 
                       type=str, 
                       default="https://httpbin.org",
                       help='Base URL to start crawling from (default: https://httpbin.org)')
    
    parser.add_argument('--min-priority', 
                       type=float, 
                       default=0.1,
                       help='Minimum priority score for pages to be crawled (default: 0.1)')
    
    parser.add_argument('--output-dir', 
                       type=str, 
                       default="crawl_results",
                       help='Directory to save results (default: crawl_results)')
    
    parser.add_argument('--store-links-count', 
                       action='store_true',
                       help='Store links_found count in results (default: False)')
    
    args = parser.parse_args()
    
    # Validate arguments
    if not args.query:
        print("Error: Query is required. Use -q or --query to specify your search query.")
        parser.print_help()
        return
    
    if args.workers < 1 or args.workers > 50:
        print("Error: Number of workers must be between 1 and 50")
        return
    
    if args.pages < 1 or args.pages > 10000:
        print("Error: Number of pages must be between 1 and 10000")
        return
    
    # Display configuration
    print("="*60)
    print("SIMPLE PARALLEL WEB CRAWLER")
    print("="*60)
    print(f"Configuration:")
    print(f"  Base URL: {args.url}")
    print(f"  Query: '{args.query}'")
    print(f"  Max Pages: {args.pages}")
    print(f"  Workers: {args.workers}")
    print(f"  Min Priority: {args.min_priority}")
    print(f"  Output Directory: {args.output_dir}")
    print("="*60)
    
    # Initialize and run scraper
    try:
        scraper = SimpleWebScraper(
            base_url=args.url,
            query=args.query,
            max_pages=args.pages,
            workers=args.workers,
            output_dir=args.output_dir,
            min_priority=args.min_priority,
            store_links_count=args.store_links_count
        )
        
        results = scraper.run_scraper()
        
        if results:
            print(f"\n[SUCCESS] Successfully crawled {len(results)} pages!")
            print(f"[INFO] Results saved to {args.output_dir}/")
            
            # Show top 5 results
            sorted_results = sorted(results, key=lambda x: x.priority_score, reverse=True)
            print(f"\n[TOP 5 RESULTS]")
            for i, result in enumerate(sorted_results[:5], 1):
                print(f"{i}. {result.title[:60]}...")
                print(f"   URL: {result.url}")
                print(f"   Score: {result.priority_score:.3f}")
                print()
        else:
            print("[ERROR] No pages were successfully crawled.")
            
    except KeyboardInterrupt:
        print("\n\n[WARNING] Crawling interrupted by user.")
    except Exception as e:
        print(f"\n[ERROR] Error: {e}")
        logging.error(f"Fatal error: {e}")

if __name__ == '__main__':
    main()