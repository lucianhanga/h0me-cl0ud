require "minitest/autorun"
require "pathname"
require "rexml/document"
require "digest"
require "open3"

class CurrentStateDocsTest < Minitest::Test
  ROOT = Pathname.new(File.expand_path("..", __dir__))
  DOCUMENT = ROOT.join("docs/current-state.md")

  def setup
    assert File.exist?(DOCUMENT), "docs/current-state.md must exist"
    @document = DOCUMENT.read
  end

  def test_snapshot_has_explicit_evidence_boundary_and_live_monitoring_link
    assert_match(/Verified on 2026-12-20/i, @document)
    assert_match(/snapshot/i, @document)
    assert_match(/not (?:a )?live|not continuously updated/i, @document)
    assert_match(%r{localhost:3000/d/h0me-cloud-health/cloud-health}, @document)
    assert_match(/current hosts/i, @document)
    assert_match(/planned hosts/i, @document)
    assert_match(/read-only/i, @document)
  end

  def test_storage_options_do_not_overstate_readiness
    ["STANDARD", "STANDARD_IA", "25 GiB", "250 GiB", "h0me-rgw-buckets-hot", "h0me-rgw-buckets-cold"].each do |value|
      assert_includes @document, value
    end
    assert_match(/RBD.*not (?:yet )?(?:connected|integrated)|compute.*not (?:yet )?(?:connected|integrated)/i, @document)
    assert_match(/CephFS.*not deployed/i, @document)
    assert_match(/VM images.*RBD|virtual-machine images.*RBD/i, @document)
    assert_match(/no automatic (?:transition|tier transition)/i, @document)
  end

  def test_capacity_and_replication_do_not_double_count_space
    assert_match(/5\.0 TiB/i, @document)
    assert_match(/shared/i, @document)
    assert_match(/not additive|must not be added|not add/i, @document)
    assert_match(/size 2/i, @document)
    assert_match(/min[_ -]?size 1/i, @document)
    assert_match(/10 GiB.*20 GiB/i, @document)
    assert_match(/different hosts/i, @document)
    assert_match(/not (?:a )?backup/i, @document)
  end

  def test_required_sources_and_open_work_are_linked
    [
      "../ansible/inventory/hosts.yml",
      "../releases/manifest.yml",
      "cloud-architecture.md",
      "ceph-cluster.md",
      "bare-metal-monitoring.md",
      "monitoring-backup-recovery.md",
      "ups-power-protection.md",
      "mikrotik-switching.md",
      "https://github.com/lucianhanga/h0me-cl0ud/issues/96",
      "https://github.com/lucianhanga/h0me-cl0ud/issues/98",
      "https://github.com/lucianhanga/h0me-cl0ud/issues/99"
    ].each { |link| assert_includes @document, link }
    assert_match(/limitation/i, @document)
    assert_match(/untested/i, @document)
  end

  def test_no_sensitive_hardware_identifiers_or_private_values
    refute_match(/\b(?:[0-9a-f]{2}:){5}[0-9a-f]{2}\b/i, @document, "MAC-like identifier")
    refute_match(/serial(?: number)?\s*[:=]/i, @document)
    refute_match(/BEGIN (?:RSA )?PRIVATE KEY/, @document)
    refute_match(/password\s*[:=]\s*\S+/i, @document)
  end

  def test_readme_links_current_state_and_corrects_stale_status
    readme = ROOT.join("README.md").read
    assert_includes readme, "[Current cloud state](docs/current-state.md)"
    assert_match(/S3-compatible object storage|S3 object storage/i, readme)
    assert_match(/MGR-only failover.*tested|MGR-only.*verified/i, readme)
    assert_match(/host.*MON.*OSD.*untested|host failure.*untested/i, readme)
    refute_match(/seven Ceph alerts/i, readme)
    refute_match(/object gateway.*undeployed/i, readme)
    refute_match(/Ceph has three MONs|nine up\/in OSDs|five monitored hosts/i, readme)
    assert_includes readme, "Dated health and capacity observations"
    assert_includes readme, "h0me-ceph object-tunnel ceph-01"
    assert_includes readme, "credentials/ceph-rgw-h0me-lab-credentials.json"
    refute_match(/BEGIN (?:RSA )?PRIVATE KEY/, readme)
  end

  def test_screenshot_previews_link_to_unchanged_originals
    expected = {
      "docs/bare-metal-monitoring.md" => 7,
      "docs/ups-power-protection.md" => 1
    }
    expected.each do |relative, count|
      text = ROOT.join(relative).read
      refute_match(/!\[[^\]]*\]\(images\/[^)]+\-screenshot\.png\)/, text, "#{relative} has an unlinked screenshot")
      anchors = text.scan(/<a href="([^"]+\-screenshot\.png)">\s*<img\s+src="([^"]+)"\s+alt="([^"]+)"\s+width="(\d+)">\s*<\/a>/m)
      assert_equal count, anchors.length, "#{relative} preview count"
      anchors.each do |href, src, alt, width|
        assert_equal href, src
        refute_empty alt
        assert_includes 480..640, width.to_i
        path = ROOT.join("docs", href)
        assert File.exist?(path), "missing original #{href}"
        original, status = Open3.capture2("git", "show", "HEAD:docs/#{href}", chdir: ROOT)
        assert status.success?
        assert_equal Digest::SHA256.hexdigest(original), Digest::SHA256.file(path).hexdigest, "#{href} was modified"
      end
    end
    convention = ROOT.join("docs/documentation-conventions.md").read
    ["480", "640", "original", "native", "privacy", "alt"].each { |value| assert_includes convention.downcase, value.downcase }
    assert_includes ROOT.join("AGENTS.md").read, "ruby test/current_state_docs_test.rb"
  end

  def test_current_state_svg_is_accessible_and_matches_verified_scope
    assert_includes @document, "images/cloud-current-state.svg"
    path = ROOT.join("docs/images/cloud-current-state.svg")
    assert File.exist?(path), "current-state SVG must exist"
    text = path.read
    document = REXML::Document.new(text)
    root = document.root
    assert_equal "img", root.attributes["role"]
    assert_equal "1200", root.attributes["width"]
    assert_equal "760", root.attributes["height"]
    assert_equal "0 0 1200 760", root.attributes["viewBox"]
    labelled = root.attributes["aria-labelledby"].to_s.split
    assert_equal 2, labelled.length
    labelled.each { |identifier| assert_includes text, %(id="#{identifier}") }
    assert_includes text, "prefers-color-scheme: dark"
    refute_includes text, 'class="arrow"'
    ["5 current hosts", "sw-01", "HEALTH_OK", "5.0 TiB", "STANDARD", "STANDARD_IA", "Prometheus", "Grafana", "backup", "UPS", "snapshot"].each do |value|
      assert_includes text, value
    end
    refute_match(/BEGIN (?:RSA )?PRIVATE KEY|serial(?: number)?\s*[:=]/i, text)
    refute_match(/\b(?:[0-9a-f]{2}:){5}[0-9a-f]{2}\b/i, text)
  end
end
