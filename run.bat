call .venv\Scripts\activate
cd promptvault
python -m uvicorn main:app --host 127.0.0.1 --port 8080 --reload