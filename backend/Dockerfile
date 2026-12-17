FROM python:3.12-slim

# ExifTool as a fixed package: Debian trixie ships 13.25, and 13.20 to 13.67
# run Perl code from an image's metadata when tags are copied, which is how
# IA-07 creates a sidecar (CVE-2026-151084). Package of Debian sid, from the
# permanent archive; test_startup_imports.py refuses an affected version.
ADD --checksum=sha256:ab3c6fe90e5f80d12e4efca935e0bca11f7e2b8af0264b5cb6381caaec65bfc1 \
    https://snapshot.debian.org/file/bf09f7e5b0ba7b9142f2e3e36773e603d311e61c \
    /tmp/libimage-exiftool-perl_13.68+dfsg-1_all.deb

# Debian security updates first; ImageMagick is gone since 3.0.1 (GIF and the
# HEIC fallback go through Pillow, see pipeline/step_ia04_convert.py).
RUN apt-get update && apt-get upgrade -y --no-install-recommends \
    && apt-get install -y --no-install-recommends \
    /tmp/libimage-exiftool-perl_13.68+dfsg-1_all.deb \
    libheif-examples \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/* /tmp/*.deb

WORKDIR /app

COPY requirements.txt constraints.txt ./
RUN pip install --no-cache-dir -r requirements.txt -c constraints.txt

COPY . .

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
