from flask import Flask, request, jsonify
from langchain_ollama import ChatOllama
from langchain_core.prompts import ChatPromptTemplate
import psutil
import GPUtil
import subprocess
import time

app = Flask(__name__)

# --- Mémoire et modèles ---
MODEL_REQUIREMENTS = {
    "gemma:2b-instruct-q4_K_M": {"cpu": 8, "gpu": 6},
    "gemma:2b": {"cpu": 6, "gpu": 4},
    "mistral:latest": {"cpu": 8, "gpu": 4},
    "llama3:latest": {"cpu": 4, "gpu": 2}
}

def get_available_memory_gb():
    """Retourne la RAM CPU disponible en Go"""
    return psutil.virtual_memory().available / (1024 ** 3)

def get_available_vram_gb():
    """Retourne la VRAM GPU disponible en Go (0 si pas de GPU)"""
    gpus = GPUtil.getGPUs()
    if not gpus:
        return 0
    return max(gpu.memoryFree for gpu in gpus) / 1024  # MB → GB

def get_installed_models():
    """Retourne la liste des modèles Ollama installés."""
    try:
        result = subprocess.run(["ollama", "list"], capture_output=True, text=True, check=True)
        lines = result.stdout.splitlines()[1:]  # ignorer l’en-tête
        models = []
        for line in lines:
            parts = line.split()
            if parts:
                models.append(parts[0])
        return models
    except Exception:
        return []

def choose_model():
    """Choisit le meilleur modèle installé selon RAM CPU et GPU."""
    installed_models = get_installed_models()
    avail_cpu = get_available_memory_gb()
    avail_gpu = get_available_vram_gb()

    # Filtrer les modèles réellement installés
    candidates = {name: req for name, req in MODEL_REQUIREMENTS.items() if name in installed_models}

    if not candidates:
        return None  # aucun modèle installé trouvé

    # Si pas de GPU, ne proposer que des modèles CPU-friendly
    if avail_gpu == 0:
        sorted_models = sorted(candidates.items(), key=lambda x: x[1]["cpu"], reverse=True)
        for model_name, req in sorted_models:
            if avail_cpu >= req["cpu"]:
                return model_name
        return min(candidates.keys(), key=lambda x: candidates[x]["cpu"])  # fallback

    # Si GPU présent, tri décroissant GPU puis CPU
    sorted_models = sorted(candidates.items(), key=lambda x: (x[1]["gpu"], x[1]["cpu"]), reverse=True)
    for model_name, req in sorted_models:
        if avail_cpu >= req["cpu"] and avail_gpu >= req["gpu"]:
            return model_name

    return min(candidates.keys(), key=lambda x: candidates[x]["cpu"])  # fallback

# --- Endpoint Flask ---
@app.route("/analyze", methods=["POST"])
def analyze():
    try:
        start_time = time.time()
        data = request.get_json()
        prompt_text = data.get("prompt", "")

        # Choix automatique du modèle
        selected_model = choose_model()
        if not selected_model:
            return jsonify({"error": "Aucun modèle Ollama installé trouvé."}), 500

        model = ChatOllama(model=selected_model)

        # Préparer le prompt
        chat_prompt = ChatPromptTemplate.from_template(
            "You are a marine AI assistant. {prompt}"
        )
        messages = chat_prompt.format_messages(prompt=prompt_text)

        # ⚡ Utilisation correcte : invoke()
        response_msg = model.invoke(messages)  # renvoie AIMessage
        text_response = response_msg.content  # extraire le texte pour JSON

        elapsed = round(time.time() - start_time, 2)

        return jsonify({
            "response": text_response,
            "model_used": selected_model,
            "available_cpu_gb": round(get_available_memory_gb(), 1),
            "available_gpu_gb": round(get_available_vram_gb(), 1),
            "processing_time_s": elapsed
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500

if __name__ == "__main__":
    app.run(debug=False)
