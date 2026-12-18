#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = [
#     "google-genai",
#     "pydantic",
# ]
# ///
"""
Generates lightweight client-side EN + DE translation dictionaries for all 22 journal posts
and global UI / cards (`jekyll-site/assets/i18n/ui.json` and `jekyll-site/assets/i18n/posts/YYYY-MM-DD.json`).

Uses Ruby's exact `kramdown` gem (from `jekyll-site/vendor/bundle`) in memory (zero Jekyll build!)
so every extracted block's alphanumeric key (`alpha_key`) matches the production DOM 100%.
"""
import concurrent.futures
import html
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

REPO_ROOT = Path(__file__).resolve().parent.parent
SITE_DIR = REPO_ROOT / "jekyll-site"
I18N_DIR = SITE_DIR / "assets" / "i18n"
POSTS_I18N_DIR = I18N_DIR / "posts"


def alpha_key(text: str) -> str:
    """Deterministic Unicode letter+digit key identical to JS `text.toLowerCase().match(/[\\p{L}\\p{N}]+/gu)?.join(' ')`."""
    unescaped = html.unescape(re.sub(r"<[^>]+>", " ", text))
    # Python `re` \w includes letters, digits, underscore; strip underscores and split on non-alnum
    tokens = re.findall(r"[^\W_]+", unescaped.lower(), flags=re.UNICODE)
    return " ".join(tokens)


RUBY_EXTRACTOR = r"""
require 'json'
require 'kramdown'
require 'yaml'

post_path = ARGV[0]
raw = File.read(post_path, encoding: 'UTF-8')
m = raw.match(/\A---\n(.*?)\n---\n(.*)\z/m)
abort("Bad frontmatter in #{post_path}") unless m
fm = YAML.safe_load(m[1], permitted_classes: [Time, Date])
body = m[2]

items = []

# 1. Extract captionizer captions
body.scan(/\{%\s*include\s+captionizer\.html\s+([^%]+)%\}/m) do |(attrs)|
  if (cm = attrs.match(/caption="([^"]+)"/))
    items << { kind: 'caption', html: cm[1] }
  end
end

# 2. Extract mosaic main captions & per-tile captions
body.scan(/\{%\s*capture\s+(\w+)\s*%\}(.*?)\{%\s*endcapture\s*%\}/m) do |(var_name, inner)|
  if body.match?(/include\s+mosaic\.html[^\n]*items=#{Regexp.escape(var_name)}/)
    inner.each_line do |ln|
      parts = ln.strip.split('|')
      if parts.size >= 3 && !parts[2].strip.empty?
        items << { kind: 'mosaic_tile', html: parts[2].strip }
      end
    end
  end
  if body.match?(/include\s+sightings\.html[^\n]*items=#{Regexp.escape(var_name)}/)
    inner.each_line do |ln|
      next if ln.strip.empty?
      parts = ln.strip.split('|')
      name = (parts[1] || '').strip
      count = (parts[2] || '').strip
      note = (parts[4] || '').strip
      items << { kind: 'sighting_name', html: name } unless name.empty?
      items << { kind: 'sighting_count', html: count } if !count.empty? && count !~ /\A\d+\z/
      items << { kind: 'sighting_note', html: note } unless note.empty?
    end
  end
end

body.scan(/\{%\s*include\s+mosaic\.html\s+([^%]+)%\}/m) do |(attrs)|
  if (cm = attrs.match(/caption="([^"]+)"/))
    items << { kind: 'caption', html: cm[1] }
  end
end

body.scan(/\{%\s*include\s+sightings\.html\s+([^%]+)%\}/m) do |(attrs)|
  if (tm = attrs.match(/title="([^"]+)"/))
    items << { kind: 'sightings_title', html: tm[1] }
  end
end

# 3. Strip Liquid tags & fenced mermaid blocks before passing prose to Kramdown
clean_md = body.dup
clean_md.gsub!(/```mermaid.*?```/m, "\n")
clean_md.gsub!(/\{%\s*capture\s+\w+\s*%\}.*?\{%\s*endcapture\s*%\}/m, "\n")
clean_md.gsub!(/\{%.*?%\}/m, "\n")
clean_md.gsub!(/<!--.*?-->/m, "\n")

rendered = Kramdown::Document.new(clean_md).to_html

# Extract leaf/prose blocks: h1..h4, p, li (without nested ul/ol), th, td
rendered.scan(/<(h[1-4]|p|li|th|td)(?:\s[^>]*)?>(.*?)<\/\1>/m) do |tag, inner|
  next if inner.include?('<ul') || inner.include?('<ol') || inner.include?('<video') || inner.include?('<img')
  stripped = inner.strip
  next if stripped.empty?
  # Skip pure numbers or short codes like P1..P6
  plain = stripped.gsub(/<[^>]+>/, '').strip
  next if plain.empty? || plain =~ /\A[\d\W]+\z/
  items << { kind: tag, html: stripped }
end

puts JSON.generate({
  title: fm['title'].to_s,
  clean_title: (fm['clean-title'] || fm['title']).to_s,
  items: items
})
"""


