#!/usr/bin/env ruby
require "fileutils"
require "minitest/autorun"
require "open3"
require "tmpdir"

class ValidateDocsTest < Minitest::Test
  SCRIPT = File.expand_path("../script/validate-docs.rb", __dir__)

  def setup
    @tmpdir = Dir.mktmpdir("validate-docs")
    @root = @tmpdir
  end

  def teardown
    FileUtils.remove_entry(@tmpdir)
  end

  def reset_root
    FileUtils.remove_entry(@tmpdir)
    @tmpdir = Dir.mktmpdir("validate-docs")
    @root = @tmpdir
  end

  def write(relative_path, content)
    path = File.join(@root, relative_path)
    FileUtils.mkdir_p(File.dirname(path))
    File.write(path, content)
  end

  def validate
    Open3.capture3({ "DOCS_ROOT" => @root }, "ruby", SCRIPT, chdir: @root)
  end

  def valid_svg
    <<~SVG
      <svg xmlns="http://www.w3.org/2000/svg" width="100" height="80" viewBox="0 0 100 80" role="img" aria-labelledby="title description">
        <title id="title">Example flow</title>
        <desc id="description">A leads to B.</desc>
        <style>@media (prefers-color-scheme: dark) { .bg { fill: #111923; } }</style>
        <rect class="bg" width="100" height="80" fill="#f5f8fc"/>
      </svg>
    SVG
  end

  def create_valid_fixture
    write("README.md", <<~MARKDOWN)
      # Guide

      [Details](docs/details.md#level-3--intrusive-with-host-interruption)
      ![Example flow](images/flow.svg)
    MARKDOWN
    write("docs/details.md", <<~MARKDOWN)
      # Details

      ## Level 3 — intrusive with host interruption

      [Back](../README.md#guide)
    MARKDOWN
    write("images/flow.svg", valid_svg)
  end

  def test_valid_relative_links_images_and_github_anchors_pass
    create_valid_fixture

    stdout, stderr, status = validate

    assert status.success?, stderr
    assert_match(/Valid documentation: 2 Markdown files, 3 links, 1 SVG asset/, stdout)
    assert_empty stderr
  end

  def test_missing_relative_target_fails_with_sanitized_location
    write("README.md", "# Guide\n\n[Private note](docs/missing.md)\n")

    _stdout, stderr, status = validate

    refute status.success?
    assert_match(/README\.md:3: missing local target/, stderr)
    refute_includes stderr, "Private note"
  end

  def test_missing_anchor_fails_and_duplicate_headings_receive_numeric_suffixes
    write("README.md", <<~MARKDOWN)
      # Repeated topic
      # Repeated topic
      # Repeated topic
      [Second occurrence](#repeated-topic-1)
      [Third occurrence](#repeated-topic-2)
      [Missing occurrence](#repeated-topic-3)
      [External](https://example.invalid/not-a-local-file)
    MARKDOWN

    _stdout, stderr, status = validate

    refute status.success?
    assert_match(/README\.md:6: missing heading anchor/, stderr)
    refute_match(/README\.md:4:/, stderr)
    refute_match(/README\.md:5:/, stderr)
    refute_match(/example\.invalid/, stderr)
  end

  def test_setext_headings_produce_github_anchors
    write("README.md", <<~MARKDOWN)
      Guide
      =====

      [Current document](#guide)
    MARKDOWN

    _stdout, stderr, status = validate

    assert status.success?, stderr
  end

  def test_non_svg_markdown_image_is_rejected
    write("README.md", "# Guide\n\n![Raster](images/pixel.png)\n")
    write("images/pixel.png", "not a real image")

    _stdout, stderr, status = validate

    refute status.success?
    assert_match(/README\.md:3: local images must be SVG or named UI screenshots/, stderr)
  end

  def test_valid_png_ui_screenshot_is_accepted
    write("README.md", "# Guide\n\n![Grafana view](images/grafana-view-screenshot.png)\n")
    png = "\x89PNG\r\n\x1a\n".b + [13].pack("N") + "IHDR" + [1600, 1000].pack("N2") + "\x08\x06\x00\x00\x00".b
    write("images/grafana-view-screenshot.png", png)

    stdout, stderr, status = validate

    assert status.success?, stderr
    assert_match(/1 PNG screenshot/, stdout)
  end

  def test_invalid_png_ui_screenshot_is_rejected
    write("README.md", "# Guide\n\n![Grafana view](images/grafana-view-screenshot.png)\n")
    write("images/grafana-view-screenshot.png", "not a real image")

    _stdout, stderr, status = validate

    refute status.success?
    assert_match(/invalid PNG screenshot/, stderr)
  end

  def test_unreferenced_invalid_png_screenshot_is_rejected
    write("images/grafana-unused-screenshot.png", "not a real image")

    _stdout, stderr, status = validate

    refute status.success?
    assert_match(/images\/grafana-unused-screenshot.png:1: invalid PNG screenshot/, stderr)
  end

  def test_png_ui_screenshot_requires_ihdr_and_positive_dimensions
    signature = "\x89PNG\r\n\x1a\n".b
    cases = [
      signature + [13].pack("N") + "XXXX" + [1600, 1000].pack("N2"),
      signature + [13].pack("N") + "IHDR" + [0, 1000].pack("N2"),
      signature + [13].pack("N") + "IHDR" + [1600, 0].pack("N2"),
    ]

    cases.each do |png|
      reset_root
      write("README.md", "# Guide\n\n![Grafana view](images/grafana-view-screenshot.png)\n")
      write("images/grafana-view-screenshot.png", png)

      _stdout, stderr, status = validate

      refute status.success?
      assert_match(/invalid PNG screenshot/, stderr)
    end
  end

  def test_html_image_and_source_targets_are_validated
    write("README.md", <<~MARKDOWN)
      # Guide
      <picture>
        <source srcset="images/missing-dark.svg 1x, images/missing-light.svg 2x">
        <img src="images/pixel.png" alt="Raster">
      </picture>
    MARKDOWN
    write("images/pixel.png", "not a real image")

    _stdout, stderr, status = validate

    refute status.success?
    assert_match(/README\.md:3: missing local target/, stderr)
    assert_match(/README\.md:4: local images must be SVG or named UI screenshots/, stderr)
  end

  def test_invalid_svg_xml_fails_without_echoing_content
    write("images/broken.svg", "<svg><title>Private payload</title>")

    _stdout, stderr, status = validate

    refute status.success?
    assert_match(/images\/broken\.svg:1: invalid XML/, stderr)
    refute_includes stderr, "Private payload"
  end

  def test_svg_accessibility_theme_and_active_content_requirements
    cases = {
      "missing width or height" => valid_svg.sub(' width="100"', ""),
      "missing viewBox" => valid_svg.sub(' viewBox="0 0 100 80"', ""),
      "role must be img" => valid_svg.sub('role="img"', 'role="presentation"'),
      "aria-labelledby must reference title and description" => valid_svg.sub('aria-labelledby="title description"', 'aria-labelledby="title"'),
      "missing accessible title or description" => valid_svg.sub(/\n\s*<desc[^\n]+/, ""),
      "accessible title and description must not be blank" => valid_svg.sub("A leads to B.", ""),
      "missing dark-mode handling" => valid_svg.sub(/<style>.*<\/style>/, ""),
      "script or active content is not allowed" => valid_svg.sub("</svg>", "<script>alert(1)</script></svg>"),
      "event handlers are not allowed" => valid_svg.sub("<rect", '<rect onclick="run()"'),
      "external embedded resources are not allowed" => valid_svg.sub("</svg>", '<image href="https://example.invalid/private.png"/></svg>')
    }

    cases.each do |message, svg|
      reset_root
      write("images/flow.svg", svg)

      _stdout, stderr, status = validate

      refute status.success?, "expected #{message} to fail"
      assert_match(/images\/flow\.svg:1: #{Regexp.escape(message)}/, stderr)
    end
  end

  def test_light_dark_svg_pair_does_not_require_internal_media_queries
    pair = valid_svg.sub(/<style>.*<\/style>/, "")
    write("images/topology-light.svg", pair)
    write("images/topology-dark.svg", pair)

    _stdout, stderr, status = validate

    assert status.success?, stderr
  end

  def test_relative_link_cannot_escape_the_repository_root
    write("site/README.md", "# Guide\n\n[Outside](../outside.md)\n")
    write("outside.md", "# Outside\n")
    @root = File.join(@tmpdir, "site")

    _stdout, stderr, status = validate

    refute status.success?
    assert_match(/README\.md:3: local target leaves repository root/, stderr)
  end
end
