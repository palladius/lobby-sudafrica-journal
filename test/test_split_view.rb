#!/usr/bin/env ruby
# frozen_string_literal: true

# Unit test: an original photo and its Pixar version must be rendered with the
# interactive split view ({% include captionizer.html original=... pixar=... %}),
# never as two plain markdown images stacked one after the other.
#
# Usage:
#   ruby test/test_split_view.rb
#   TEST_SUDAFRICA_DAY=20260225 ruby test/test_split_view.rb

require 'minitest/autorun'

module SplitView
  POSTS_DIR = File.expand_path('../jekyll-site/_posts', __dir__)
  MD_IMG = /\A\s*!\[(?<alt>[^\]]*)\]\((?<src>[^)]+)\)\s*\z/

  module_function

  def posts(filter_day = ENV['TEST_SUDAFRICA_DAY'])
    files = Dir.glob(File.join(POSTS_DIR, '*.md')).sort
    return files unless filter_day

    day = filter_day.delete('-')
    files.select { |f| File.basename(f)[0..9].delete('-') == day }
  end

  def pixar?(m)
    "#{m[:alt]} #{m[:src]}".match?(/pixar/i)
  end

  # Returns [[line_no, original_src, pixar_src], ...] for every
  # "original image line" immediately followed by a "pixar image line".
  def unsplit_pairs(text)
    lines = text.lines
    pairs = []
    lines.each_cons(2).with_index do |(a, b), i|
      ma = MD_IMG.match(a)
      mb = MD_IMG.match(b)
      next unless ma && mb
      next if pixar?(ma) || !pixar?(mb)

      pairs << [i + 1, ma[:src], mb[:src]]
    end
    pairs + legacy_comparison_blocks(text)
  end

  # Legacy OpenClaw markup: <div class="image-comparison"> with an original
  # <img> and a Pixar <img> stacked vertically. Must become a captionizer.
  def legacy_comparison_blocks(text)
    out = []
    text.scan(%r{<div class="image-comparison">(.*?)</div>}m) do |(inner)|
      line = text[0...Regexp.last_match.begin(0)].count("\n") + 1
      srcs = inner.scan(/<img[^>]+src="([^"]+)"/).flatten
      next unless srcs.size >= 2

      out << [line, srcs[0], srcs[1]]
    end
    out
  end
end

class TestSplitView < Minitest::Test
  def test_detector_flags_stacked_original_and_pixar
    text = "![Foto](/a/x.jpg)\n![Foto - Versione Pixar](/a/x-moro.png)\n"
    assert_equal [[1, '/a/x.jpg', '/a/x-moro.png']], SplitView.unsplit_pairs(text)
  end

  def test_detector_flags_legacy_image_comparison_div
    text = "<div class=\"image-comparison\">\n  <img src=\"/a/x.jpg\" width=\"400\">\n  <p>cap</p>\n  <img src=\"/a/x-pixar.png\" width=\"400\">\n</div>\n"
    assert_equal [[1, '/a/x.jpg', '/a/x-pixar.png']], SplitView.unsplit_pairs(text)
  end

  def test_detector_ignores_captionizer_and_lone_images
    text = <<~MD
      {% include captionizer.html original="/a/x.jpg" pixar="/a/x-pixar.png" caption="c" %}
      ![Solo pixar](/a/map-pixar.png)

      ![Screenshot](/a/chat.png)
    MD
    assert_empty SplitView.unsplit_pairs(text)
  end

  SplitView.posts.each do |file|
    name = File.basename(file, '.md')
    define_method("test_captionizer_not_swapped__#{name.tr('-', '_')}") do
      text = File.read(file, encoding: 'UTF-8')
      swapped = text.scan(/captionizer\.html original="([^"]+)" pixar="([^"]+)"/).select do |orig, pix|
        orig.match?(/pixar/i) && !pix.match?(/pixar/i)
      end
      assert_empty swapped, "#{File.basename(file)}: original/pixar swapped in captionizer:\n  " +
                            swapped.map { |o, p| "original=#{o} pixar=#{p}" }.join("\n  ")
    end

    define_method("test_pairs_use_split_view__#{name.tr('-', '_')}") do
      pairs = SplitView.unsplit_pairs(File.read(file, encoding: 'UTF-8'))
      msg = pairs.map { |l, o, p| "line #{l}: #{o}  +  #{p}" }.join("\n  ")
      assert_empty pairs, "#{File.basename(file)}: #{pairs.size} original/pixar pair(s) not in split view:\n  #{msg}"
    end
  end
end
