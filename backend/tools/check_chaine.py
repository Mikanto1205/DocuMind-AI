import json
import sys
import time

from PIL import Image, ImageDraw, ImageFont

from app.core.config import settings
from app.features.extraction.heuristics import heuristic_extract
from app.features.extraction.llm import extract_with_llm
from app.features.extraction.ocr import extract_text

# 1) Image de test (ou fichier passé en argument : python test_chaine.py facture.png)
if len(sys.argv) > 1:
    path = sys.argv[1]
    mime = "application/pdf" if path.lower().endswith(".pdf") else "image/png"
else:
    path, mime = "test_facture.png", "image/png"
    img = Image.new("RGB", (1100, 420), "white")
    d = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=40)
    lignes = [
        "FACTURE N FA-2025-001",
        "Fournisseur : ACME Madagascar",
        "Date : 10/10/2025",
        "Montant HT : 1 200 000 Ar",
        "TVA : 144 000 Ar",
        "Montant TTC : 1 344 000 Ar",
    ]
    for i, ligne in enumerate(lignes):
        d.text((30, 20 + i * 62), ligne, fill="black", font=font)
    img.save(path)
    print("Image de test créée :", path)

# 2) OCR
print("\n=== OCR ===")
t0 = time.time()
texte, methode, conf, mots = extract_text(path, mime)
print(f"Méthode : {methode} | confiance : {conf}% | mots : {len(mots)} | {time.time() - t0:.1f} s")
print(texte)

# 3) LLM
print(f"\n=== LLM ({settings.GROQ_MODEL}) ===")
print("Premier appel : comptez 20 à 90 s (chargement du modèle sur CPU)...")
t0 = time.time()
try:
    resultat = extract_with_llm(texte)
    print(f"OK en {time.time() - t0:.1f} s")
    print(json.dumps(resultat, indent=2, ensure_ascii=False))
except Exception as exc:
    print("LLM indisponible :", exc)
    print("Repli sur l'extraction par expressions régulières :")
    print(json.dumps(heuristic_extract(texte), indent=2, ensure_ascii=False))
