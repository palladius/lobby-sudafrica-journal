---
layout: page
title: "📖 Diario di Viaggio"
subtitle: "🇿🇦 Sudafrica, Febbraio 2026"
permalink: /diario/
full-width: true
cover-img: /assets/images/pixar/20260208/2026-02-08-lion-pride-recreation-pixar.png
---

<style>
.diary-index {
  max-width: 1380px;
  margin: 0 auto;
  padding: 0 1.25rem 2.5rem;
}

.diary-topbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  margin-bottom: 2rem;
}

.diary-intro {
  margin: 0;
  font-size: 1.12rem;
  line-height: 1.55;
  color: #4a5568;
}

.diary-intro em {
  font-style: italic;
  color: #718096;
}

.diary-view-toggle {
  display: inline-flex;
  background: #edf2f7;
  border-radius: 999px;
  padding: 4px;
  gap: 4px;
  box-shadow: inset 0 1px 2px rgba(0,0,0,0.06);
}

.diary-view-btn {
  border: none;
  background: transparent;
  color: #4a5568;
  font-size: 0.88rem;
  font-weight: 700;
  padding: 0.45rem 0.95rem;
  border-radius: 999px;
  cursor: pointer;
  transition: all 0.18s ease;
}

.diary-view-btn.active {
  background: #2c7a4b;
  color: #ffffff;
  box-shadow: 0 2px 6px rgba(44, 122, 75, 0.3);
}

.diary-phase {
  margin-bottom: 3rem;
}

.diary-phase h2 {
  font-size: 1.55rem;
  font-weight: 800;
  color: #1a202c;
  border-bottom: 3px solid #2c7a4b;
  padding-bottom: 0.55rem;
  margin-bottom: 1.35rem;
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 0.75rem;
}

.diary-phase h2 .phase-range {
  font-size: 0.85rem;
  font-weight: 600;
  color: #718096;
  letter-spacing: 0.04em;
  text-transform: uppercase;
}

/* =========================================================
   🎬 NETFLIX PHOTO CARD MODE (DEFAULT — 2 to 3 wide cards/row)
   ========================================================= */
.diary-cards-grid {
  display: grid;
  grid-template-columns: 1fr;
  gap: 1.5rem;
}

@media (min-width: 640px) {
  .diary-cards-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}

@media (min-width: 1024px) {
  .diary-cards-grid {
    grid-template-columns: repeat(3, 1fr);
    gap: 1.75rem;
  }
}

.diary-netflix-card {
  display: flex;
  flex-direction: column;
  border-radius: 14px;
  overflow: hidden;
  background: #14181c;
  text-decoration: none !important;
  color: #ffffff !important;
  box-shadow: 0 6px 18px rgba(0, 0, 0, 0.14);
  transition: transform 0.25s cubic-bezier(0.2, 0.8, 0.2, 1), box-shadow 0.25s ease;
  position: relative;
}

.diary-netflix-card:hover {
  transform: translateY(-6px) scale(1.015);
  box-shadow: 0 16px 32px rgba(0, 0, 0, 0.24);
  text-decoration: none !important;
  color: #ffffff !important;
}

.diary-card-thumb-wrap {
  position: relative;
  width: 100%;
  aspect-ratio: 16 / 10;
  overflow: hidden;
  background: #1e262c;
}

.diary-card-thumb {
  width: 100%;
  height: 100%;
  object-fit: cover;
  object-position: center 35%;
  display: block;
  transition: transform 0.4s cubic-bezier(0.2, 0.8, 0.2, 1);
}

.diary-netflix-card:hover .diary-card-thumb {
  transform: scale(1.07);
}

/* Subtle bottom cinematic vignette so overlaid badges & titles pop */
.diary-card-thumb-wrap::after {
  content: "";
  position: absolute;
  inset: 0;
  background: linear-gradient(
    to bottom,
    rgba(0, 0, 0, 0.28) 0%,
    rgba(0, 0, 0, 0.0) 32%,
    rgba(0, 0, 0, 0.15) 62%,
    rgba(20, 24, 28, 0.94) 100%
  );
  pointer-events: none;
}

.diary-card-date-pill {
  position: absolute;
  top: 12px;
  left: 12px;
  z-index: 2;
  background: rgba(20, 24, 28, 0.78);
  backdrop-filter: blur(6px);
  color: #f7fafc;
  font-size: 0.78rem;
  font-weight: 800;
  letter-spacing: 0.06em;
  padding: 4px 10px;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.18);
}

.diary-card-star {
  position: absolute;
  top: 10px;
  right: 12px;
  z-index: 2;
  font-size: 1.05rem;
  filter: drop-shadow(0 2px 4px rgba(0,0,0,0.45));
}

.diary-card-body {
  padding: 0.75rem 1.1rem 1rem;
  background: #14181c;
  flex-grow: 1;
  display: flex;
  align-items: flex-start;
}

.diary-card-title {
  margin: 0;
  font-size: 1.06rem;
  font-weight: 700;
  line-height: 1.35;
  color: #f7fafc;
  transition: color 0.2s ease;
}

.diary-netflix-card:hover .diary-card-title {
  color: #68d391;
}

