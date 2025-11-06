import os
import json

from flask import (
    Flask,
    render_template,
    request,
    session,
    redirect,
    url_for,
    jsonify,
)
from dotenv import load_dotenv
import google.generativeai as genai

# Load environment variables from .env
load_dotenv()

# Configure Gemini API
genai.configure(api_key=os.getenv("GOOGLE_API_KEY"))
model = genai.GenerativeModel("gemini-2.0-flash")

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "secret-key")

KNOWLEDGE_FILE = "knowledge.json"


def load_knowledge():
    """Load base knowledge + link knowledge from JSON file."""
    if os.path.exists(KNOWLEDGE_FILE):
        with open(KNOWLEDGE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"base_knowledge": "", "link_knowledge": []}


def save_knowledge(data):
    """Save knowledge config to JSON file."""
    with open(KNOWLEDGE_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def build_prompt(user_message: str, history: list, knowledge: dict) -> str:
    """
    Gabungkan:
    - base_knowledge
    - link_knowledge
    - history percakapan
    - pesan user terbaru
    menjadi satu prompt untuk Gemini.
    """
    parts: list[str] = []

    # Base knowledge (profil bot, gaya bahasa, dll.)
    if knowledge.get("base_knowledge"):
        parts.append(knowledge["base_knowledge"])

    # Link knowledge (URL referensi)
    if knowledge.get("link_knowledge"):
        parts.append("Referensi: " + ", ".join(knowledge["link_knowledge"]))

    # History percakapan sebelumnya
    for h in history:
        user_text = h.get("user", "")
        bot_text = h.get("bot", "")
        if user_text:
            parts.append(f"User: {user_text}")
        if bot_text:
            parts.append(f"Bot: {bot_text}")

    # Pesan terbaru
    parts.append(f"User: {user_message}")
    parts.append("Bot:")

    return "\n".join(parts)


@app.route("/", methods=["GET"])
def home():
    return redirect(url_for("chat"))


@app.route("/chat", methods=["GET", "POST"])
def chat():
    """
    Render halaman chat.
    - GET: normal.
    - POST: fallback kalau JS mati (kita tetap hanya render template).
    """
    if "history" not in session:
        session["history"] = []

    return render_template(
        "chat.html",
        history=session.get("history", []),
        error=None,
    )


@app.route("/api/chat", methods=["POST"])
def api_chat():
    """
    Endpoint AJAX untuk menerima pesan & mengembalikan balasan dalam bentuk JSON.
    Dipanggil oleh fetch() di chat.html.
    """
    data = request.get_json(silent=True) or {}
    user_message = (data.get("message") or "").strip()

    if not user_message:
        return jsonify({"error": "Pesan tidak boleh kosong."}), 400

    if "history" not in session:
        session["history"] = []

    knowledge = load_knowledge()
    prompt = build_prompt(user_message, session["history"], knowledge)

    try:
        response = model.generate_content(prompt)
        bot_message = (response.text or "").strip()
    except Exception as e:
        # Jangan pecah server, kirim pesan error ke frontend
        return jsonify({"error": f"Terjadi kesalahan: {str(e)}"}), 500

    # Simpan history ke session (tanpa timestamp, karena timestamp di-handle di frontend)
    session["history"].append({"user": user_message, "bot": bot_message})
    session.modified = True

    return jsonify(
        {
            "user": user_message,
            "bot": bot_message,
        }
    )


@app.route("/settings", methods=["GET", "POST"])
def settings():
    knowledge = load_knowledge()

    if request.method == "POST":
        base_knowledge = request.form.get("base_knowledge", "")
        link_knowledge = request.form.get("link_knowledge", "")

        links = [l.strip() for l in link_knowledge.splitlines() if l.strip()]

        knowledge = {
            "base_knowledge": base_knowledge,
            "link_knowledge": links,
        }
        save_knowledge(knowledge)
        return redirect(url_for("settings"))

    return render_template("settings.html", knowledge=knowledge)


@app.route("/reset", methods=["POST"])
def reset():
    """Reset history chat."""
    session.pop("history", None)
    return redirect(url_for("chat"))


if __name__ == "__main__":
    app.run(debug=True, port=5100)