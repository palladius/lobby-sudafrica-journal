#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "google-genai",
#     "pydantic",
#     "pillow",
# ]
# ///
"""
LLM + Perceptual Pixarization Quality Evaluator (`valuta_pixarizzazione.py`).

Compares an original camera photo and its Pixarized counterpart to detect:
1. "Photocopy / Beauty-Filter" failures (90-99% identical to original photo, smoothed skin, no 3D cartoon geometry/eyes).
2. "Uncanny Hybrid" partial failures (e.g. one person cartoonized while another face remains raw photo).
3. True 3D Pixar CGI transformations that preserve composition, poses, clothing, and character traits.

Usage:
  # Single pair:
  ./bin/valuta_pixarizzazione.py <original.jpg> <pixar.png>

  # Scan one or more days (YYYY-MM-DD or YYYYMMDD) and flag bad Pixarizations:
  ./bin/valuta_pixarizzazione.py --days 2026-02-15 2026-02-14 2026-02-16 --json out.json
"""
import argparse
import concurrent.futures
import glob
import json
import os
import re
import sys
from pathlib import Path
from typing import Literal

from google import genai
from google.genai import types
from PIL import Image, ImageChops, ImageStat
from pydantic import BaseModel, Field


class PixarScoreResult(BaseModel):
    verdict: Literal["PHOTOCOPY_FAIL", "HYBRID_WEAK", "PIXAR_PASS"] = Field(
        description=(
            "PHOTOCOPY_FAIL if the output looks >=80% like the original photograph with mere skin-smoothing/airbrushing "
            "or realistic human proportions/small realistic eyes; "
            "HYBRID_WEAK if only partially stylized (e.g. one character is 3D Pixar while another face is still photographic, "
            "or mild semi-realistic filter); "
            "PIXAR_PASS if genuinely reimagined as a 3D Pixar animated CGI movie frame."
        )
    )
    pixar_stylization_score: int = Field(
        ge=1,
        le=10,
        description=(
            "1-10 score for 3D Pixar CGI cartoon stylization. "
            "1-3 = Horrible photocopy / beauty-filter airbrushing (faces, tiny realistic eyes, skin pores/lighting look almost identical to the real photo). "
            "4 = Slight painterly/filter touch but still fundamentally photographic faces. "
            "5-6 = Partial/inconsistent stylization or uncanny semi-real hybrid (e.g., one face Pixarized, another left photographic). "
            "7-8 = Good, unmistakable 3D Pixar animated style (enlarged expressive 3D cartoon eyes, stylized facial geometry, CGI shading). "
            "9-10 = Studio-grade Pixar movie frame (Luca / Coco / Toy Story level 3D character design and stylized environment)."
        ),
    )
    scene_and_identity_score: int = Field(
        ge=1,
        le=10,
        description="1-10 score for preserving composition, poses, clothing, expressions, and recognizable character traits from the original.",
    )
    overall_score: int = Field(
        ge=1,
        le=10,
        description="Overall Pixarization quality (1-10). MUST NOT exceed pixar_stylization_score: a photocopy/filter MUST score <= 3 even if scene fidelity is 10.",
    )
    estimated_photocopy_similarity_pct: int = Field(
        ge=0,
        le=100,
        description="Estimated visual closeness to a raw/filtered photograph rather than 3D animation (e.g., 90-98% for a beauty-filter photocopy, 15-40% for true 3D Pixar).",
    )
    critique_it: str = Field(
        description="Concise 1-2 sentence diagnostic in Italian explaining specifically why it passed or failed (focusing on faces, eyes, 3D geometry vs photo-filter)."
    )


