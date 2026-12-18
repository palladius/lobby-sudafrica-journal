#!/usr/bin/env ruby
# frozen_string_literal: true

# Unit test for site-wide IT / EN / DE language switcher and translation dictionaries.

require 'json'
require 'minitest/autorun'
require 'yaml'

class TestI18n < Minitest::Test
  REPO_ROOT = File.expand_path('..', __dir__)
  SITE_DIR  = File.join(REPO_ROOT, 'jekyll-site')
  I18N_DIR  = File.join(SITE_DIR, 'assets/i18n')

  def test_navbar_includes_lang_switcher_with_italian_default
    cfg = YAML.safe_load(File.read(File.join(SITE_DIR, '_config.yml')))
    assert_includes Array(cfg['navbar-extra']), 'lang_switcher.html',
                    '_config.yml must mount lang_switcher.html in navbar-extra (top-right)'

    switcher = File.read(File.join(SITE_DIR, '_includes/lang_switcher.html'))
    assert_match(/class="site-lang-btn active"[^>]*data-lang="it"/, switcher,
                 'Italian (it) must be the default active language button')
    assert_match(/data-lang="en"/, switcher, 'English (en) button missing')
    assert_match(/data-lang="de"/, switcher, 'German (de) button missing')
  end

  def test_ui_bundle_and_all_22_post_dictionaries_exist_and_are_populated
    ui_path = File.join(I18N_DIR, 'ui.json')
    assert File.exist?(ui_path), "Missing #{ui_path}"
    ui = JSON.parse(File.read(ui_path))
    assert ui['ui'].is_a?(Hash) && ui['ui'].size >= 15, 'ui.json must contain UI strings'
    assert ui['posts'].is_a?(Hash), 'ui.json must contain post titles metadata'

    posts = Dir.glob(File.join(SITE_DIR, '_posts/2026-02-*.md')).sort
    assert_equal 22, posts.size

    posts.each do |post_md|
      day = File.basename(post_md)[0, 10]
      meta = ui['posts'][day]
      refute_nil meta, "Missing #{day} in ui.json posts"
      %w[en de].each do |lang|
        refute_empty meta.dig('clean_title', lang).to_s.strip, "Empty #{lang} clean_title for #{day}"
        refute_empty meta.dig('title', lang).to_s.strip, "Empty #{lang} title for #{day}"
      end

      post_json_path = File.join(I18N_DIR, 'posts', "#{day}.json")
      assert File.exist?(post_json_path), "Missing #{post_json_path}"
      pdata = JSON.parse(File.read(post_json_path))
      blocks = pdata['blocks']
      assert blocks.is_a?(Hash) && !blocks.empty?, "Empty blocks dictionary in #{day}.json"
      blocks.each do |k, tr|
        refute_empty tr['en'].to_s.strip, "Empty EN segment '#{k}' in #{day}.json"
        refute_empty tr['de'].to_s.strip, "Empty DE segment '#{k}' in #{day}.json"
      end
    end
  end
end
