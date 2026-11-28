
from flask import Flask, request, jsonify
from flask_cors import CORS
import requets
import os
import uuid
from datetime import datetime

app = Flask(__name__)
CORS(app)

UPLOAD_FOLDER = "uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

@app.get("/")
def home():
    return jsonify({
        "app": "AutoTube AI",
        "version": "1.0",
        "status": "running",
        "message": "Welcome to AutoTube AI"
    })

@app.get("/health")
def health():
    return jsonify({
        "status": "online",
        "time": datetime.utcnow().isoformat()
    })

@app.post("/generate")
def generate():
    data = request.get_json(silent=True) or {}

    topic = data.get("topic", "").strip()

    if not topic:
        return jsonify({
            "error": "ভিডিওর বিষয় লিখুন"
        }), 400

    job_id = str(uuid.uuid4())

    return jsonify({
        "status": "accepted",
        "job_id": job_id,
        "topic": topic,
        "style": "documentary",
        "language": "bn",
        "duration": 60,
        "message": "Video generation request received"
    }), 202

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