EVAL_PROMPT = """Sei un severissimo Art Director Pixar incaricato di fare Quality Assurance sulle "bananizzazioni" (trasformazioni da foto reale a frame 3D Pixar).

Ti vengono mostrate DUE immagini nell'ordine:
- IMMAGINE 1: La fotografia REALE originale.
- IMMAGINE 2: La versione "Pixarizzata" da valutare.

ATTENZIONE AI FALSI POSITIVI ("EFFETTO FOTOCOPIA / FILTRO BELLEZZA"):
Alcuni modelli pigri restituiscono un'immagine al 90-98% identica alla foto originale, limitandosi a lisciare la pelle (airbrushing/beauty filter), saturare leggermente i colori o ammorbidire lo sfondo, lasciando però **proporzioni facciali fotografiche, occhi piccoli e realistici da foto umana, barba/pelle fotografica**.
- Se IMMAGINE 2 sembra una foto ritoccata o levigata anziché un vero film d'animazione 3D CGI Pixar (come *Luca*, * Toy Story*, *Up*, *Coco*), DEVI bocciarla senza pietà con `verdict = "PHOTOCOPY_FAIL"`, `pixar_stylization_score` tra **1 e 3**, e `overall_score` <= `pixar_stylization_score`!
- Se IMMAGINE 2 ha un effetto ibrido/incoerente (es. un personaggio ha occhi grandi Pixar ma un altro bambino accanto ha ancora la faccia fotografica reale, oppure è solo vagamente illustrata ma troppo fotorealistica), assegna `verdict = "HYBRID_WEAK"` e `pixar_stylization_score` tra **4 e 6**.
- Assegna `verdict = "PIXAR_PASS"` e `pixar_stylization_score` **7-10** SOLO se TUTTI i soggetti umani ( o animali/piatti protagonisti se non ci sono persone) sono chiaramente ridisegnati in vero stile **3D CGI Pixar** (occhi espressivi cartoon 3D, volumi stilizzati, shading cinematografico d'animazione), pur mantenendo posa, vestiti e composizione dell'originale.

Nota per scene senza esseri umani (es. paesaggi, piatti di colazione, animali lontani): valuta se le texture, le luci e le forme sono davvero stilizzate in 3D CGI illustrato/animato anziché essere la foto originale leggermente filtrata.
"""


def load_resized_for_vlm(path: str, max_side: int = 1024) -> Image.Image:
    im = Image.open(path).convert("RGB")
    im.thumbnail((max_side, max_side))
    return im


def compute_pixel_l1_diff(orig_path: str, pixar_path: str) -> float:
    """Normalized mean absolute pixel difference (0..100) on 256x256 RGB thumbnails."""
    a = Image.open(orig_path).convert("RGB").resize((256, 256), Image.Resampling.BILINEAR)
    b = Image.open(pixar_path).convert("RGB").resize((256, 256), Image.Resampling.BILINEAR)
    diff = ImageChops.difference(a, b)
    stat = ImageStat.Stat(diff)
    return round(sum(stat.mean) / (3.0 * 255.0) * 100.0, 2)


def evaluate_pair(client: genai.Client, orig_path: str, pixar_path: str, model: str) -> dict:
    import time
    orig_im = load_resized_for_vlm(orig_path)
    pix_im = load_resized_for_vlm(pixar_path)
    l1_pct = compute_pixel_l1_diff(orig_path, pixar_path)

    models_to_try = [model, model, "gemini-3.5-flash-lite"]
    last_err = None
    resp = None
    for idx, m_id in enumerate(models_to_try):
        try:
            resp = client.models.generate_content(
                model=m_id,
                contents=[
                    "IMMAGINE 1 (FOTO REALE ORIGINALE):",
                    orig_im,
                    "IMMAGINE 2 (VERSIONE PIXARIZZATA DA GIUDICARE):",
                    pix_im,
                    EVAL_PROMPT,
                ],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=PixarScoreResult,
                    temperature=0.0,
                ),
            )
            break
        except Exception as exc:
            last_err = exc
            time.sleep(1.5 * (idx + 1))
    if resp is None:
        raise last_err
    parsed = PixarScoreResult.model_validate_json(resp.text)
    # Enforce hard invariant: overall_score cannot exceed pixar_stylization_score
    overall = min(parsed.overall_score, parsed.pixar_stylization_score)
    return {
        "original": orig_path,
        "pixar": pixar_path,
        "verdict": parsed.verdict,
        "pixar_stylization_score": parsed.pixar_stylization_score,
        "scene_and_identity_score": parsed.scene_and_identity_score,
        "overall_score": overall,
        "estimated_photocopy_similarity_pct": parsed.estimated_photocopy_similarity_pct,
        "pixel_l1_diff_pct": l1_pct,
        "critique_it": parsed.critique_it,
    }


