import time
import requests
from google import genai
from pydantic import BaseModel

# 1. Paste your Gemini API key inside the quotes below:
client = genai.Client(api_key="your_api key")

class ExtractedNotice(BaseModel):
    title: str
    deadline: str
    department: str
    year: int
    action: str
    priority: str
    notice_url: str = ""

uploaded_pdf = client.files.upload(file="notice.pdf")

prompt = """
Read this college notice PDF and extract the task details.
- Format deadline as ISO 8601: YYYY-MM-DDTHH:MM:SS (if time isn't mentioned, use 17:00:00).
- Set priority to 'Critical' if urgent/fee/exam, 'Important' if within a few days, else 'Upcoming'.
"""

# 2. Automatically tries multiple active models if one has a 503 traffic spike
models_to_try = ["gemini-3.5-flash-lite", "gemini-2.5-flash", "gemini-3-flash-preview"]
response = None

for model_name in models_to_try:
    try:
        print(f"Trying {model_name}...")
        response = client.models.generate_content(
            model=model_name,
            contents=[uploaded_pdf, prompt],
            config={
                "response_mime_type": "application/json",
                "response_schema": ExtractedNotice,
            },
        )
        break
    except Exception as e:
        print(f"{model_name} busy, trying next... ({e})")
        time.sleep(2)

if not response:
    raise RuntimeError("All models are temporarily busy—wait 10 seconds and run again!")

print("AI Extracted JSON:", response.text)

# 3. Send extracted data to your Backend
backend_url = "http://" + "127.0.0.1:8000/notices"
res = requests.post(
    backend_url,
    data=response.text,
    headers={"Content-Type": "application/json"}
)
print("Backend Response:", res.status_code, res.text)