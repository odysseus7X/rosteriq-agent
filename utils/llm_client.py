import google.generativeai as genai
import os

genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
model = genai.GenerativeModel("gemini-2.0-flash")


def ask_llm(prompt: str):
    response = model.generate_content(prompt)
    return response.text
