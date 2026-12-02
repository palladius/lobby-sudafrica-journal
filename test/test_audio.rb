#!/usr/bin/env ruby
# Verifica la presenza e l'integrità dei file audio (audio_story.html) e delle eventuali timeline SRT v2 (timeline.json) nei post Jekyll.

require "json"

repo_root = File.expand_path("..", __dir__)
posts_dir = File.join(repo_root, "jekyll-site", "_posts")
site_root = File.join(repo_root, "jekyll-site")
built_root = File.join(site_root, "_site")

filter_day = ENV["TEST_SUDAFRICA_DAY"]
posts = Dir.glob(File.join(posts_dir, "*.md")).sort

if filter_day && !filter_day.empty?
  iso_day = filter_day.gsub(/^(\d{4})(\d{2})(\d{2})$/, '\1-\2-\3')
  posts = posts.select { |p| File.basename(p).start_with?(iso_day) }
end

def count_unique_slides_in_post(content)
  body = content.sub(/\A---\s*\n.*?\n---\s*\n/m, "")
  captures = {}
  body.scan(/\{%\s*capture\s+(\w+)\s*%\}(.*?)\{%\s*endcapture\s*%\}/m) do |var, blk|
    captures[var] = blk
  end

  seen = {}
  body.scan(/\{%\s*include\s+(captionizer\.html|mosaic\.html)\s+([^%]+)%\}/m) do |kind, attrs|
    if kind == "captionizer.html"
      pix = attrs[/(?:pixar|image1)="([^"]+)"/, 1]
      orig = attrs[/(?:original|image2)="([^"]+)"/, 1]
      key = pix || orig
      seen[key] = true if key && !key.empty?
    else
      var = attrs[/items=(\w+)/, 1]
      (captures[var] || "").each_line do |line|
        parts = line.strip.split("|").map(&:strip)
        next if parts.empty? || parts[0].to_s.empty?
        key = parts[1] || parts[0]
        seen[key] = true if key && !key.empty?
      end
    end
  end
  seen.size
end

broken = []
with_audio = []
with_v2 = []
without_audio = []

posts.each do |post_path|
  name = File.basename(post_path)
  content = File.read(post_path, encoding: "UTF-8")
  includes = content.scan(/\{%\s*include\s+audio_story\.html\s+([^%]+)%\}/).flatten

  if includes.empty?
    without_audio << name
    next
  end

  langs = []
  audio_dirs = []
  includes.each do |attrs|
    attrs.scan(/(it|en)=["']([^"']+)["']/).each do |lang, rel_path|
      langs << lang.upcase
      full_path = File.join(site_root, rel_path.sub(%r{^/}, ""))
      audio_dirs << File.dirname(full_path)
      if !File.exist?(full_path) || File.size(full_path) == 0
        broken << "#{name} (#{lang.upcase}): #{rel_path} mancante o vuoto"
      elsif Dir.exist?(built_root)
        built_path = File.join(built_root, rel_path.sub(%r{^/}, ""))
        if !File.exist?(built_path) || File.size(built_path) != File.size(full_path)
          broken << "#{name} (#{lang.upcase}): copia in _site troncata o non aggiornata per #{rel_path} (src=#{File.size(full_path)}B vs _site=#{File.exist?(built_path) ? File.size(built_path) : 'MISSING'}B)"
        end
      end
    end
  end

  # Se esiste timeline.json nella cartella audio, valida lo schema v2 + SRT
  slide_count = count_unique_slides_in_post(content)
  audio_dirs.uniq.each do |adir|
    tl_path = File.join(adir, "timeline.json")
    next unless File.exist?(tl_path)

    begin
      tl = JSON.parse(File.read(tl_path, encoding: "UTF-8"))
      broken << "#{name}: timeline.json version != 2" unless tl["version"] == 2
      tracks = tl["tracks"] || {}
      broken << "#{name}: timeline.json senza tracks" if tracks.empty?

      tracks.each do |tlang, tdata|
        dur = tdata["duration"].to_f
        broken << "#{name} [#{tlang}]: duration non valida (#{dur})" if dur <= 0

        srt_rel = tdata["srt"].to_s
        srt_full = File.join(site_root, srt_rel.sub(%r{^/}, ""))
        if srt_rel.empty? || !File.exist?(srt_full) || File.size(srt_full) == 0
          broken << "#{name} [#{tlang}]: file SRT mancante o vuoto (#{srt_rel})"
        end

        scues = tdata["slides"] || []
        broken << "#{name} [#{tlang}]: lista slides vuota in timeline.json" if scues.empty?
        prev_start = -1.0
        scues.each_with_index do |sc, idx|
          st = sc["start"].to_f
          sl = sc["slide"].to_i
          if st < prev_start || st < 0 || st > dur
            broken << "#{name} [#{tlang}]: slide cue ##{idx} timestamp fuori range o non monotono (#{st}s su #{dur}s)"
          end
          if slide_count > 0 && (sl < 0 || sl >= slide_count)
            broken << "#{name} [#{tlang}]: slide index #{sl} fuori range (0...#{slide_count})"
          end
          prev_start = st
        end

        subs = tdata["subtitles"] || []
        broken << "#{name} [#{tlang}]: lista subtitles vuota in timeline.json" if subs.empty?
      end
      with_v2 << name
    rescue JSON::ParserError => e
      broken << "#{name}: timeline.json JSON invalido: #{e.message}"
    end
  end

  tag = with_v2.include?(name) ? " + ⚡SRT-v2" : ""
  with_audio << "#{name} [#{langs.uniq.join('+')}#{tag}]"
end

puts "🎙️ Post con audio (#{with_audio.size}):"
with_audio.each { |p| puts "  ✅ #{p}" }
puts "🔇 Post senza audio (#{without_audio.size})" unless without_audio.empty?

if broken.any?
  puts "❌ File audio o timeline SRT rotti/mancanti:"
  broken.each { |b| puts "  - #{b}" }
  exit(1)
end

puts "✅ Tutti i file audio (e #{with_v2.size} timeline SRT v2) sono validi!"
