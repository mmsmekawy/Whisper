# colonoscopy-poly-detection/Dockerfile
FROM python:3.11-slim

# Install system dependencies (including ffmpeg for audio/video handling and OpenCV libs)
RUN apt-get update && apt-get install -y \
    ffmpeg \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# Set working directory
WORKDIR /app

# Copy requirements and install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy project files
COPY . .

# Expose port if your app.py starts a server
EXPOSE 5000

# Run the python script
CMD ["python", "app.py"]