def extract_pairs_from_post(repo_root: Path, day_str: str) -> list[dict]:
    norm = day_str.replace("-", "")
    if len(norm) == 8:
        yyyy, mm, dd = norm[:4], norm[4:6], norm[6:8]
        prefix = f"{yyyy}-{mm}-{dd}"
    else:
        prefix = day_str
    posts = sorted((repo_root / "jekyll-site" / "_posts").glob(f"{prefix}-*.md"))
    pairs = []
    if not posts:
        return pairs
    post_path = posts[0]
    text = post_path.read_text(encoding="utf-8")
    pattern = re.compile(
        r'\{%\s*include\s+captionizer\.html\s+([^%]+)%\}', re.MULTILINE
    )
    for m in pattern.finditer(text):
        attrs = m.group(1)
        orig_m = re.search(r'original="([^"]+)"', attrs)
        pix_m = re.search(r'pixar="([^"]+)"', attrs)
        cap_m = re.search(r'caption="([^"]+)"', attrs)
        if orig_m and pix_m:
            orig_rel = orig_m.group(1).lstrip("/")
            pix_rel = pix_m.group(1).lstrip("/")
            orig_abs = repo_root / "jekyll-site" / orig_rel
            pix_abs = repo_root / "jekyll-site" / pix_rel
            if orig_abs.exists() and pix_abs.exists():
                pairs.append({
                    "day": prefix,
                    "post": str(post_path.relative_to(repo_root)),
                    "caption": cap_m.group(1) if cap_m else pix_abs.name,
                    "original": str(orig_abs),
                    "pixar": str(pix_abs),
                })
    return pairs


def main():
    parser = argparse.ArgumentParser(description="Valuta la qualità di una Pixarizzazione rispetto alla foto originale via Gemini VLM.")
    parser.add_argument("original", nargs="?", help="Percorso foto originale")
    parser.add_argument("pixar", nargs="?", help="Percorso foto pixarizzata")
    parser.add_argument("--days", nargs="+", help="Scansiona tutte le coppie captionizer di uno o più giorni (es. 2026-02-15 2026-02-14)")
    parser.add_argument("--model", default=os.environ.get("PIXAR_JUDGE_MODEL", "gemini-4-hydrogen"), help="Modello VLM giudice (default: gemini-4-hydrogen)")
    parser.add_argument("--min-score", type=int, default=7, help="Soglia minima di superamento (default: 7/10)")
    parser.add_argument("--workers", type=int, default=6, help="Thread paralleli per scansione multi-foto")
    parser.add_argument("--json", dest="json_out", help="Salva report completo in JSON")
    parser.add_argument("--fail-on-bad", action="store_true", help="Exit code 1 se almeno una foto è sotto --min-score")
    args = parser.parse_args()

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("ERRORE: GEMINI_API_KEY non impostata.", file=sys.stderr)
        sys.exit(2)

    client = genai.Client(api_key=api_key)
    repo_root = Path(__file__).resolve().parent.parent

    if args.days:
        work = []
        for d in args.days:
            work.extend(extract_pairs_from_post(repo_root, d))
        print(f"🔍 Valutazione VLM ({args.model}) su {len(work)} coppie in {len(args.days)} giorni...")
        results = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
            fut_map = {
                ex.submit(evaluate_pair, client, item["original"], item["pixar"], args.model): item
                for item in work
            }
            for fut in concurrent.futures.as_completed(fut_map):
                item = fut_map[fut]
                res = fut.result()
                res["day"] = item["day"]
                res["caption"] = item["caption"]
                results.append(res)
                icon = "✅" if res["overall_score"] >= args.min_score else ("❌" if res["verdict"] == "PHOTOCOPY_FAIL" else "⚠️")
                print(
                    f"  {icon} [{res['day']}] {res['overall_score']:2d}/10 ({res['verdict']}, sim={res['estimated_photocopy_similarity_pct']}%, L1={res['pixel_l1_diff_pct']}%) "
                    f"— {Path(res['pixar']).name}: {res['critique_it']}"
                )
        results.sort(key=lambda r: (r["overall_score"], -r["estimated_photocopy_similarity_pct"]))
        bad = [r for r in results if r["overall_score"] < args.min_score]
        print(f"\n📊 Riepilogo: {len(results) - len(bad)}/{len(results)} promosse (>={args.min_score}/10), {len(bad)} bocciate/deboli.")
        if args.json_out:
            Path(args.json_out).write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
            print(f"💾 Report salvato in {args.json_out}")
        if args.fail_on_bad and bad:
            sys.exit(1)
        return

    if not args.original or not args.pixar:
        parser.error("Specifica <original> <pixar> oppure --days YYYY-MM-DD ...")

    res = evaluate_pair(client, args.original, args.pixar, args.model)
    icon = "✅" if res["overall_score"] >= args.min_score else "❌"
    print(json.dumps(res, indent=2, ensure_ascii=False))
    print(f"\n{icon} Voto finale: {res['overall_score']}/10 ({res['verdict']}) — {res['critique_it']}")
    if args.fail_on_bad and res["overall_score"] < args.min_score:
        sys.exit(1)


if __name__ == "__main__":
    main()
