from collections import deque, Counter
import subprocess
import threading
import time
from flask import Blueprint, request, jsonify
from app.services.ai_service import predict_sign

ai_bp = Blueprint("ai", __name__)

_server_voice_enabled = True
_recent_preds = deque(maxlen=3)
_last_spoken_sign = ""
_last_spoken_time = 0.0

SIGN_PHRASES = {
    "STOP": "Attention, panneau Stop détecté.",
    "LEFT": "Panneau tourner à gauche.",
    "RIGHT": "Panneau tourner à droite.",
    "SLOW": "Ralentissement demandé.",
    "ARRIVAL": "Zone d'arrivée atteinte, livraison prête."
}

def speak_windows_async(text):
    if not _server_voice_enabled or not text:
        return
    def _run():
        try:
            ps_cmd = (
                "Add-Type -AssemblyName System.Speech; "
                "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                "$s.Rate = 1; "
                f"$s.Speak('{text}');"
            )
            subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_cmd],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
        except Exception:
            pass
    threading.Thread(target=_run, daemon=True).start()


@ai_bp.route("/api/voice/toggle", methods=["POST"])
def toggle_server_voice():
    global _server_voice_enabled
    data = request.get_json(silent=True) or {}
    if "enabled" in data:
        _server_voice_enabled = bool(data["enabled"])
    else:
        _server_voice_enabled = not _server_voice_enabled
    if _server_voice_enabled:
        speak_windows_async("Synthèse vocale activée.")
    return jsonify({"success": True, "voice_enabled": _server_voice_enabled})


@ai_bp.route("/api/ai/predict", methods=["POST"])
def predict():
    global _last_spoken_sign, _last_spoken_time

    if "image" not in request.files:
        return jsonify({"success": False, "message": "Aucune image envoyee"}), 400

    image_file = request.files["image"]
    if image_file.filename == "":
        return jsonify({"success": False, "message": "Nom de fichier invalide"}), 400

    try:
        image_bytes = image_file.read()
        result = predict_sign(image_bytes)

        raw_class = result.get("class", "NO_SIGN")
        confidence = float(result.get("confidence", 0))

        # Vote majoritaire sur les 3 dernieres images pour eviter les confusions ponctuelles
        _recent_preds.append(raw_class)
        voted_class, votes = Counter(_recent_preds).most_common(1)
        if votes >= 2:
            result["class"] = voted_class

        final_class = result["class"]
        now = time.time()

        # Annonce vocale des qu'un panneau valide est confirme (>= 60%)
        if _server_voice_enabled and final_class in SIGN_PHRASES and confidence >= 60.0:
            if final_class != _last_spoken_sign or (now - _last_spoken_time) >= 4.0:
                _last_spoken_sign = final_class
                _last_spoken_time = now
                speak_windows_async(SIGN_PHRASES[final_class])

        return jsonify({
            "success": True,
            "prediction": result
        }), 200

    except FileNotFoundError as error:
        return jsonify({"success": False, "message": str(error)}), 503
    except ValueError as error:
        return jsonify({"success": False, "message": str(error)}), 400
    except Exception as error:
        return jsonify({
            "success": False,
            "message": "Erreur pendant la reconnaissance IA",
            "details": str(error)
        }), 500
