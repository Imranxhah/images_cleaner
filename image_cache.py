"""
image_cache.py
Sliding-window image cache: keeps at most 10 images in memory at a time.

Uses Python daemon threads (not QThread) so they die cleanly when the app
closes — no "QThread: Destroyed while thread is still running" warnings.
Cross-thread notification is done by emitting a pyqtSignal from the worker
thread; PyQt5 automatically delivers it as a queued connection to the main
thread.
"""
import threading
from PyQt5.QtCore import QObject, pyqtSignal
from PIL import Image
from downloader import download_image


class _WorkerSignals(QObject):
    """
    Tiny QObject that lives on the main thread and owns the cross-thread
    signal.  Emitting it from a background thread causes Qt to queue the
    delivery to the main thread automatically.
    """
    image_loaded = pyqtSignal(int, object)   # (index, PIL.Image | None)


class ImageCache(QObject):
    """
    Manages a sliding window of at most WINDOW_SIZE PIL images in RAM.

    Cache states per index:
      - Not present in _cache or _loading  → not yet requested
      - Present in _loading                → currently downloading
      - Present in _cache as PIL.Image     → ready
      - Present in _cache as None          → download failed (error)
    """
    image_ready = pyqtSignal(int)   # emitted on main thread when index is ready

    WINDOW_SIZE = 10

    def __init__(self, urls: list, parent=None):
        super().__init__(parent)
        self.urls:     list = list(urls)
        self._cache:   dict = {}   # index → PIL.Image | None
        self._loading: set  = set()
        self._lock            = threading.Lock()

        # Signal bridge — must be created on the main thread
        self._signals = _WorkerSignals()
        self._signals.image_loaded.connect(self._on_image_loaded)

    # ------------------------------------------------------------------ public

    def preload_window(self, start_index: int):
        """Start loading images in [start_index, start_index + WINDOW_SIZE)."""
        end = min(start_index + self.WINDOW_SIZE, len(self.urls))
        for i in range(start_index, end):
            self._ensure_loaded(i)

    def get(self, index: int):
        """
        Returns:
          PIL.Image    – ready
          None         – load failed (error state)
          'loading'    – still downloading
          'not_loaded' – not yet requested
        """
        with self._lock:
            if index in self._cache:
                return self._cache[index]
            if index in self._loading:
                return 'loading'
            return 'not_loaded'

    def is_ready(self, index: int) -> bool:
        with self._lock:
            return index in self._cache

    def evict(self, index: int):
        """Drop an image from memory."""
        with self._lock:
            self._cache.pop(index, None)

    def on_navigate(self, new_index: int):
        """
        Called when the user moves to new_index.
        Evicts everything before new_index and pre-loads the next window.
        """
        with self._lock:
            to_evict = [i for i in list(self._cache.keys()) if i < new_index]
            for i in to_evict:
                del self._cache[i]

        self.preload_window(new_index)

    def cleanup(self):
        """
        No-op: background threads are daemon threads, so they are killed
        automatically when the main process exits.
        """
        pass

    # ----------------------------------------------------------------- private

    def _ensure_loaded(self, index: int):
        if index < 0 or index >= len(self.urls):
            return
        with self._lock:
            if index in self._cache or index in self._loading:
                return
            self._loading.add(index)

        # Daemon thread — dies automatically when the app closes
        t = threading.Thread(
            target=self._load_worker,
            args=(index, self.urls[index]),
            daemon=True,
            name=f'img-loader-{index}',
        )
        t.start()

    def _load_worker(self, index: int, url: str):
        """Runs on a background daemon thread."""
        try:
            img = download_image(url)
            self._signals.image_loaded.emit(index, img)
        except Exception as exc:
            print(f"[Cache] Failed to load index {index}: {exc}")
            self._signals.image_loaded.emit(index, None)

    def _on_image_loaded(self, index: int, pil_image):
        """Slot — always called on the main thread via queued connection."""
        with self._lock:
            self._loading.discard(index)
            self._cache[index] = pil_image   # PIL.Image or None
        self.image_ready.emit(index)
