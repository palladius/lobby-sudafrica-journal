#!/usr/bin/env ruby
# frozen_string_literal: true

# LLM Pixarization Quality Test (on-demand VLM evaluation via bin/valuta_pixarizzazione.py).
#
# Usage:
#   # Fast structural check + LLM calibration when GEMINI_API_KEY is present:
#   ruby test/test_pixar_quality.rb
#
#   # Audit a full day with LLM judge (fails on PHOTOCOPY_FAIL / score < 7):
#   TEST_SUDAFRICA_DAY=2026-02-15 RUN_FULL_DAY_PIXAR_AUDIT=1 ruby test/test_pixar_quality.rb

require 'json'
require 'minitest/autorun'
require 'open3'

class TestPixarQuality < Minitest::Test
  REPO_ROOT = File.expand_path('..', __dir__)
  SCRIPT = File.join(REPO_ROOT, 'bin/valuta_pixarizzazione.py')

  def test_evaluator_script_exists_and_is_executable
    assert File.exist?(SCRIPT), "Missing #{SCRIPT}"
    assert File.executable?(SCRIPT), "#{SCRIPT} must be executable"
  end

  def test_llm_detects_photocopy_vs_true_pixar
    skip 'GEMINI_API_KEY not set in environment' if ENV['GEMINI_API_KEY'].to_s.strip.empty?

    orig_muiz = File.join(REPO_ROOT, 'jekyll-site/assets/images/original/2026/02/15/05-muizenberg-selfie-papino.jpg')
    new_muiz  = File.join(REPO_ROOT, 'jekyll-site/assets/images/pixar/2026/02/15/05-muizenberg-selfie-papino-pixar.png')

    # Synthetic control: passing the original photo itself as "pixar" MUST trigger PHOTOCOPY_FAIL (<= 3/10)
    bad_res = run_judge(orig_muiz, orig_muiz)
    assert_equal 'PHOTOCOPY_FAIL', bad_res['verdict'], "Identical photocopy must fail: #{bad_res}"
    assert_operator bad_res['overall_score'], :<=, 3, "Identical photocopy must score <= 3/10: #{bad_res}"

    # Regenerated Nano Banana 3 Muizenberg selfie must pass (>= 7/10)
    good_res = run_judge(orig_muiz, new_muiz)
    assert_equal 'PIXAR_PASS', good_res['verdict'], "Regenerated 05-muizenberg-selfie-papino must pass: #{good_res}"
    assert_operator good_res['overall_score'], :>=, 7, "Regenerated 05-muizenberg-selfie-papino must score >= 7/10: #{good_res}"
  end

  def test_optional_full_day_audit
    skip 'Set RUN_FULL_DAY_PIXAR_AUDIT=1 to run full-day VLM audit' unless ENV['RUN_FULL_DAY_PIXAR_AUDIT'] == '1'
    skip 'GEMINI_API_KEY not set' if ENV['GEMINI_API_KEY'].to_s.strip.empty?

    day = ENV['TEST_SUDAFRICA_DAY'] || '2026-02-15'
    env = {
      'UV_CACHE_DIR' => '/tmp/uv-cache',
      'UV_LINK_MODE' => 'copy',
      'UV_INDEX_URL' => 'https://pypi.org/simple'
    }
    out, err, status = Open3.capture3(env, SCRIPT, '--days', day, '--fail-on-bad')
    assert status.success?, "Full-day Pixar audit failed for #{day}:\n#{out}\n#{err}"
  end

  private

  def run_judge(orig_path, pixar_path)
    env = {
      'UV_CACHE_DIR' => '/tmp/uv-cache',
      'UV_LINK_MODE' => 'copy',
      'UV_INDEX_URL' => 'https://pypi.org/simple'
    }
    out, err, status = Open3.capture3(env, SCRIPT, orig_path, pixar_path)
    assert status.success?, "valuta_pixarizzazione.py failed:\n#{err}\n#{out}"
    json_str = out[/\{.*\}/m]
    refute_nil json_str, "Expected JSON object in output:\n#{out}"
    JSON.parse(json_str)
  end
end