/* =========================================================
   📋 COMPACT LIST MODE (Toggled via button)
   ========================================================= */
.diary-index.mode-list .diary-cards-grid {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}

.diary-index.mode-list .diary-netflix-card {
  flex-direction: row;
  align-items: center;
  background: #f8f9fa;
  color: #1a202c !important;
  border-radius: 10px;
  border-left: 4px solid #2c7a4b;
  box-shadow: none;
  padding: 0.35rem 0.85rem 0.35rem 0.35rem;
}

.diary-index.mode-list .diary-netflix-card:hover {
  background: #e8f5e9;
  transform: translateX(4px);
  box-shadow: 0 2px 8px rgba(0,0,0,0.08);
  color: #1a202c !important;
}

.diary-index.mode-list .diary-card-thumb-wrap {
  width: 96px;
  min-width: 96px;
  aspect-ratio: 16 / 10;
  border-radius: 7px;
}

.diary-index.mode-list .diary-card-thumb-wrap::after {
  display: none;
}

.diary-index.mode-list .diary-card-date-pill {
  position: static;
  display: none;
}

.diary-index.mode-list .diary-card-star {
  position: static;
  order: 3;
  margin-left: auto;
  padding-left: 0.75rem;
  filter: none;
}

.diary-index.mode-list .diary-card-body {
  background: transparent;
  padding: 0.25rem 0.85rem;
}

.diary-index.mode-list .diary-card-title {
  color: #1a202c;
  font-size: 1rem;
}

.diary-index.mode-list .diary-netflix-card:hover .diary-card-title {
  color: #2c7a4b;
}
</style>

{% assign sorted_posts = site.posts | sort: "date" %}

