#!/usr/bin/env ruby
# frozen_string_literal: true

# Unit test: every image referenced in a post BODY must exist on disk and be non-empty (0-byte stubs count as broken).
#
# test_images.rb only checks front matter, <img> tags and ![md](links).
# It is blind to Liquid includes like:
#   {% include captionizer.html original="/assets/..." pixar="/assets/..." %}
# and to mosaic capture blocks ("/assets/a.jpg|/assets/a-pixar.png|caption").
# That blind spot let 2026-02-24 ship with 25 missing originals.
#
# Usage:
#   ruby test/test_liquid_images.rb
#   TEST_SUDAFRICA_DAY=20260224 ruby test/test_liquid_images.rb

require 'minitest/autorun'

module LiquidImages
  SITE_DIR  = File.expand_path('../jekyll-site', __dir__)
  POSTS_DIR = File.join(SITE_DIR, '_posts')
  IMG_REGEX = %r{/assets/images/[^"'|\s)\]]+?\.(?:jpe?g|png|webp|gif)}i

  module_function

  def posts(filter_day = ENV['TEST_SUDAFRICA_DAY'])
    files = Dir.glob(File.join(POSTS_DIR, '*.md')).sort
    return files unless filter_day

    day = filter_day.delete('-')
    files.select { |f| File.basename(f)[0..9].delete('-') == day }
  end

  # Returns the body (front matter stripped) of a post.
  def body(file)
    content = File.read(file, encoding: 'UTF-8')
    content.sub(/\A---\s*\n.*?\n---\s*\n/m, '')
  end

  def referenced_images(file)
    body(file).scan(IMG_REGEX).uniq
  end

  def missing_images(file)
    referenced_images(file).reject do |p|
      full = File.join(SITE_DIR, p.sub(%r{\A/}, ''))
      File.exist?(full) && File.size(full).positive?
    end
  end
end

class TestLiquidImages < Minitest::Test
  # Sanity check on the extractor itself, so the real test can't pass vacuously.
  def test_regex_extracts_captionizer_and_mosaic_paths
    sample = <<~MD
      {% include captionizer.html original="/assets/images/original/2026/02/24/a.jpg" pixar="/assets/images/pixar/2026/02/24/a-pixar.png" caption="x" %}
      /assets/images/original/2026/02/19/b.jpg|/assets/images/pixar/2026/02/19/b-pixar.png|caption
    MD
    found = sample.scan(LiquidImages::IMG_REGEX)
    assert_equal %w[
      /assets/images/original/2026/02/24/a.jpg
      /assets/images/pixar/2026/02/24/a-pixar.png
      /assets/images/original/2026/02/19/b.jpg
      /assets/images/pixar/2026/02/19/b-pixar.png
    ], found
  end

  LiquidImages.posts.each do |file|
    name = File.basename(file, '.md')
    define_method("test_all_body_images_exist__#{name.tr('-', '_')}") do
      missing = LiquidImages.missing_images(file)
      assert_empty missing,
                   "#{File.basename(file)}: #{missing.size} missing image(s):\n  " + missing.join("\n  ")
    end
  end
end
