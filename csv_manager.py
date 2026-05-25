"""
csv_manager.py
Thread-safe manager for reading and deleting URLs from a CSV file.
"""
import csv
import threading
import os


class CSVManager:
    def __init__(self, csv_path: str):
        self.csv_path = csv_path
        self._lock = threading.Lock()
        self.urls: list[str] = []
        self._load_urls()

    def _load_urls(self):
        """Parse all HTTP URLs from the CSV, skipping headers."""
        urls = []
        try:
            with open(self.csv_path, 'r', newline='', encoding='utf-8') as f:
                reader = csv.reader(f)
                for row in reader:
                    for cell in row:
                        cell = cell.strip()
                        if cell.startswith('http'):
                            urls.append(cell)
                            break
        except Exception as e:
            print(f"[CSVManager] Error loading CSV: {e}")
        self.urls = urls
        print(f"[CSVManager] Loaded {len(self.urls)} URLs")

    def get_urls(self) -> list[str]:
        """Return a snapshot of current URL list."""
        with self._lock:
            return list(self.urls)

    def delete_url(self, url: str):
        """Remove a URL and immediately rewrite the CSV (non-blocking caller side)."""
        with self._lock:
            try:
                self.urls.remove(url)
            except ValueError:
                pass
            self._rewrite_csv_locked()

    def _rewrite_csv_locked(self):
        """Must be called with self._lock held."""
        try:
            with open(self.csv_path, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow(['Image URL'])
                for url in self.urls:
                    writer.writerow([url])
        except Exception as e:
            print(f"[CSVManager] Error rewriting CSV: {e}")

    def remaining_count(self) -> int:
        with self._lock:
            return len(self.urls)
