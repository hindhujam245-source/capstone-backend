import os
import shutil
import json
import time
from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional
from supabase import create_client, Client
from google import genai

# Paste your 3 API keys inside the quotes below:
SUPABASE_URL = ("SUPABASE_URL","")
SUPABASE_KEY = ("SUPABASE_KEY","")
GEMINI_API_KEY = ("GEMINI_API_KEY","")

supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)
ai_client = genai.Client(api_key=GEMINI_API_KEY)

app = FastAPI(title="College Notice Tracker API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class NoticeCreate(BaseModel):
    title: str
    deadline: str
    department: str
    year: int
    action: str
    priority: str
    notice_url: Optional[str] = ""

@app.get("/health")
def health_check():
    return {"status": "Backend is running!"}

@app.post("/upload-pdf")
async def upload_pdf_notice(file: UploadFile = File(...)):
    temp_path = f"temp_{file.filename}"
    with open(temp_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    try:
        uploaded_pdf = ai_client.files.upload(file=temp_path)
        prompt = """
        Read this college notice PDF and extract the task details.
        - Format deadline as ISO 8601: YYYY-MM-DDTHH:MM:SS (if time isn't mentioned, use 17:00:00).
        - For 'year', output student academic year (1, 2, 3, or 4). Use 0 if for all years.
        - Set priority to 'Critical' if urgent/fee/exam, 'Important' if within a few days, else 'Upcoming'.
        """

        models_to_try = ["gemini-3.5-flash-lite", "gemini-2.5-flash", "gemini-3-flash-preview"]
        response = None
        for model_name in models_to_try:
            try:
                response = ai_client.models.generate_content(
                    model=model_name,
                    contents=[uploaded_pdf, prompt],
                    config={
                        "response_mime_type": "application/json",
                        "response_schema": NoticeCreate,
                    },
                )
                break
            except Exception:
                time.sleep(1)

        if not response:
            raise HTTPException(status_code=503, detail="AI models busy, try again in a few seconds")

        extracted_data = json.loads(response.text)
        extracted_data["is_completed"] = False
        saved = supabase.table("notices").insert(extracted_data).execute()
        return {"message": "PDF processed & saved!", "data": saved.data}
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)

@app.post("/notices")
def create_notice(notice: NoticeCreate):
    data = notice.model_dump()
    data["is_completed"] = False
    response = supabase.table("notices").insert(data).execute()
    return {"message": "Notice saved!", "data": response.data}

@app.get("/student/tasks")
def get_tasks(department: Optional[str] = None, year: Optional[int] = None):
    query = supabase.table("notices").select("*")
    if department:
        query = query.eq("department", department)
    if year:
        query = query.eq("year", year)
    response = query.execute()
    return response.data

@app.patch("/tasks/{task_id}")
def mark_complete(task_id: int):
    response = (
        supabase.table("notices")
        .update({"is_completed": True})
        .eq("id", task_id)
        .execute()
    )
    if not response.data:
        raise HTTPException(status_code=404, detail="Task not found")
    return {"message": "Task marked as completed!", "data": response.data}
