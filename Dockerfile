# Use the official Playwright image (Ubuntu-based)
FROM mcr.microsoft.com/playwright:v1.41.0-jammy

# 1. Install System Deps, Rclone, and Python
RUN apt-get update && apt-get install -y \
    python3 \
    python3-pip \
    rclone \
    curl \
    && rm -rf /var/lib/apt/lists/*

# 2. Set environment variables
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

# 3. Set up working directory
WORKDIR /app
RUN mkdir /app/data 

# 4. Install Python requirements
# We install pandas for the heatmap tool and playwright for the scraper
RUN pip3 install --no-cache-dir playwright pandas

# 5. Install Playwright browser binaries (Chromium only to save space)
RUN playwright install chromium

# 6. Copy project files
COPY . .

RUN chmod +x /app/init.sh

# 7. Create data directory
RUN mkdir -p /app/data

# 8. Keep container alive
CMD ["tail", "-f", "/dev/null"]