<div class="diary-index" id="diaryIndexRoot">

  <div class="diary-topbar">
    <p class="diary-intro">
      Il diario del nostro incredibile viaggio in famiglia in Sudafrica 🇿🇦<br>
      <em>Tre settimane tra safari, oceano, vigneti e avventure indimenticabili.</em>
    </p>
    <div class="diary-view-toggle" role="group" aria-label="Modalità visualizzazione">
      <button type="button" class="diary-view-btn active" id="btnViewCards" onclick="setDiaryView('cards')">🎬 Card Netflix</button>
      <button type="button" class="diary-view-btn" id="btnViewList" onclick="setDiaryView('list')">📋 Lista</button>
    </div>
  </div>

  <!-- 1. Pilanesberg (5-10 Feb) -->
  <div class="diary-phase">
    <h2>
      <span>🦁 Prima Tappa: Pilanesberg National Park</span>
      <span class="phase-range">5 – 10 Feb</span>
    </h2>
    <div class="diary-cards-grid">
      {% for post in sorted_posts %}
        {% assign post_day = post.date | date: "%-d" | plus: 0 %}
        {% if post_day >= 5 and post_day <= 10 %}
          {% assign card_src = post.card-img | default: post.cover-img | default: post.thumbnail-img %}
          <a href="{{ post.url | relative_url }}" class="diary-netflix-card">
            <div class="diary-card-thumb-wrap">
              <img class="diary-card-thumb" src="{{ card_src | relative_url }}" alt="{{ post.title | strip_html | escape }}" width="640" height="400" loading="lazy" decoding="async">
              <span class="diary-card-date-pill">{{ post.date | date: "%d/%m" }}</span>
              <span class="diary-card-star" title="Confermato da Riccardo">{% if post.reviewed or post.page-status == "REVIEWED" %}⭐{% else %}🚧{% endif %}</span>
            </div>
            <div class="diary-card-body">
              <h3 class="diary-card-title">{{ post.clean-title | default: post.title | strip_html }}</h3>
            </div>
          </a>
        {% endif %}
      {% endfor %}
    </div>
  </div>

  <!-- 2. Johannesburg (11-12 Feb) -->
  <div class="diary-phase">
    <h2>
      <span>🦒 Seconda Tappa: Johannesburg &amp; Dintorni</span>
      <span class="phase-range">11 – 12 Feb</span>
    </h2>
    <div class="diary-cards-grid">
      {% for post in sorted_posts %}
        {% assign post_day = post.date | date: "%-d" | plus: 0 %}
        {% if post_day >= 11 and post_day <= 12 %}
          {% assign card_src = post.card-img | default: post.cover-img | default: post.thumbnail-img %}
          <a href="{{ post.url | relative_url }}" class="diary-netflix-card">
            <div class="diary-card-thumb-wrap">
              <img class="diary-card-thumb" src="{{ card_src | relative_url }}" alt="{{ post.title | strip_html | escape }}" width="640" height="400" loading="lazy" decoding="async">
              <span class="diary-card-date-pill">{{ post.date | date: "%d/%m" }}</span>
              <span class="diary-card-star" title="Confermato da Riccardo">{% if post.reviewed or post.page-status == "REVIEWED" %}⭐{% else %}🚧{% endif %}</span>
            </div>
            <div class="diary-card-body">
              <h3 class="diary-card-title">{{ post.clean-title | default: post.title | strip_html }}</h3>
            </div>
          </a>
        {% endif %}
      {% endfor %}
    </div>
  </div>

  <!-- 3. Cape Town, Simon's Beach e dintorni (13-21 Feb) -->
  <div class="diary-phase">
    <h2>
      <span>🍷 Terza Tappa: Cape Town, Simon's Beach e dintorni</span>
      <span class="phase-range">13 – 21 Feb</span>
    </h2>
    <div class="diary-cards-grid">
      {% for post in sorted_posts %}
        {% assign post_day = post.date | date: "%-d" | plus: 0 %}
        {% if post_day >= 13 and post_day <= 21 %}
          {% assign card_src = post.card-img | default: post.cover-img | default: post.thumbnail-img %}
          <a href="{{ post.url | relative_url }}" class="diary-netflix-card">
            <div class="diary-card-thumb-wrap">
              <img class="diary-card-thumb" src="{{ card_src | relative_url }}" alt="{{ post.title | strip_html | escape }}" width="640" height="400" loading="lazy" decoding="async">
              <span class="diary-card-date-pill">{{ post.date | date: "%d/%m" }}</span>
              <span class="diary-card-star" title="Confermato da Riccardo">{% if post.reviewed or post.page-status == "REVIEWED" %}⭐{% else %}🚧{% endif %}</span>
            </div>
            <div class="diary-card-body">
              <h3 class="diary-card-title">{{ post.clean-title | default: post.title | strip_html }}</h3>
            </div>
          </a>
        {% endif %}
      {% endfor %}
    </div>
  </div>

  <!-- 4. Papino da solo in Franschhoek & Winelands (22-24 Feb) -->
  <div class="diary-phase">
    <h2>
      <span>🍷 4a Tappa: Papino da solo in Franschhoek &amp; Winelands</span>
      <span class="phase-range">22 – 24 Feb</span>
    </h2>
    <div class="diary-cards-grid">
      {% for post in sorted_posts %}
        {% assign post_day = post.date | date: "%-d" | plus: 0 %}
        {% if post_day >= 22 and post_day <= 24 %}
          {% assign card_src = post.card-img | default: post.cover-img | default: post.thumbnail-img %}
          <a href="{{ post.url | relative_url }}" class="diary-netflix-card">
            <div class="diary-card-thumb-wrap">
              <img class="diary-card-thumb" src="{{ card_src | relative_url }}" alt="{{ post.title | strip_html | escape }}" width="640" height="400" loading="lazy" decoding="async">
              <span class="diary-card-date-pill">{{ post.date | date: "%d/%m" }}</span>
              <span class="diary-card-star" title="Confermato da Riccardo">{% if post.reviewed or post.page-status == "REVIEWED" %}⭐{% else %}🚧{% endif %}</span>
            </div>
            <div class="diary-card-body">
              <h3 class="diary-card-title">{{ post.clean-title | default: post.title | strip_html }}</h3>
            </div>
          </a>
        {% endif %}
      {% endfor %}
    </div>
  </div>

  <!-- 5. Ritorno (25 Feb) -->
  <div class="diary-phase">
    <h2>
      <span>✈️ Ritorno</span>
      <span class="phase-range">25 Feb</span>
    </h2>
    <div class="diary-cards-grid">
      {% for post in sorted_posts %}
        {% if post.unlisted %}{% continue %}{% endif %}
        {% assign post_day = post.date | date: "%-d" | plus: 0 %}
        {% if post_day == 25 %}
          {% assign card_src = post.card-img | default: post.cover-img | default: post.thumbnail-img %}
          <a href="{{ post.url | relative_url }}" class="diary-netflix-card">
            <div class="diary-card-thumb-wrap">
              <img class="diary-card-thumb" src="{{ card_src | relative_url }}" alt="{{ post.clean-title | default: post.title | strip_html | escape }}" width="640" height="400" loading="lazy" decoding="async">
              <span class="diary-card-date-pill">{{ post.date | date: "%d/%m" }}</span>
              <span class="diary-card-star" title="Confermato da Riccardo">{% if post.reviewed or post.page-status == "REVIEWED" %}⭐{% else %}🚧{% endif %}</span>
            </div>
            <div class="diary-card-body">
              <h3 class="diary-card-title">{{ post.clean-title | default: post.title | strip_html }}</h3>
            </div>
          </a>
        {% endif %}
      {% endfor %}
    </div>
  </div>

</div>

<script>
function setDiaryView(mode) {
  var root = document.getElementById('diaryIndexRoot');
  var btnCards = document.getElementById('btnViewCards');
  var btnList = document.getElementById('btnViewList');
  if (!root) return;
  if (mode === 'list') {
    root.classList.add('mode-list');
    btnList.classList.add('active');
    btnCards.classList.remove('active');
  } else {
    root.classList.remove('mode-list');
    btnCards.classList.add('active');
    btnList.classList.remove('active');
  }
  try { localStorage.setItem('sudafrica_diary_view', mode); } catch (e) {}
}
document.addEventListener('DOMContentLoaded', function() {
  try {
    var saved = localStorage.getItem('sudafrica_diary_view');
    if (saved === 'list') setDiaryView('list');
  } catch (e) {}
});
</script>
