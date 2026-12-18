#!/usr/bin/env ruby

puts "🧪 Eseguo Unit Tests (Date from Feb 5 to 25)..."
unless system("ruby", File.join(__dir__, "test_day.rb"))
  exit(1)
end

puts "🖼️ Eseguo Test Immagini..."
unless system("ruby", File.join(__dir__, "test_images.rb"))
  exit(1)
end

puts "🧩 Eseguo Test Immagini Liquid (captionizer/mosaic)..."
unless system("ruby", File.join(__dir__, "test_liquid_images.rb"))
  exit(1)
end

puts "🔀 Eseguo Test Split View (originale+pixar)..."
unless system("ruby", File.join(__dir__, "test_split_view.rb"))
  exit(1)
end

puts "📝 Eseguo Test Front Matter..."
unless system("ruby", File.join(__dir__, "test_front_matter.rb"))
  exit(1)
end

puts "🎙️ Eseguo Test Audio..."
unless system("ruby", File.join(__dir__, "test_audio.rb"))
  exit(1)
end

puts "🎬 Eseguo Test Video..."
unless system("ruby", File.join(__dir__, "test_videos.rb"))
  exit(1)
end

puts "🌍 Eseguo Test Multilingua (IT/EN/DE)..."
unless system("ruby", File.join(__dir__, "test_i18n.rb"))
  exit(1)
end

puts "\n✅ Tutti i test sono passati con successo!"
