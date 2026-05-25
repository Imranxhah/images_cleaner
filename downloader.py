"""
downloader.py
Handles downloading images from URLs and saving cropped regions to disk.
"""
import os
import requests
from io import BytesIO
from PIL import Image

HEADERS = {
    'User-Agent': (
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
        'AppleWebKit/537.36 (KHTML, like Gecko) '
        'Chrome/120.0.0.0 Safari/537.36'
    ),
    'Referer': 'https://www.pinterest.com/',
}


def download_image(url: str) -> Image.Image:
    """
    Download an image from URL.
    For Pinterest /236x/ thumbnails, attempts the full-resolution /originals/ URL first.
    Falls back to the original thumbnail URL on failure.
    Returns a PIL Image in RGB mode.
    """
    urls_to_try = [url]

    # Try full-resolution Pinterest image first
    if '/236x/' in url:
        full_url = url.replace('/236x/', '/originals/')
        urls_to_try = [full_url, url]

    last_exc = None
    for attempt_url in urls_to_try:
        try:
            resp = requests.get(attempt_url, timeout=20, headers=HEADERS)
            if resp.status_code == 200:
                img = Image.open(BytesIO(resp.content))
                img.load()  # force decode now (detect corrupt images early)
                return img.convert('RGB')
        except Exception as exc:
            last_exc = exc
            continue

    raise RuntimeError(f"Failed to download {url}: {last_exc}")


def get_filename_from_url(url: str) -> str:
    """Extract a clean filename from a URL."""
    parts = url.rstrip('/').split('/')
    filename = parts[-1] if parts else 'image.jpg'
    # Ensure it has a valid image extension
    if not any(filename.lower().endswith(ext) for ext in ('.jpg', '.jpeg', '.png', '.webp')):
        filename += '.jpg'
    return filename


def save_cropped(
    pil_image: Image.Image,
    crop_box: tuple,
    save_folder: str,
    url: str,
) -> str:
    """
    Crop pil_image using crop_box = (left, top, right, bottom) in original image pixels,
    and save the result to save_folder.  Returns the saved file path, or '' on error.
    """
    try:
        left, top, right, bottom = crop_box
        # Clamp to valid image bounds
        left   = max(0, min(left,   pil_image.width))
        top    = max(0, min(top,    pil_image.height))
        right  = max(left + 1, min(right,  pil_image.width))
        bottom = max(top  + 1, min(bottom, pil_image.height))

        cropped = pil_image.crop((left, top, right, bottom))

        filename  = get_filename_from_url(url)
        save_path = os.path.join(save_folder, filename)

        # Avoid overwriting existing files
        if os.path.exists(save_path):
            base, ext = os.path.splitext(save_path)
            counter = 1
            while os.path.exists(save_path):
                save_path = f"{base}_{counter}{ext}"
                counter += 1

        cropped.save(save_path, 'JPEG', quality=95)
        print(f"[Downloader] Saved → {save_path}")
        return save_path

    except Exception as e:
        print(f"[Downloader] Error saving image: {e}")
        return ''