class TranslatedSegment(BaseModel):
    id: int = Field(description="Exact integer id from the input segment list.")
    en: str = Field(description="Natural, vivid English translation preserving any inline HTML tags (<strong>, <em>, <a href=...>, <code>) and emojis.")
    de: str = Field(description="Natural, vivid German (Hochdeutsch) translation preserving any inline HTML tags (<strong>, <em>, <a href=...>, <code>) and emojis.")


class PostTranslationBatch(BaseModel):
    title_en: str = Field(description="English full post title (keep leading emoji and translate day/month prefix, e.g. '🏖️ Sun 15Feb: ...').")
    title_de: str = Field(description="German full post title (keep leading emoji and translate day/month prefix, e.g. '🏖️ So 15. Feb: ...').")
    clean_title_en: str = Field(description="English clean card title (NO emojis, NO day/date prefix).")
    clean_title_de: str = Field(description="German clean card title (NO emojis, NO day/date prefix).")
    segments: list[TranslatedSegment]


SYSTEM_INSTRUCTIONS = """You are translating the Carlesso family's South Africa 2026 travel journal from Italian into BOTH English (`en`) and German (`de`).

RULES:
1. Keep family names and affectionate nicknames intact: **Papino** (or Papino Riccardo), **Kate** (or Mamma Kate / Mum Kate / Mama Kate), **Ale** (Alessandro), **Seby** (Sebastian), and **Lobby** (the digital lobster AI assistant 🦞).
2. Preserve EVERY inline HTML tag (`<strong>`, `<em>`, `<a href="...">`, `<code>`, `<br>`) and leading/inline emojis accurately! Never strip `<a href="...">` URLs.
3. Tone: Warm, witty, vivid, authentic family travelogue (never stiff or bureaucratic). In German, use natural modern travelogue German (`wir`-form where Italian uses 1st person plural, `ich` where Riccardo writes solo on Feb 22-25).
4. Return EVERY segment `id` from the input array without skipping any!
"""


def extract_post_segments(post_path: Path) -> dict:
    env = os.environ.copy()
    env["PATH"] = f"{Path.home()}/.rbenv/shims:{Path.home()}/.local/share/mise/shims:" + env.get("PATH", "")
    res = subprocess.run(
        ["bundle", "exec", "ruby", "-e", RUBY_EXTRACTOR, str(post_path)],
        cwd=str(SITE_DIR),
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(res.stdout)


def translate_post(client: genai.Client, model: str, post_path: Path, force: bool = False) -> tuple[str, dict]:
    day_str = post_path.name[:10]
    out_file = POSTS_I18N_DIR / f"{day_str}.json"
    extracted = extract_post_segments(post_path)

    # Deduplicate segments by alpha_key while keeping order
    unique_map: dict[str, str] = {}
    for it in extracted["items"]:
        k = alpha_key(it["html"])
        if k and k not in unique_map:
            unique_map[k] = it["html"]

    if out_file.exists() and not force:
        existing = json.loads(out_file.read_text(encoding="utf-8"))
        # Check if >=95% of keys already exist
        existing_blocks = existing.get("blocks", {})
        missing = [k for k in unique_map if k not in existing_blocks]
        if not missing and existing.get("clean_title", {}).get("de"):
            print(f"  ⏭️  {day_str}: already up-to-date ({len(existing_blocks)} segments)")
            return day_str, existing

    indexed_inputs = [
        {"id": idx, "it_html": html_val}
        for idx, (_, html_val) in enumerate(unique_map.items())
    ]
    keys_by_id = {idx: k for idx, (k, _) in enumerate(unique_map.items())}

    # Split into chunks of <= 45 segments so even large posts (like Feb 24) decode fast & reliably
    CHUNK_SIZE = 45
    blocks_out: dict[str, dict[str, str]] = {}
    title_en = title_de = clean_en = clean_de = ""

    for c_start in range(0, max(1, len(indexed_inputs)), CHUNK_SIZE):
        chunk = indexed_inputs[c_start : c_start + CHUNK_SIZE]
        payload = {
            "day": day_str,
            "title_it": extracted["title"],
            "clean_title_it": extracted["clean_title"],
            "segments": chunk,
        }
        models_to_try = [model, model, "gemini-3.5-flash-lite"]
        resp = None
        last_err = None
        for attempt, m_id in enumerate(models_to_try):
            try:
                resp = client.models.generate_content(
                    model=m_id,
                    contents=[
                        SYSTEM_INSTRUCTIONS,
                        "Translate this JSON payload into English (`en`) and German (`de`):\n"
                        + json.dumps(payload, ensure_ascii=False),
                    ],
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=PostTranslationBatch,
                        temperature=0.1,
                    ),
                )
                break
            except Exception as exc:
                last_err = exc
                time.sleep(2 * (attempt + 1))
        if resp is None:
            raise RuntimeError(f"Failed translating {day_str}: {last_err}")

        parsed = PostTranslationBatch.model_validate_json(resp.text)
        if c_start == 0:
            title_en = parsed.title_en
            title_de = parsed.title_de
            clean_en = parsed.clean_title_en
            clean_de = parsed.clean_title_de
        for seg in parsed.segments:
            if seg.id in keys_by_id:
                blocks_out[keys_by_id[seg.id]] = {"en": seg.en, "de": seg.de}

    post_data = {
        "day": day_str,
        "title": {"it": extracted["title"], "en": title_en, "de": title_de},
        "clean_title": {"it": extracted["clean_title"], "en": clean_en, "de": clean_de},
        "blocks": blocks_out,
    }
    out_file.write_text(json.dumps(post_data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  ✅ {day_str}: translated {len(blocks_out)}/{len(unique_map)} segments -> {out_file.name}")
    return day_str, post_data


UI_STATIC = {
    "site_title": {
        "it": "🇿🇦 Sudafrica 2026: Diario di Famiglia",
        "en": "🇿🇦 South Africa 2026: Family Journal",
        "de": "🇿🇦 Südafrika 2026: Familientagebuch",
    },
    "nav_diario": {"it": "📖 Diario", "en": "📖 Journal", "de": "📖 Tagebuch"},
    "nav_about": {"it": "About", "en": "About", "de": "Über uns"},
    "tab_all": {"it": "Tutte le Tappe (21)", "en": "All Stages (21)", "de": "Alle Etappen (21)"},
    "tab_1": {"it": "🦁 1. Pilanesberg (6)", "en": "🦁 1. Pilanesberg (6)", "de": "🦁 1. Pilanesberg (6)"},
    "tab_2": {"it": "🦒 2. Johannesburg (2)", "en": "🦒 2. Johannesburg (2)", "de": "🦒 2. Johannesburg (2)"},
    "tab_3": {
        "it": "🍷 3. Cape Town & Simon's Beach (9)",
        "en": "🍷 3. Cape Town & Simon's Beach (9)",
        "de": "🍷 3. Kapstadt & Simon's Beach (9)",
    },
    "tab_4": {
        "it": "🍷 4. Franschhoek Solo (3)",
        "en": "🍷 4. Franschhoek Solo (3)",
        "de": "🍷 4. Franschhoek Solo (3)",
    },
    "tab_5": {"it": "✈️ Ritorno (1)", "en": "✈️ Return (1)", "de": "✈️ Rückreise (1)"},
    "pill_tappa1": {"it": "Pilanesberg", "en": "Pilanesberg", "de": "Pilanesberg"},
    "pill_tappa2": {"it": "Johannesburg", "en": "Johannesburg", "de": "Johannesburg"},
    "pill_tappa3": {"it": "Cape Town", "en": "Cape Town", "de": "Kapstadt"},
    "pill_tappa4": {"it": "Franschhoek", "en": "Franschhoek", "de": "Franschhoek"},
    "pill_ritorno": {"it": "Ritorno", "en": "Return", "de": "Rückreise"},
    "sort_asc": {"it": "📅 5 → 25 Feb", "en": "📅 Feb 5 → 25", "de": "📅 5. → 25. Feb"},
    "sort_desc": {"it": "🔄 25 → 5 Feb", "en": "🔄 Feb 25 → 5", "de": "🔄 25. → 5. Feb"},
    "diario_h1": {"it": "📖 Diario di Viaggio", "en": "📖 Travel Journal", "de": "📖 Reisetagebuch"},
    "diario_sub": {
        "it": "🇿🇦 Sudafrica, Febbraio 2026",
        "en": "🇿🇦 South Africa, February 2026",
        "de": "🇿🇦 Südafrika, Februar 2026",
    },
    "diario_intro": {
        "it": "Il diario del nostro incredibile viaggio in famiglia in Sudafrica 🇿🇦<br><em>Tre settimane tra safari, oceano, vigneti e avventure indimenticabili.</em>",
        "en": "The journal of our incredible family adventure in South Africa 🇿🇦<br><em>Three weeks of safaris, ocean coastlines, vineyards, and unforgettable memories.</em>",
        "de": "Das Tagebuch unserer unglaublichen Familienreise nach Südafrika 🇿🇦<br><em>Drei Wochen voller Safaris, Ozeanküsten, Weingüter und unvergesslicher Abenteuer.</em>",
    },
    "view_cards": {"it": "🎬 Card Netflix", "en": "🎬 Netflix Cards", "de": "🎬 Netflix-Karten"},
    "view_list": {"it": "📋 Lista", "en": "📋 List", "de": "📋 Liste"},
    "phase_1": {
        "it": "🦁 Prima Tappa: Pilanesberg National Park",
        "en": "🦁 Stage 1: Pilanesberg National Park",
        "de": "🦁 1. Etappe: Pilanesberg National Park",
    },
    "phase_2": {
        "it": "🦒 Seconda Tappa: Johannesburg & Dintorni",
        "en": "🦒 Stage 2: Johannesburg & Surroundings",
        "de": "🦒 2. Etappe: Johannesburg & Umgebung",
    },
    "phase_3": {
        "it": "🍷 Terza Tappa: Cape Town, Simon's Beach e dintorni",
        "en": "🍷 Stage 3: Cape Town, Simon's Beach & Surroundings",
        "de": "🍷 3. Etappe: Kapstadt, Simon's Beach & Umgebung",
    },
    "phase_4": {
        "it": "🍷 4a Tappa: Papino da solo in Franschhoek & Winelands",
        "en": "🍷 Stage 4: Papino Solo in Franschhoek & Winelands",
        "de": "🍷 4. Etappe: Papino solo in Franschhoek & Winelands",
    },
    "phase_5": {"it": "✈️ Ritorno", "en": "✈️ Return Journey", "de": "✈️ Rückreise"},
    "prev_day": {"it": "← Giorno Precedente", "en": "← Previous Day", "de": "← Vorheriger Tag"},
    "next_day": {"it": "Giorno Successivo →", "en": "Next Day →", "de": "Nächster Tag →"},
    "back_diary": {"it": "← 📖 Torna al Diario", "en": "← 📖 Back to Journal", "de": "← 📖 Zurück zum Tagebuch"},
    "breadcrumb_diary": {"it": "📖 Diario di Viaggio", "en": "📖 Travel Journal", "de": "📖 Reisetagebuch"},
    "click_toggle": {"it": "🔄 Clicca per cambiare", "en": "🔄 Click to switch", "de": "🔄 Klicken zum Wechseln"},
    "mosaic_open": {"it": "🔍 Apri", "en": "🔍 Open", "de": "🔍 Öffnen"},
    "sightings_notebook": {
        "it": "📝 Annotati sul taccuino (senza scatto):",
        "en": "📝 Noted in our safari notebook (no photo):",
        "de": "📝 Im Safari-Notizbuch vermerkt (ohne Foto):",
    },
    "about_p1": {
        "it": "Questo è il diario di viaggio del Sudafrica della famiglia Carlesso.",
        "en": "This is the Carlesso family's South Africa travel journal.",
        "de": "Dies ist das Südafrika-Reisetagebuch der Familie Carlesso.",
    },
    "about_p2": {
        "it": 'It was vibecoded with openclaw (Lobby) during the trip and then cleaned up with <a href="https://antigravity.google/">Antigravity</a> afterwards.',
        "en": 'It was vibecoded with OpenClaw (Lobby) live during the trip and polished afterwards with <a href="https://antigravity.google/">Antigravity</a>.',
        "de": 'Es wurde während der Reise live mit OpenClaw (Lobby) per Vibecoding erstellt und anschließend mit <a href="https://antigravity.google/">Antigravity</a> verfeinert.',
    },
}


def main():
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        print("ERRORE: GEMINI_API_KEY mancante.", file=sys.stderr)
        sys.exit(1)

    POSTS_I18N_DIR.mkdir(parents=True, exist_ok=True)
    model = os.environ.get("I18N_MODEL", "gemini-4-hydrogen")
    force = "--force" in sys.argv
    only_days = [a for a in sys.argv[1:] if not a.startswith("--")]

    client = genai.Client(api_key=api_key)
    posts = sorted((SITE_DIR / "_posts").glob("2026-02-*.md"))
    if only_days:
        posts = [p for p in posts if p.name[:10] in only_days]

    print(f"🌍 Generating EN + DE translations for {len(posts)} posts using {model}...")
    results: dict[str, dict] = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
        futs = {ex.submit(translate_post, client, model, p, force): p for p in posts}
        for fut in concurrent.futures.as_completed(futs):
            day_str, data = fut.result()
            results[day_str] = data

    # Build global ui.json combining UI_STATIC + all 22 posts' titles/clean_titles
    all_posts_meta = {}
    for p_json in sorted(POSTS_I18N_DIR.glob("2026-02-*.json")):
        d = json.loads(p_json.read_text(encoding="utf-8"))
        all_posts_meta[d["day"]] = {
            "title": d["title"],
            "clean_title": d["clean_title"],
        }

    ui_bundle = {
        "ui": UI_STATIC,
        "posts": all_posts_meta,
    }
    ui_path = I18N_DIR / "ui.json"
    ui_path.write_text(json.dumps(ui_bundle, ensure_ascii=False, indent=2), encoding="utf-8")
    total_kb = (sum(f.stat().st_size for f in POSTS_I18N_DIR.glob("*.json")) + ui_path.stat().st_size) / 1024.0
    print(f"\n🎉 Done! Wrote {ui_path.name} + {len(all_posts_meta)} post JSONs (Total i18n payload: {total_kb:.1f} KB).")


if __name__ == "__main__":
    main()
